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


def _num(el: Optional[ET.Element], name: str) -> Optional[float]:
    child = _child(el, name) if el is not None else None
    txt = _text(child)
    try:
        return float(txt) if txt else None
    except ValueError:
        return None


def _hr_value(el: ET.Element, name: str) -> Optional[float]:
    node = _child(el, name)
    if node is None:
        return None
    return _num(node, 'value')


def _parse_activity(act: ET.Element, stem: str, idx: int, path: str,
                    max_track_points: int) -> Optional[Activity]:
    laps = [c for c in act if local_name(c.tag) == 'lap']
    points_el = [el for el in act.iter() if local_name(el.tag) == 'trackpoint']
    coords: List[List[float]] = []
    times: List[Optional[datetime]] = []
    eles: List[Optional[float]] = []
    hrs: List[float] = []
    raw_times: List[str] = []

    for p in points_el:
        pos = _child(p, 'position')
        lat = _num(pos, 'latitudedegrees') if pos is not None else None
        lon = _num(pos, 'longitudedegrees') if pos is not None else None
        if lat is not None and lon is not None:
            coords.append([lat, lon])
        t_raw = _text(_child(p, 'time'))
        raw_times.append(t_raw)
        times.append(parse_dt(t_raw))
        ele = _num(p, 'altitudemeters')
        if ele is not None:
            eles.append(ele)
        hr = _hr_value(p, 'heartratebpm')
        if hr is not None:
            hrs.append(hr)

    lap_time = sum(_num(lap, 'totaltimeseconds') or 0.0 for lap in laps)
    lap_dist = sum(_num(lap, 'distancemeters') or 0.0 for lap in laps)
    lap_cal = sum(_num(lap, 'calories') or 0.0 for lap in laps)
    lap_avg_hrs = [v for v in (_hr_value(lap, 'averageheartratebpm') for lap in laps) if v is not None]
    lap_max_hrs = [v for v in (_hr_value(lap, 'maximumheartratebpm') for lap in laps) if v is not None]
    lap_avg_speed = [v for v in (_num(lap, 'averagespeed') for lap in laps) if v is not None]
    lap_max_speed = [v for v in (_num(lap, 'maximumspeed') for lap in laps) if v is not None]

    elapsed, moving_times, start = timing(times)
    if start is None:
        start = parse_dt(_text(_child(act, 'id')))
    if start is None and laps:
        start = parse_dt(laps[0].attrib.get('starttime', ''))
    if start is None:
        return None

    moving = lap_time or moving_times
    if moving == 0 and elapsed > 0:
        moving = elapsed
    if elapsed == 0 and moving > 0:
        elapsed = moving

    distance = lap_dist
    if distance <= 0 and len(coords) >= 2:
        distance = sum(
            haversine_m(coords[i - 1][0], coords[i - 1][1], coords[i][0], coords[i][1])
            for i in range(1, len(coords))
        )

    gain, loss = elevation_totals(eles)
    name = _text(_child(act, 'id')) or os.path.splitext(stem)[0]
    type_raw = act.attrib.get('Sport', '')
    sport = sport_from(name, type_raw)
    hr = HR(
        avg=round(sum(hrs) / len(hrs), 1) if hrs else (lap_avg_hrs[0] if lap_avg_hrs else None),
        max=max(hrs) if hrs else (max(lap_max_hrs) if lap_max_hrs else None),
        samples=len(hrs),
    )
    gps = GPS()
    track: List[List[float]] = []
    if coords:
        gps = GPS(has_track=True, points=len(coords), bbox=[
            min(p[0] for p in coords), min(p[1] for p in coords),
            max(p[0] for p in coords), max(p[1] for p in coords),
        ])
        track = downsample(coords, max_track_points)
    speed_max = max_speed_mps(coords, times) if coords else (max(lap_max_speed) if lap_max_speed else 0.0)
    speed_avg = (distance / elapsed) if elapsed > 0 else (lap_avg_speed[0] if lap_avg_speed else 0.0)
    tz = tz_label(next((t for t in raw_times if t), '') or _text(_child(act, 'id')))
    act_id = stem if idx == 0 else f'{stem}-{idx + 1}'

    return Activity(
        id=act_id,
        source_file=os.path.basename(path),
        start=iso(start),
        sport=sport,
        sport_raw=type_raw,
        name=name,
        source='tcx',
        source_id=act_id,
        tz=tz,
        parse_confidence='high',
        raw_refs=[path],
        moving_s=moving,
        elapsed_s=elapsed,
        distance_m=distance,
        elev_gain_m=gain,
        elev_loss_m=loss,
        calories=lap_cal,
        avg_speed_mps=speed_avg,
        max_speed_mps=speed_max,
        hr=hr,
        gps=gps,
        track=track,
        raw={
            'file': os.path.basename(path),
            'points': len(coords),
            'laps': len(laps),
            'time_source': 'tcx',
        },
    )


def parse_tcx_file(path: str, max_track_points: int = 500) -> Dict[str, Any]:
    """Parsea un TCX con stdlib. Devuelve actividades normalizadas o error/warnings."""
    result: Dict[str, Any] = {'activities': [], 'error': None, 'warnings': []}
    stem = os.path.splitext(os.path.basename(path))[0]
    try:
        root = ET.parse(path).getroot()
    except Exception as exc:
        result['error'] = f'TCX ilegible: {exc}'
        return result

    acts = [el for el in root.iter() if local_name(el.tag) == 'activity']
    if not acts:
        result['warnings'].append({'code': 'TCX_NO_ACTIVITY', 'file': os.path.basename(path)})
        return result

    for idx, node in enumerate(acts):
        act = _parse_activity(node, stem, idx, path, max_track_points)
        if act is None:
            result['warnings'].append({'code': 'TCX_NO_DATE', 'file': os.path.basename(path)})
            continue
        result['activities'].append(act)
    return result
