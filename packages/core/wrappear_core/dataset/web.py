from __future__ import annotations
from typing import Dict, Any, List, Optional
from datetime import datetime

def _fmt_es_date(iso: str) -> str:
    if not iso: return ''
    dt = datetime.strptime(iso[:10], '%Y-%m-%d')
    months = ['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic']
    return f"{dt.day} {months[dt.month-1]}"

def _fmt_en_date(iso: str) -> str:
    if not iso: return ''
    dt = datetime.strptime(iso[:10], '%Y-%m-%d')
    months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']
    return f"{months[dt.month-1]} {dt.day}"

def _fmt_date(iso: str, lang: str) -> str:
    return _fmt_es_date(iso) if lang=='es' else _fmt_en_date(iso)

def _fmt_range(a: str,b:str,lang:str) -> str:
    if not a or not b: return ''
    return f"{_fmt_date(a,lang)} – {_fmt_date(b,lang)}"

def _source_label(source: str, lang: str) -> str:
    labels = {
        'strava': ('export de Strava', 'Strava export'),
        'garmin': ('export de Garmin', 'Garmin export'),
        'files': ('archivos de actividad (FIT/GPX/TCX)', 'activity files (FIT/GPX/TCX)'),
        'apple': ('export de Apple Health', 'Apple Health export'),
        'strava-export': ('export de Strava', 'Strava export'),
    }
    pair = labels.get(source or '')
    if pair:
        return pair[0] if lang == 'es' else pair[1]
    return source or ('desconocida' if lang == 'es' else 'unknown')

