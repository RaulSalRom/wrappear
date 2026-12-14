from __future__ import annotations
from collections import defaultdict
from datetime import timedelta
from typing import Dict, List, Tuple

from .model import Activity
from ..parse.common import parse_dt

START_TOLERANCE_S = 300  # ±5 min
VALUE_TOLERANCE = 0.02   # ±2 %
CONFIDENCE_ORDER = {'high': 3, 'medium': 2, 'low': 1, 'unknown': 0}


def _source_score(a: Activity) -> int:
    s = a.source or ''
    if 'csv' in s or 'json' in s:
        return 3
    if 'fit' in s:
        return 2
    if 'gpx' in s or 'tcx' in s:
        return 1
    return 0


def _close(a: float, b: float, tol: float = VALUE_TOLERANCE) -> bool:
    a = float(a or 0.0)
    b = float(b or 0.0)
    if a == 0 and b == 0:
        return True
    if a == 0 or b == 0:
        return False
    return abs(a - b) <= max(a, b) * tol


def _duration(a: Activity) -> float:
    return float(a.moving_s or a.elapsed_s or 0.0)


def _weak_match(a: Activity, b: Activity) -> bool:
    if a.sport != b.sport:
        return False
    da, db = parse_dt(a.start), parse_dt(b.start)
    if not da or not db:
        return False
    if abs((da - db).total_seconds()) > START_TOLERANCE_S:
        return False
    dur_a, dur_b = _duration(a), _duration(b)
    if not (_close(dur_a, dur_b) and _close(a.distance_m, b.distance_m)):
        return False
    return bool(a.distance_m or b.distance_m or dur_a or dur_b)


def _union_sources(a: Activity, b: Activity) -> str:
    parts: List[str] = []
    for src in (a.source or '', b.source or ''):
        for part in src.split('+'):
            if part and part not in parts:
                parts.append(part)
    return '+'.join(parts) or 'unknown'


def merge_into(base: Activity, other: Activity) -> None:
    """Fusiona `other` en `base` sin pisar valores reales con vacíos."""
    for attr in (
        'distance_m', 'elev_gain_m', 'elev_loss_m', 'calories',
        'moving_s', 'elapsed_s', 'avg_speed_mps', 'max_speed_mps',
        'country', 'country_code', 'tz',
    ):
        if not getattr(base, attr) and getattr(other, attr):
            setattr(base, attr, getattr(other, attr))
    if not base.name:
        base.name = other.name
    if not base.sport_raw:
        base.sport_raw = other.sport_raw

    if not base.hr.samples and other.hr.samples:
        base.hr = other.hr
    else:
        if base.hr.avg is None and other.hr.avg is not None:
            base.hr.avg = other.hr.avg
        if base.hr.max is None and other.hr.max is not None:
            base.hr.max = other.hr.max
        base.hr.samples = max(base.hr.samples or 0, other.hr.samples or 0)

    if not base.gps.has_track and other.gps.has_track:
        base.gps = other.gps
        base.track = other.track
    elif base.gps.has_track and other.gps.has_track:
        base.gps.points = max(base.gps.points or 0, other.gps.points or 0)
        if not base.gps.bbox:
            base.gps.bbox = other.gps.bbox

    base.source = _union_sources(base, other)
    for ref in other.raw_refs:
        if ref not in base.raw_refs:
            base.raw_refs.append(ref)
    for key, value in other.raw.items():
        base.raw.setdefault(key, value)
    if CONFIDENCE_ORDER.get(other.parse_confidence, 0) > CONFIDENCE_ORDER.get(base.parse_confidence, 0):
        base.parse_confidence = other.parse_confidence


def dedupe(activities: List[Activity]) -> Tuple[List[Activity], Dict[str, int]]:
    """Dedupe por clave fuerte (source+source_id) y débil (fecha/tipo/duración/distancia)."""
    ordered = sorted(
        activities,
        key=lambda a: (a.start or '', -_source_score(a), a.source or ''),
    )
    kept: List[Activity] = []
    strong: Dict[Tuple[str, str], Activity] = {}
    buckets: Dict[Tuple[str, str], List[Activity]] = defaultdict(list)
    deduped = 0

    for act in ordered:
        match = None
        if act.source_id:
            match = strong.get((act.source, act.source_id))
        if match is None:
            day = parse_dt(act.start)
            if day:
                key_day = day.date()
                for delta in (-1, 0, 1):
                    bucket = buckets.get((act.sport, (key_day + timedelta(days=delta)).isoformat()), [])
                    for cand in bucket:
                        if _weak_match(act, cand):
                            match = cand
                            break
                    if match is not None:
                        break

        if match is not None:
            merge_into(match, act)
            deduped += 1
            if match.source_id:
                strong[(match.source, match.source_id)] = match
            if act.source_id:
                strong[(act.source, act.source_id)] = match
            continue

        kept.append(act)
        if act.source_id:
            strong[(act.source, act.source_id)] = act
        if act.start:
            buckets[(act.sport, act.start[:10])].append(act)

    kept.sort(key=lambda a: a.start or '')
    return kept, {'input': len(activities), 'kept': len(kept), 'deduped': deduped}
