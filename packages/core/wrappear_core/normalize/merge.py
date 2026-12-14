from __future__ import annotations
import os
from typing import List, Dict
from .model import Activity
from ..parse.fit import parse_fit_file

def _match_fit(activity: Activity, fit_files: Dict[str,str]) -> str | None:
    fn = (activity.source_file or '').strip()
    if not fn:
        return None
    # normalize
    fn_norm = fn.replace('\\','/')
    # direct
    if fn_norm in fit_files: return fit_files[fn_norm]
    base = os.path.basename(fn_norm)
    if base in fit_files: return fit_files[base]
    # try without leading activities/
    if fn_norm.startswith('activities/'):
        b = fn_norm.split('/',1)[1]
        if b in fit_files: return fit_files[b]
    # try .fit.gz / .fit variations
    for cand in (base, base + '.gz', base.replace('.fit.gz','.fit')):
        if cand in fit_files: return fit_files[cand]
    return None

def enrich_with_fits(activities: List[Activity], fit_files: Dict[str,str], max_track_points: int = 500) -> Dict[str,int]:
    matched = 0
    hr_found = 0
    gps_found = 0
    for a in activities:
        path = _match_fit(a, fit_files)
        if not path:
            continue
        matched += 1
        info = parse_fit_file(path, max_track_points=max_track_points)
        a.raw['fit_path'] = path
        if info.get('error'):
            a.raw['fit_error'] = info['error']
        # merge HR
        hr = info.get('hr')
        if hr:
            # prefer real samples evidence
            if hr.samples and hr.samples > 0:
                a.hr = hr
                hr_found += 1
            else:
                # keep CSV HR only if CSV had it; else keep as no-samples
                if not (a.hr and a.hr.samples):
                    a.hr.samples = 0
        # merge GPS
        gps = info.get('gps')
        track = info.get('track') or []
        if gps and gps.has_track:
            a.gps = gps
            a.track = track
            gps_found += 1
        # fill missing distance/elev/calories from fit meta only if missing
        meta = info.get('meta') or {}
        if (not a.distance_m or a.distance_m == 0) and meta.get('total_distance'):
            try: a.distance_m = float(meta['total_distance'])
            except Exception: pass
        if (not a.elev_gain_m or a.elev_gain_m == 0) and meta.get('total_ascent'):
            try: a.elev_gain_m = float(meta['total_ascent'])
            except Exception: pass
        if (not a.calories or a.calories == 0) and meta.get('total_calories'):
            try: a.calories = float(meta['total_calories'])
            except Exception: pass
    return {"matched_fit": matched, "activities_with_hr": hr_found, "activities_with_gps": gps_found}