def to_web_dataset(ds: Dict[str, Any]) -> Dict[str, Any]:
    """Adapt canonical dataset.json to the web template shape."""
    lang = (ds.get('meta') or {}).get('lang','es')
    t = ds.get('totals', {})
    sports = ds.get('sports', [])
    months = ds.get('months', [])
    daily = ds.get('daily', [])
    records = ds.get('records') or {}
    meta = ds.get('meta') or {}
    coverage = ds.get('coverage') or {}
    warnings = ds.get('warnings') or []
    geo = ds.get('geo') or {}
    comparisons = ds.get('comparisons') or []

    # sport helpers
    def sport(key):
        for s in sports:
            if s.get('key') == key: return s
        return None
    swim = sport('swim') or {}
    bike = sport('ride') or {}
    run = sport('run') or {}

    # map km split (only sports with distance)
    dist_total = sum((s.get('km_raw') or 0) for s in sports)
    bike_km = float(bike.get('km_raw') or 0)
    run_km = float(run.get('km_raw') or 0)
    bike_pct = round(bike_km / dist_total * 100, 1) if dist_total else 0
    run_pct = round(run_km / dist_total * 100, 1) if dist_total else 0

    # top climbs
    top_climbs = ds.get('top_climbs') or []

    # calories
    kcal_total = t.get('calories', 0)
    kcal_by = []
    for s in sports:
        if (s.get('kcal') or 0) > 0:
            kcal_by.append({'label': s.get('label'), 'kcal': s.get('kcal'), 'pct': round((s['kcal']/kcal_total*100),1) if kcal_total else 0})
    top_cal = records.get('top_calories') or {}

    # prior comparisons -> simple fields used by template
    prior = {'year': None, 'sessions':0,'km':0,'hours':0,'elev':0,'bike_x':0,'bike_pct':0,'swim25_sessions':0,'swim25_km':0}
    # find ride comparison
    for c in comparisons:
        if c.get('sport') == 'ride' and c.get('prior_km'):
            prior['year'] = c.get('year')
            prior['sessions'] = c.get('prior_sessions',0)
            prior['km'] = c.get('prior_km',0)
            prior['hours'] = c.get('prior_hours',0)
            cur = c.get('current_km') or 0
            prev = c.get('prior_km') or 0
            prior['bike_x'] = round(cur/prev,2) if prev else 0
            prior['bike_pct'] = round((cur/prev-1)*100) if prev else 0
        if c.get('sport') == 'swim':
            prior['swim25_sessions'] = c.get('prior_sessions',0)
            prior['swim25_km'] = c.get('prior_km',0)

    # records formatting
    def hms(hours):
        if hours is None: return ''
        total_s = int(round(float(hours)*3600))
        h = total_s//3600; m = (total_s%3600)//60
        return f"{h} h {m:02d}" if h else f"{m} min"

    lr = records.get('longest_ride') or {}
    lrun = records.get('longest_run') or {}
    bc = records.get('biggest_climb') or {}
    lsess = records.get('longest_session') or {}
    fmax = records.get('fastest_max') or {}
    favg = records.get('fastest_avg') or {}
    lsw = records.get('longest_swim') or {}
    bw = records.get('best_week') or {}
    streak = records.get('streak') or {}
    busy = records.get('busiest_day') or {}

    labels = {
        'date_range': _fmt_range(meta.get('range',{}).get('start'), meta.get('range',{}).get('end'), lang),
        'best_week': _fmt_range(bw.get('start'), bw.get('end'), lang) if bw else '',
        'streak': _fmt_range(streak.get('start'), streak.get('end'), lang) if streak else '',
        'busiest': _fmt_date(busy.get('date',''), lang) if busy else '',
        'longest_ride': _fmt_date(lr.get('date',''), lang) if lr else '',
        'longest_run': _fmt_date(lrun.get('date',''), lang) if lrun else '',
        'fastest': _fmt_date(fmax.get('date',''), lang) if fmax else '',
        'longest_swim': _fmt_date(lsw.get('date',''), lang) if lsw else '',
        'fastest_avg': _fmt_date(favg.get('date',''), lang) if favg else '',
        'biggest_climb': _fmt_date(bc.get('date',''), lang) if bc else '',
        'longest_session': _fmt_date(lsess.get('date',''), lang) if lsess else '',
    }

    # countries
    countries = ds.get('countries') or geo.get('countries') or []
    # ensure fields template expects
    norm_countries = []
    for c in countries:
        norm_countries.append({
            'name': c.get('name'),
            'iso': c.get('iso',''),
            'activities': c.get('activities',0),
            'km': c.get('km',0),
            'days': c.get('days',0),
            'points': c.get('points',0),
        })

    map_svg = geo.get('map_svg') or {}
    # provide safe defaults
    map_svg = {
        'world': map_svg.get('world') or '',
        'zoomCountries': map_svg.get('zoomCountries') or map_svg.get('world') or '',
        'tracks': map_svg.get('tracks') or '',
        'dots': map_svg.get('dots') or '',
        'labels': map_svg.get('labels') or '',
        'routeArt': map_svg.get('routeArt') or 'M 100 900 C 300 700 500 500 700 300 800 200 900 150 920 120',
        'routeArtStart': map_svg.get('routeArtStart') or [100,900],
        'zoomBox': map_svg.get('zoomBox') or [-6.35, 35.78, -5.33, 36.56],
    }

    # texts for template (generic)
    name = (ds.get('athlete') or {}).get('name') or 'Tu año'
    year = meta.get('year') or ''
    range_start = meta.get('range',{}).get('start','')
    range_end = meta.get('range',{}).get('end','')
    partial = any(w.get('code')=='PARTIAL_YEAR' for w in warnings)

    # hero/summary strings
    top_sport = sports[0] if sports else None
    top_dist_sport = max([s for s in sports if (s.get('km_raw') or 0)>0], key=lambda s:s['km_raw'], default=None)
    top_time_sport = sports[0] if sports else None

    # distance callout
    has_any_distance = (t.get('distance_km') or 0) > 0
    hr_available = (coverage.get('hr') or {}).get('available')
    hr_count = (coverage.get('hr') or {}).get('activities_with_hr', 0)

    # record cards (generic)
    record_cards = []
    if lrun: record_cards.append({'icon':'run','value': lrun.get('value'), 'unit':'km','label': 'Carrera más larga' if lang=='es' else 'Longest run', 'date': labels['longest_run']})
    if fmax: record_cards.append({'icon':'speed','value': fmax.get('value'), 'unit':'km/h','label': 'Velocidad punta' if lang=='es' else 'Top speed', 'date': labels['fastest']})
    if bw: record_cards.append({'icon':'calendar','value': bw.get('hours'), 'unit':'h','label': 'Semana más fuerte' if lang=='es' else 'Biggest week', 'date': labels['best_week']})
    if streak: record_cards.append({'icon':'flame','value': streak.get('days'), 'unit':'días' if lang=='es' else 'days','label': 'Racha' if lang=='es' else 'Streak', 'date': labels['streak']})
    if busy: record_cards.append({'icon':'clock','value': busy.get('sessions'), 'unit':'sesiones' if lang=='es' else 'sessions','label': 'Día más loco' if lang=='es' else 'Busiest day', 'date': labels['busiest']})
    if lsw: record_cards.append({'icon':'wave','value': hms(lsw.get('value')), 'unit':'','label': 'Nado más largo' if lang=='es' else 'Longest swim', 'date': labels['longest_swim']})

    web = {
        'meta': meta,
        'athlete': {'name': name},
        'year': year,
        'range': meta.get('range',{}),
        'totals': {
            'sessions': t.get('sessions',0),
            'moving_h': t.get('moving_h',0),
            'elapsed_h': t.get('elapsed_h',0),
            'km': t.get('distance_km',0),
            'elev': t.get('elev_m',0),
            'kcal': t.get('calories',0),
            'active_days': t.get('active_days',0),
            'pct_days': t.get('active_days_pct',0),
            'avg_session_min': t.get('avg_session_min',0),
            'days_2plus': t.get('days_2plus',0),
            'streak': t.get('streak_days',0),
            'streak_start': streak.get('start'),
            'everest': round((t.get('elev_m',0) or 0)/8849, 2),
        },
        'sports': sports,
        'months': months,
        'daily': [{'d':d['d'],'h':d['h'],'n':d['n'],'km':d.get('km',0)} for d in daily],
        'prior': prior,
        'countries': norm_countries,
        'country_notes': {
            'gps_activities': geo.get('gps_activities', (coverage.get('gps') or {}).get('with_track',0)),
            'no_gps': geo.get('no_gps_activities', (coverage.get('gps') or {}).get('total',0) - (coverage.get('gps') or {}).get('with_track',0)),
            'borders': max(len(norm_countries)-1, 0),
        },
        'records': {
            'longest_ride': {'value': lr.get('value'), 'unit':'km', 'date': lr.get('date'), 'name': lr.get('name',''), 'hours': lr.get('moving_h'), 'elev_m': lr.get('elev_m')} if lr else None,
            'biggest_climb': {'value': bc.get('value'), 'unit':'m', 'date': bc.get('date'), 'name': bc.get('name','')} if bc else None,
            'longest_session': {'value': hms(lsess.get('value')) if lsess else None, 'date': lsess.get('date') if lsess else None} if lsess else None,
            'longest_run': {'value': lrun.get('value'), 'unit':'km', 'date': lrun.get('date'), 'name': lrun.get('name','')} if lrun else None,
            'fastest': {'value': fmax.get('value'), 'unit':'km/h', 'date': fmax.get('date')} if fmax else None,
            'fastest_avg': {'value': favg.get('value'), 'unit':'km/h', 'date': favg.get('date')} if favg else None,
            'best_week': bw,
            'busiest': busy,
            'longest_swim': {'value': hms(lsw.get('value')), 'date': lsw.get('date')} if lsw else None,
        },
        'top_climbs': top_climbs,
        'calories': {'total': kcal_total, 'top': top_cal.get('value'), 'top_date': top_cal.get('date'), 'by_sport': kcal_by},
        'hr': {'available': bool(hr_available), 'activities': t.get('sessions',0), 'records': hr_count},
        'maps': map_svg,
        'labels': labels,
        'coverage': coverage,
        'warnings': warnings,
        'ui': {
            'lang': lang,
            'name': name,
            'year': year,
            'range_label': labels['date_range'],
            'partial_year': partial,
            'has_distance': has_any_distance,
            'has_gps': (coverage.get('gps') or {}).get('with_track',0) > 0,
            'hr_available': bool(hr_available),
            'top_sport_label': (top_time_sport or {}).get('label'),
            'top_dist_sport_label': (top_dist_sport or {}).get('label'),
            'bike_km_pct': bike_pct,
            'run_km_pct': run_pct,
            'record_cards': record_cards,
            'no_distance_sports': [s for s in sports if s.get('sessions',0)>0 and (s.get('distance_coverage') or 0) == 0],
        },
        'method': [w.get('message') for w in warnings] + [
            (f"Fuente detectada: {_source_label(meta.get('source_detected') or meta.get('source'), lang)}."
             if lang=='es' else
             f"Detected source: {_source_label(meta.get('source_detected') or meta.get('source'), lang)}."),
            ('Calculado localmente con wrappear. Sin datos inventados.' if lang=='es' else 'Computed locally with wrappear. No invented data.'),
        ],
    }
    return web
