from __future__ import annotations
import math
import re
from datetime import datetime
from typing import List, Optional, Tuple

from .csv_strava import norm_sport

MOVING_GAP_S = 60.0
MAX_PLAUSIBLE_SPEED_MPS = 55.0  # ~198 km/h; descarta saltos de GPS


def local_name(tag: str) -> str:
    return tag.rsplit('}', 1)[-1].lower()


def parse_dt(value: str) -> Optional[datetime]:
    s = (value or '').strip()
    if not s:
        return None
    txt = s[:-1] + '+00:00' if s.endswith('Z') else s
    try:
        dt = datetime.fromisoformat(txt)
    except ValueError:
        try:
            dt = datetime.strptime(s[:19], '%Y-%m-%d %H:%M:%S')
        except ValueError:
            return None
    return dt.replace(tzinfo=None)


def iso(dt: datetime) -> str:
    return dt.strftime('%Y-%m-%dT%H:%M:%S')


def tz_label(value: str) -> Optional[str]:
    s = (value or '').strip()
    if s.endswith('Z'):
        return 'UTC'
    m = re.search(r'([+-]\d{2}:?\d{2})$', s)
    return m.group(1) if m else None


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def downsample(points: List[List[float]], max_points: int) -> List[List[float]]:
    if max_points <= 0 or len(points) <= max_points:
        return points
    step = max(1, len(points) // max_points)
    out = points[::step]
    if out[-1] != points[-1]:
        out.append(points[-1])
    return out


def elevation_totals(eles: List[Optional[float]]) -> Tuple[float, float]:
    gain = loss = 0.0
    prev = None
    for ele in eles:
        if ele is None:
            continue
        if prev is not None:
            d = ele - prev
            if d > 0:
                gain += d
            else:
                loss -= d
        prev = ele
    return gain, loss


def timing(times: List[Optional[datetime]]) -> Tuple[float, float, Optional[datetime]]:
    """Devuelve (elapsed_s, moving_s, inicio) a partir de timestamps reales."""
    valid = [t for t in times if t is not None]
    if not valid:
        return 0.0, 0.0, None
    start = min(valid)
    elapsed = (max(valid) - start).total_seconds()
    moving = 0.0
    for a, b in zip(valid, valid[1:]):
        gap = (b - a).total_seconds()
        if 0 < gap <= MOVING_GAP_S:
            moving += gap
    if moving == 0 and elapsed > 0:
        moving = elapsed
    return max(0.0, elapsed), max(0.0, moving), start


def max_speed_mps(points: List[List[float]], times: List[Optional[datetime]]) -> float:
    best = 0.0
    for i in range(1, len(points)):
        ta, tb = times[i - 1] if i - 1 < len(times) else None, times[i] if i < len(times) else None
        if not ta or not tb:
            continue
        dt = (tb - ta).total_seconds()
        if dt <= 0:
            continue
        d = haversine_m(points[i - 1][0], points[i - 1][1], points[i][0], points[i][1])
        speed = d / dt
        if speed <= MAX_PLAUSIBLE_SPEED_MPS and speed > best:
            best = speed
    return best


def sport_from(name: str, raw_type: str) -> str:
    sport = norm_sport(raw_type)
    if sport != 'other':
        return sport
    text = (name or '').lower().replace('-', ' ').replace('_', ' ')
    rules = (
        ('swim', ('swim', 'nad', 'pool', 'piscina')),
        ('ride', ('bike', 'bici', 'cycle', 'cycling', 'ride', 'cicl')),
        ('run', ('run', 'carrera', 'correr', 'trail')),
        ('hike', ('hike', 'sender', 'trek')),
        ('walk', ('walk', 'camin', 'paseo')),
        ('row', ('row', 'remo')),
        ('weights', ('weight', 'pesa', 'strength', 'gym')),
    )
    for sport, words in rules:
        if any(w in text for w in words):
            return sport
    return 'other'
