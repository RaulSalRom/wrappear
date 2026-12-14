from __future__ import annotations
import os
from collections import Counter
from typing import Any, Dict, List, Optional

from .base import LoadResult
from .fs import ACTIVITY_EXTS, SourceTree
from ..normalize.model import Activity, HR
from ..parse.common import iso, parse_dt, sport_from
from ..parse.fit import parse_fit_file
from ..parse.gpx import parse_gpx_file
from ..parse.tcx import parse_tcx_file


def _start_iso(value: Any) -> Optional[str]:
    if value is None:
        return None
    if hasattr(value, 'strftime'):
        return value.strftime('%Y-%m-%dT%H:%M:%S')
    dt = parse_dt(str(value))
    return iso(dt) if dt else None


def _activity_from_fit(path: str, info: Dict[str, Any]) -> Optional[Activity]:
    meta = info.get('meta') or {}
    start = _start_iso(meta.get('start_time'))
    if not start:
        return None
    stem = os.path.splitext(os.path.basename(path))[0]
    if stem.lower().endswith('.fit'):
        stem = os.path.splitext(stem)[0]
    sport_raw = str(meta.get('sport') or '')
    elapsed = float(meta.get('total_elapsed_time') or meta.get('total_timer_time') or 0.0)
    moving = float(meta.get('total_timer_time') or elapsed)
    hr = info.get('hr') or HR()
    gps = info.get('gps')
    distance = float(meta.get('total_distance') or 0.0)
    raw_meta = {k: (v.isoformat() if hasattr(v, 'isoformat') else str(v)) for k, v in meta.items()}
    return Activity(
        id=stem,
        source_file=os.path.basename(path),
        start=start,
        sport=sport_from(stem, sport_raw),
        sport_raw=sport_raw,
        name=stem,
        source='fit',
        source_id=stem,
        parse_confidence='high' if (gps and gps.has_track) else 'medium',
        raw_refs=[path],
        moving_s=moving,
        elapsed_s=elapsed,
        distance_m=distance,
        elev_gain_m=float(meta.get('total_ascent') or 0.0),
        elev_loss_m=float(meta.get('total_descent') or 0.0),
        calories=float(meta.get('total_calories') or 0.0),
        avg_speed_mps=float(meta.get('avg_speed') or ((distance / elapsed) if elapsed else 0.0)),
        max_speed_mps=float(meta.get('max_speed') or 0.0),
        hr=hr,
        gps=gps,
        track=info.get('track') or [],
        raw={'file': os.path.basename(path), 'fit_meta': raw_meta},
    )


class FilesAdapter:
    source = 'files'

    def load(self, tree: SourceTree) -> LoadResult:
        activities: List[Activity] = []
        unparsed: List[Dict[str, str]] = []
        by_type: Counter = Counter()
        scanned = 0

        for f in tree.files:
            if f.ext not in ACTIVITY_EXTS:
                continue
            scanned += 1
            name = os.path.basename(f.path)
            if f.ext in ('.fit', '.fit.gz'):
                info = parse_fit_file(f.abs_path)
                if info.get('error'):
                    unparsed.append({'file': name, 'reason': info['error']})
                    continue
                act = _activity_from_fit(f.abs_path, info)
                if act is None:
                    unparsed.append({'file': name, 'reason': 'sin fecha de inicio'})
                    continue
                act.source_id = f.path
                activities.append(act)
                by_type['fit'] += 1
            elif f.ext == '.gpx':
                res = parse_gpx_file(f.abs_path)
                if res.get('error') or not res.get('activities'):
                    reason = res.get('error') or next(
                        (w.get('code', 'sin actividad') for w in res.get('warnings', [])),
                        'sin actividad',
                    )
                    unparsed.append({'file': name, 'reason': str(reason)})
                    continue
                for act in res['activities']:
                    act.source_id = f"{f.path}#{act.id}"
                activities.extend(res['activities'])
                by_type['gpx'] += len(res['activities'])
            elif f.ext == '.tcx':
                res = parse_tcx_file(f.abs_path)
                if res.get('error') or not res.get('activities'):
                    reason = res.get('error') or next(
                        (w.get('code', 'sin actividad') for w in res.get('warnings', [])),
                        'sin actividad',
                    )
                    unparsed.append({'file': name, 'reason': str(reason)})
                    continue
                for act in res['activities']:
                    act.source_id = f"{f.path}#{act.id}"
                activities.extend(res['activities'])
                by_type['tcx'] += len(res['activities'])

        warnings: List[Dict[str, Any]] = []
        if unparsed:
            warnings.append({
                'code': 'UNPARSED_FILES',
                'count': len(unparsed),
                'samples': unparsed[:8],
            })

        return LoadResult(
            activities=activities,
            source='files',
            meta={},
            warnings=warnings,
            stats={
                'scanned': scanned,
                'parsed': len(activities),
                'skipped': len(unparsed),
                'unparsed': len(unparsed),
                'by_type': dict(by_type),
                'unparsed_samples': unparsed[:12],
            },
        )
