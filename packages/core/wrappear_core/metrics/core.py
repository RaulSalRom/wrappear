from __future__ import annotations
from collections import defaultdict, Counter
from datetime import datetime, date, timedelta
from typing import List, Dict, Any, Optional
from ..normalize.model import Activity
from ..parse.csv_strava import SPORT_LABEL_ES, SPORT_LABEL_EN, SPORT_COLORS

def _r(v, n=1):
    if v is None: return None
    return round(float(v), n)

def _iso_day(s: str) -> str:
    return s[:10]

def _dt(s: str) -> datetime:
    return datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")

def filter_year(activities: List[Activity], year: int) -> List[Activity]:
    return [a for a in activities if a.year == year]

def available_years(activities: List[Activity]) -> List[int]:
    return sorted({a.year for a in activities if a.year})

def compute_metrics(activities: List[Activity], year: Optional[int], lang: str = 'es', units: str = 'metric', name: str = 'Tu año') -> Dict[str, Any]:
    if year is None:
        # pick latest year with data
        yrs = available_years(activities)
        year = yrs[-1] if yrs else None
    act = [a for a in activities if a.year == year] if year else list(activities)
    act = sorted(act, key=lambda a: a.start)
    prior = [a for a in activities if year and a.year != year]
    labels_sport = SPORT_LABEL_ES if lang == 'es' else SPORT_LABEL_EN

    byday: Dict[str, List[Activity]] = defaultdict(list)
    for a in act: byday[_iso_day(a.start)].append(a)
    dates = sorted(byday.keys())

    if act:
        start_d = datetime.strptime(dates[0], '%Y-%m-%d').date()
        end_d = datetime.strptime(dates[-1], '%Y-%m-%d').date()
    else:
        today = date.today()
        start_d = date(year or today.year, 1, 1)
        end_d = date(year or today.year, 12, 31)
    span = (end_d - start_d).days + 1

    total_moving = sum(a.moving_s for a in act)
    total_elapsed = sum(a.elapsed_s for a in act)
    total_km = sum(a.distance_m for a in act) / 1000.0
    total_elev = sum(a.elev_gain_m for a in act)
    total_kcal = sum(a.calories for a in act)
    active_days = len(dates)

    # streak
    ds = set(dates)
    streak = 0; best = 0; best_start = None; cur_start = None
    cur = start_d
    while cur <= end_d:
        iso = cur.isoformat()
        if iso in ds:
            if streak == 0: cur_start = cur
            streak += 1
            if streak > best:
                best = streak; best_start = cur_start
        else:
            streak = 0
        cur += timedelta(days=1)

    # days with 2+ sessions
    days_2plus = sum(1 for v in byday.values() if len(v) > 1)
    busiest_day = None
    if byday:
        bd = max(byday.items(), key=lambda kv: (len(kv[1]), sum(x.moving_s for x in kv[1])))
        busiest_day = {
            'date': bd[0], 'sessions': len(bd[1]), 'moving_h': _r(sum(x.moving_s for x in bd[1])/3600, 2)
        }

    # sports
    sport_groups: Dict[str, List[Activity]] = defaultdict(list)
    for a in act: sport_groups[a.sport].append(a)
    sports = []
    for sport, xs in sport_groups.items():
        hours = sum(x.moving_s for x in xs) / 3600.0
        km = sum(x.distance_m for x in xs) / 1000.0
        with_dist = sum(1 for x in xs if (x.distance_m or 0) > 0)
        dist_coverage = (with_dist / len(xs)) if xs else 0.0
        sports.append({
            'key': sport,
            'label': labels_sport.get(sport, sport),
            'color': SPORT_COLORS.get(sport, '#A89B90'),
            'sessions': len(xs),
            'hours': _r(hours, 2),
            'km': _r(km, 1) if with_dist > 0 else None,
            'km_raw': _r(km, 3),
            'distance_coverage': _r(dist_coverage, 3),
            'elev_m': round(sum(x.elev_gain_m for x in xs)),
            'kcal': round(sum(x.calories for x in xs)),
            'days': len(set(_iso_day(x.start) for x in xs)),
            'share_hours': _r((hours / (total_moving/3600.0) * 100.0), 1) if total_moving else 0.0,
        })
    sports.sort(key=lambda s: (-s['hours'], -s['sessions']))
    # rank by distance among those with distance
    dist_sports = [s for s in sports if (s.get('km_raw') or 0) > 0]
    dist_sports.sort(key=lambda s: - (s['km_raw'] or 0))
    for i,s in enumerate(dist_sports): s['distance_rank'] = i+1

    # months
    months = []
    if year:
        for m in range(1,13):
            key = f"{year}-{m:02d}"
            xs = [a for a in act if a.start[:7] == key]
            months.append({
                'key': key,
                'month': m,
                'label': ['ENE','FEB','MAR','ABR','MAY','JUN','JUL','AGO','SEP','OCT','NOV','DIC'][m-1] if lang=='es' else ['JAN','FEB','MAR','APR','MAY','JUN','JUL','AUG','SEP','OCT','NOV','DEC'][m-1],
                'hours': _r(sum(x.moving_s for x in xs)/3600.0, 2),
                'km': _r(sum(x.distance_m for x in xs)/1000.0, 1),
                'sessions': len(xs),
            })
        # trim leading/trailing empty months outside range? keep within actual range
        if act:
            first_m = int(act[0].start[5:7]); last_m = int(act[-1].start[5:7])
            months = [m for m in months if first_m <= m['month'] <= last_m]

    # daily heatmap
    daily = []
    cur = start_d
    while cur <= end_d:
        xs = byday.get(cur.isoformat(), [])
        daily.append({
            'd': cur.isoformat(),
            'h': _r(sum(x.moving_s for x in xs)/3600.0, 2),
            'n': len(xs),
            'km': _r(sum(x.distance_m for x in xs)/1000.0, 1),
            'moving_s': int(sum(x.moving_s for x in xs)),
        })
        cur += timedelta(days=1)

    # records
    def best_by(xs, key, min_key=None):
        ys = xs
        if min_key:
            ys = [x for x in xs if min_key(x)]
        return max(ys, key=key) if ys else None
    rides = [a for a in act if a.sport == 'ride' and a.distance_m > 0]
    runs = [a for a in act if a.sport == 'run' and a.distance_m > 0]
    swims = [a for a in act if a.sport == 'swim']
    longest_ride = best_by(rides, lambda x: x.distance_m)
    longest_run = best_by(runs, lambda x: x.distance_m)
    biggest_climb = best_by([a for a in act if a.elev_gain_m>0], lambda x: x.elev_gain_m)
    longest_session = best_by(act, lambda x: x.moving_s)
    fastest = best_by([a for a in act if a.max_speed_mps>0], lambda x: x.max_speed_mps)
    fastest_avg = best_by([a for a in act if a.distance_m>5000 and a.avg_speed_mps>0], lambda x: x.avg_speed_mps)
    longest_swim = best_by(swims, lambda x: x.moving_s)
    top_cal = best_by([a for a in act if a.calories>0], lambda x: x.calories)

    # weekly best
    wk = defaultdict(float); wkkm = defaultdict(float); wkn = defaultdict(int)
    for a in act:
        d0 = datetime.strptime(a.date,'%Y-%m-%d').date()
        mon = d0 - timedelta(days=d0.weekday())
        wk[mon] += a.moving_s/3600.0
        wkkm[mon] += a.distance_m/1000.0
        wkn[mon] += 1
    best_week = max(wk.items(), key=lambda kv: kv[1]) if wk else None

    def rec_act(a: Optional[Activity], value, unit, extra=None):
        if not a: return None
        o = {'value': value, 'unit': unit, 'date': a.date, 'name': a.name, 'sport': a.sport}
        if extra: o.update(extra)
        return o

    records = {
        'longest_ride': rec_act(longest_ride, _r(longest_ride.distance_m/1000,2) if longest_ride else None, 'km', {'moving_h': _r(longest_ride.moving_s/3600,2), 'elev_m': round(longest_ride.elev_gain_m)}) if longest_ride else None,
        'longest_run': rec_act(longest_run, _r(longest_run.distance_m/1000,2) if longest_run else None, 'km', {'moving_h': _r(longest_run.moving_s/3600,2)}) if longest_run else None,
        'biggest_climb': rec_act(biggest_climb, round(biggest_climb.elev_gain_m) if biggest_climb else None, 'm', {'km': _r(biggest_climb.distance_m/1000,2)}) if biggest_climb else None,
        'longest_session': rec_act(longest_session, _r(longest_session.moving_s/3600,2) if longest_session else None, 'h', {'moving_s': int(longest_session.moving_s)}) if longest_session else None,
        'fastest_max': rec_act(fastest, _r(fastest.max_speed_mps*3.6,1) if fastest else None, 'km/h') if fastest else None,
        'fastest_avg': rec_act(fastest_avg, _r(fastest_avg.avg_speed_mps*3.6,1) if fastest_avg else None, 'km/h') if fastest_avg else None,
        'longest_swim': rec_act(longest_swim, _r(longest_swim.moving_s/3600,2) if longest_swim else None, 'h', {'moving_s': int(longest_swim.moving_s)}) if longest_swim else None,
        'top_calories': rec_act(top_cal, round(top_cal.calories) if top_cal else None, 'kcal') if top_cal else None,
        'busiest_day': busiest_day,
        'best_week': ({
            'start': best_week[0].isoformat(),
            'end': (best_week[0] + timedelta(days=6)).isoformat(),
            'hours': _r(best_week[1], 2),
            'km': _r(wkkm[best_week[0]], 1),
            'sessions': wkn[best_week[0]],
        } if best_week else None),
        'streak': ({'days': best, 'start': best_start.isoformat(), 'end': (best_start + timedelta(days=best-1)).isoformat()} if best_start and best>0 else None),
    }

    # prior year comparisons (same export)
    comparisons = []
    for py in sorted({a.year for a in prior}):
        p = [a for a in prior if a.year == py]
        if not p: continue
        p_total_km = sum(a.distance_m for a in p)/1000.0
        p_total_h = sum(a.moving_s for a in p)/3600.0
        # per-sport comparison
        bys = defaultdict(list)
        for a in p: bys[a.sport].append(a)
        for sport, ys in bys.items():
            cur_s = sport_groups.get(sport, [])
            cur_km = sum(a.distance_m for a in cur_s)/1000.0
            cur_n = len(cur_s)
            prev_km = sum(a.distance_m for a in ys)/1000.0
            prev_n = len(ys)
            comparisons.append({
                'year': py, 'sport': sport, 'label': labels_sport.get(sport,sport),
                'current_sessions': cur_n, 'prior_sessions': prev_n,
                'current_km': _r(cur_km,1), 'prior_km': _r(prev_km,1),
                'current_hours': _r(sum(a.moving_s for a in cur_s)/3600.0,2),
                'prior_hours': _r(sum(a.moving_s for a in ys)/3600.0,2),
            })

    # HR coverage
    hr_acts = [a for a in act if (a.hr.samples or 0) > 0]
    gps_acts = [a for a in act if a.gps.has_track]
    dist_acts = [a for a in act if (a.distance_m or 0) > 0]

    coverage = {
        'hr': {'activities_with_hr': len(hr_acts), 'total': len(act), 'available': len(hr_acts) > 0},
        'gps': {'with_track': len(gps_acts), 'total': len(act), 'available': len(gps_acts) > 0},
        'distance': {
            'with_distance': len(dist_acts), 'total': len(act),
            'by_sport': {s: {'with_distance': sum(1 for x in xs if (x.distance_m or 0)>0), 'total': len(xs)} for s,xs in sport_groups.items()}
        },
        'elevation': {'with_elevation': sum(1 for a in act if (a.elev_gain_m or 0)>0), 'total': len(act)},
        'calories': {'with_calories': sum(1 for a in act if (a.calories or 0)>0), 'total': len(act)},
    }

    warnings = []
    if not coverage['hr']['available']:
        warnings.append({'code':'HR_MISSING','message':'El export no contiene registros de frecuencia cardiaca.' if lang=='es' else 'The export contains no heart-rate records.'})
    for s,c in coverage['distance']['by_sport'].items():
        if c['total']>0 and c['with_distance']==0:
            label = labels_sport.get(s,s)
            warnings.append({'code':'DISTANCE_MISSING_FOR_SPORT','sport':s,'message':(f"{label}: distancia no registrada en {c['total']} sesiones." if lang=='es' else f"{label}: distance not recorded for {c['total']} sessions.")})
    if coverage['gps']['with_track'] == 0 and len(act) > 0:
        warnings.append({'code':'GPS_MISSING','message':'No hay tracks GPS en las actividades.' if lang=='es' else 'No GPS tracks found.'})
    elif 0 < coverage['gps']['with_track'] < len(act):
        warnings.append({'code':'GPS_PARTIAL','message':(f"Solo {coverage['gps']['with_track']} de {len(act)} actividades tienen GPS." if lang=='es' else f"Only {coverage['gps']['with_track']} of {len(act)} activities have GPS.")})
    # partial year
    if year and act:
        if start_d.month > 1 or start_d.day > 15 or end_d.month < 12 or end_d.day < 20:
            warnings.append({'code':'PARTIAL_YEAR','message':(f"Datos del {start_d.isoformat()} al {end_d.isoformat()} (año parcial)." if lang=='es' else f"Data from {start_d.isoformat()} to {end_d.isoformat()} (partial year).")})

    totals = {
        'sessions': len(act),
        'moving_s': int(total_moving),
        'moving_h': _r(total_moving/3600.0, 2),
        'elapsed_s': int(total_elapsed),
        'elapsed_h': _r(total_elapsed/3600.0, 2),
        'distance_km': _r(total_km, 2),
        'elev_m': round(total_elev),
        'calories': round(total_kcal),
        'active_days': active_days,
        'span_days': span,
        'active_days_pct': _r((active_days/span*100.0) if span else 0.0, 1),
        'avg_session_min': _r((total_moving/len(act)/60.0) if act else 0.0, 1),
        'days_2plus': days_2plus,
        'streak_days': best,
    }

    # top climbs
    climbs = sorted([a for a in act if a.elev_gain_m>0], key=lambda x: -x.elev_gain_m)[:5]
    top_climbs = [{'value': round(a.elev_gain_m), 'date': a.date, 'km': _r(a.distance_m/1000.0,1) if a.distance_m else None, 'name': a.name} for a in climbs]

    meta = {
        'tool': 'wrappear',
        'version': '0.1.0',
        'source': 'strava-export',
        'year': year,
        'range': {'start': start_d.isoformat(), 'end': end_d.isoformat(), 'days': span},
        'lang': lang,
        'units': units,
        'generated_at': datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ'),
        'available_years': available_years(activities),
    }

    dataset = {
        'meta': meta,
        'athlete': {'name': name},
        'totals': totals,
        'sports': sports,
        'months': months,
        'daily': daily,
        'records': records,
        'top_climbs': top_climbs,
        'comparisons': comparisons,
        'coverage': coverage,
        'warnings': warnings,
        'countries': [],
        'geo': {'countries': [], 'gps_activities': len(gps_acts), 'no_gps_activities': len(act)-len(gps_acts), 'map_svg': None},
        'credits': {'map': 'Natural Earth (public domain)', 'music': 'none', 'brand': 'Not affiliated with source platforms'},
        'activities_count': len(act),
    }
    return dataset
