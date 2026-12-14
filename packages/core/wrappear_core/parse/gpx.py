from __future__ import annotations
import os
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any, Dict, List, Optional

from ..normalize.model import Activity, GPS, HR
from .common import (
    downsample,
    elevation_totals,
    haversine_m,
    iso,
    local_name,
    max_speed_mps,
    parse_dt,
    sport_from,
    timing,
    tz_label,
)


def _text(el: Optional[ET.Element]) -> str:
    return (el.text or '').strip() if el is not None else ''


def _child(el: ET.Element, name: str) -> Optional[ET.Element]:
    for c in el:
        if local_name(c.tag) == name:
            return c
    return None


def _all(el: ET.Element, name: str) -> List[ET.Element]:
    return [c for c in el.iter() if local_name(c.tag) == name]


def _parse_trk(trk: ET.Element, stem: str, idx: int, path: str,
               max_track_points: int) -> Optional[Activity]:
    pts_el = _all(trk, 'trkpt')
    coords: List[List[float]] = []
    times: List[Optional[datetime]] = []
    eles: List[Optional[float]] = []
    hrs: List[float] = []
    raw_times: List[str] = []
    for p in pts_el:
        try:
            lat = float(p.attrib['lat'])
            lon = float(p.attrib['lon'])
        except (KeyError, TypeError, ValueError):
            continue
        coords.append([lat, lon])
        t_raw = _text(_child(p, 'time'))
        raw_times.append(t_raw)
        times.append(parse_dt(t_raw))
        ele_txt = _text(_child(p, 'ele'))
        try:
            eles.append(float(ele_txt) if ele_txt else None)
        except ValueError:
            eles.append(None)
        for ext in _all(p, 'hr'):
            try:
                hrs.append(float(_text(ext)))
            except ValueError:
                pass
            break

    if len(coords) < 2:
        return None

    elapsed, moving, start = timing(times)
    if start is None:
        return None

    distance = sum(
        haversine_m(coords[i - 1][0], coords[i - 1][1], coords[i][0], coords[i][1])
        for i in range(1, len(coords))
    )
    gain, loss = elevation_totals(eles)
    name = _text(_child(trk, 'name')) or os.path.splitext(stem)[0]
    type_raw = _text(_child(trk, 'type'))
    sport = sport_from(name, type_raw)
    speed_max = max_speed_mps(coords, times)
    hr = HR(
        avg=round(sum(hrs) / len(hrs), 1) if hrs else None,
        max=max(hrs) if hrs else None,
        samples=len(hrs),
    )
    gps = GPS(has_track=True, points=len(coords), bbox=[
        min(p[0] for p in coords), min(p[1] for p in coords),
        max(p[0] for p in coords), max(p[1] for p in coords),
    ])
    track = downsample(coords, max_track_points)
    tz = tz_label(next((t for t in raw_times if t), ''))
    act_id = stem if idx == 0 else f'{stem}-{idx + 1}'
    return Activity(
        id=act_id,
        source_file=os.path.basename(path),
        start=iso(start),
        sport=sport,
        sport_raw=type_raw,
        name=name,
        source='gpx',
        source_id=act_id,
        tz=tz,
        parse_confidence='high',
        raw_refs=[path],
        moving_s=moving,
        elapsed_s=elapsed,
        distance_m=distance,
        elev_gain_m=gain,
        elev_loss_m=loss,
        avg_speed_mps=(distance / elapsed) if elapsed > 0 else 0.0,
        max_speed_mps=speed_max,
        hr=hr,
        gps=gps,
        track=track,
        raw={
            'file': os.path.basename(path),
            'points': len(coords),
            'time_source': 'gpx',
        },
    )


def parse_gpx_file(path: str, max_track_points: int = 500) -> Dict[str, Any]:
    """Parsea un GPX con stdlib. Devuelve actividades normalizadas o error/warnings."""
    result: Dict[str, Any] = {'activities': [], 'error': None, 'warnings': []}
    stem = os.path.splitext(os.path.basename(path))[0]
    try:
        root = ET.parse(path).getroot()
    except Exception as exc:
        result['error'] = f'GPX ilegible: {exc}'
        return result

    trks = [el for el in root.iter() if local_name(el.tag) == 'trk']
    if not trks:
        result['warnings'].append({'code': 'GPX_NO_TRACK', 'file': os.path.basename(path)})
        return result

    for idx, trk in enumerate(trks):
        act = _parse_trk(trk, stem, idx, path, max_track_points)
        if act is None:
            result['warnings'].append({'code': 'GPX_UNUSABLE_TRACK', 'file': os.path.basename(path)})
            continue
        result['activities'].append(act)
    if not result['activities'] and not result['warnings']:
        result['warnings'].append({'code': 'GPX_NO_TIME', 'file': os.path.basename(path)})
    return result
