from __future__ import annotations
import gzip, os
from typing import Optional, List, Tuple, Dict, Any
from ..normalize.model import HR, GPS

try:
    import fitdecode
except Exception:  # pragma: no cover
    fitdecode = None

def _open_fit(path: str):
    if path.lower().endswith('.gz'):
        return gzip.open(path, 'rb')
    return open(path, 'rb')

def parse_fit_file(path: str, max_track_points: int = 500) -> Dict[str, Any]:
    """Return dict with hr/gps/track/fit meta. Tolerant."""
    res: Dict[str, Any] = {"hr": HR(), "gps": GPS(), "track": [], "meta": {}, "error": None}
    if fitdecode is None:
        res["error"] = "fitdecode not installed"
        return res
    try:
        with _open_fit(path) as fh:
            fit = fitdecode.FitReader(fh)
            hr_n = 0
            gps_n = 0
            pts: List[List[float]] = []
            latmin = latmax = lonmin = lonmax = None
            hr_sum = 0.0
            hr_max = 0.0
            sport = None
            first_ts = None
            for frame in fit:
                if not isinstance(frame, fitdecode.FitDataMessage):
                    continue
                name = frame.name
                if name == 'session':
                    for f in frame.fields:
                        if f.name == 'sport' and f.value is not None:
                            sport = str(f.value)
                        if f.name == 'avg_heart_rate' and f.value:
                            res['hr'].avg = float(f.value)
                        if f.name == 'max_heart_rate' and f.value:
                            res['hr'].max = float(f.value)
                        if f.name in ('start_time','total_elapsed_time','total_timer_time','total_distance',
                                      'total_ascent','total_descent','total_calories','avg_speed','max_speed'):
                            res['meta'][f.name] = f.value
                elif name == 'record':
                    try:
                        ts = frame.get_value('timestamp')
                    except Exception:
                        ts = None
                    if ts is not None and (first_ts is None or ts < first_ts):
                        first_ts = ts
                    # heart rate
                    try:
                        hr = frame.get_value('heart_rate')
                    except Exception:
                        hr = None
                    if hr:
                        hr_n += 1
                        hr_sum += float(hr)
                        if float(hr) > hr_max: hr_max = float(hr)
                    try:
                        lat = frame.get_value('position_lat')
                        lon = frame.get_value('position_long')
                    except Exception:
                        lat = lon = None
                    if lat is not None and lon is not None:
                        # semicircles to degrees
                        lat = float(lat) * 180.0 / (2**31)
                        lon = float(lon) * 180.0 / (2**31)
                        if -90 <= lat <= 90 and -180 <= lon <= 180:
                            gps_n += 1
                            pts.append([round(lat, 5), round(lon, 5)])
                            latmin = lat if latmin is None else min(latmin, lat)
                            latmax = lat if latmax is None else max(latmax, lat)
                            lonmin = lon if lonmin is None else min(lonmin, lon)
                            lonmax = lon if lonmax is None else max(lonmax, lon)
            # downsample track
            track = pts
            if len(track) > max_track_points:
                step = max(1, len(track) // max_track_points)
                track = track[::step]
                if pts[-1] != track[-1]:
                    track.append(pts[-1])
            res['track'] = track
            res['gps'] = GPS(has_track=gps_n > 0, points=gps_n, bbox=[latmin, lonmin, latmax, lonmax] if gps_n else None)
            # HR: prefer samples count; keep session avg/max if present
            if hr_n > 0:
                res['hr'].samples = hr_n
                if res['hr'].max is None: res['hr'].max = hr_max
                if res['hr'].avg is None and hr_sum: res['hr'].avg = hr_sum / hr_n
            else:
                res['hr'].samples = 0
                # if session reported avg/max but no samples, don't pretend samples exist
                if res['hr'].avg or res['hr'].max:
                    # keep but mark samples 0; coverage logic will treat carefully
                    pass
            res['meta']['sport'] = sport
            if not res['meta'].get('start_time') and first_ts is not None:
                res['meta']['start_time'] = first_ts
    except Exception as e:
        res['error'] = str(e)
    return res
