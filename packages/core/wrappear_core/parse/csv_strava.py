from __future__ import annotations
import csv, re
from datetime import datetime
from typing import List, Dict, Any, Optional
from ..normalize.model import Activity, HR, GPS

MONTHS = {
    'ene':1,'feb':2,'mar':3,'abr':4,'may':5,'jun':6,'jul':7,'ago':8,'sep':9,'sept':9,'oct':10,'nov':11,'dic':12,
    'jan':1,'february':2,'mar':3,'apr':4,'may':5,'jun':6,'jul':7,'aug':8,'sep':9,'oct':10,'nov':11,'dec':12,
}

SPORT_MAP = {
    'ride':'ride','bicicleta':'ride','bike':'ride','mountainbikeride':'ride','roadbike':'ride','virtualride':'ride','ebikeride':'ride','gravelride':'ride',
    'run':'run','carrera':'run','trailrun':'run','virtualrun':'run','treadmill':'run','caminar':'walk','walk':'walk','hike':'hike','senderismo':'hike',
    'swim':'swim','natación':'swim','natacion':'swim','openwaterswim':'swim',
    'workout':'workout','entrenamiento':'workout','entrenamiento con pesas':'weights','weighttraining':'weights','pesas':'weights','strengthtraining':'weights',
    'yoga':'yoga','rowing':'row','remo':'row',
    # TCX/FIT/Garmin habituales (clave con espacios/guiones ya normalizados)
    'running':'run','cycling':'ride','biking':'ride','walking':'walk','hiking':'hike','swimming':'swim',
    'roadbiking':'ride','roadbike':'ride','mountainbiking':'ride','gravelcycling':'ride','gravelride':'ride',
    'indoorcycling':'ride','virtualcycling':'ride','lapswimming':'swim','openwaterswimming':'swim',
    'strength_training':'weights','training':'workout','generic':'other','multisport':'other',
}

SPORT_LABEL_ES = {
    'ride':'Bicicleta','run':'Carrera','swim':'Natación','walk':'Caminata','hike':'Senderismo','workout':'Entrenamiento','weights':'Pesas','yoga':'Yoga','row':'Remo','other':'Otro'
}
SPORT_LABEL_EN = {
    'ride':'Ride','run':'Run','swim':'Swim','walk':'Walk','hike':'Hike','workout':'Workout','weights':'Weights','yoga':'Yoga','row':'Rowing','other':'Other'
}
SPORT_COLORS = {
    'ride':'#FF7A1A','run':'#FFE0B8','swim':'#FFC47D','workout':'#B96A3C','weights':'#8C5232','walk':'#7CC9A6','hike':'#4DAA7A','yoga':'#D7A7FF','row':'#7FB4FF','other':'#A89B90'
}

def norm_sport(raw: str) -> str:
    k = (raw or '').strip().lower()
    k = k.replace('-', '').replace('_', '').replace(' ', '')
    # try exact with spaces removed first for spanish multiword
    k2 = (raw or '').strip().lower()
    if k2 in SPORT_MAP: return SPORT_MAP[k2]
    if k in SPORT_MAP: return SPORT_MAP[k]
    # contains heuristics
    for kk,v in SPORT_MAP.items():
        kk2 = kk.replace(' ','')
        if kk2 and kk2 in k: return v
    return 'other'

def parse_date(s: str) -> Optional[str]:
    s = (s or '').strip().strip('"')
    if not s: return None
    # Spanish Strava: "13 dic 2026, 7:37:03" or "6 may 2026, 20:45:09"
    m = re.match(r"(\d{1,2})\s+([A-Za-záéíóúñ\.]+)\s+(\d{4}),?\s+(\d{1,2}):(\d{2}):(\d{2})", s, re.I)
    if m:
        d, mon, y, H, M, S = m.groups()
        monk = mon.lower().strip('.')
        monn = MONTHS.get(monk[:4] if monk.startswith('sept') else monk[:3])
        if not monn: monn = MONTHS.get(monk)
        if monn:
            return f"{int(y):04d}-{monn:02d}-{int(d):02d}T{int(H):02d}:{int(M):02d}:{int(S):02d}"
    # ISO
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S UTC", "%b %d, %Y, %I:%M:%S %p"):
        try:
            return datetime.strptime(s.replace(' UTC',''), fmt).strftime("%Y-%m-%dT%H:%M:%S")
        except Exception:
            pass
    # fallback: extract year-month-day
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2}):(\d{2})", s)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}T{m.group(4)}:{m.group(5)}:{m.group(6)}"
    return None

def _to_float(s: Any) -> float:
    if s is None: return 0.0
    s = str(s).strip().strip('"')
    if not s: return 0.0
    # handle spanish decimal comma; if both . and , present assume . thousands , decimal
    if ',' in s and '.' in s:
        if s.rfind(',') > s.rfind('.'):
            s = s.replace('.', '').replace(',', '.')
        else:
            s = s.replace(',', '')
    elif ',' in s:
        # could be decimal comma
        parts = s.split(',')
        if len(parts) == 2 and len(parts[1]) <= 3:
            s = s.replace(',', '.')
        else:
            s = s.replace(',', '')
    try:
        return float(s)
    except Exception:
        # strip non numeric except dot minus
        s2 = re.sub(r"[^0-9.\-]", "", s)
        try: return float(s2) if s2 else 0.0
        except Exception: return 0.0

def _pick(row: List[str], idx: int) -> str:
    return row[idx] if idx < len(row) else ''

def parse_activities_csv(csv_path: str) -> List[Activity]:
    rows = list(csv.reader(open(csv_path, encoding='utf-8-sig', newline='')))
    if not rows:
        return []
    header = rows[0]
    # Build index map allowing duplicate names; we care about specific positions observed in Strava exports.
    # Known Strava ES layout (from real export): 0 id,1 date,2 name,3 type,4 desc,5 elapsed,6 distance,7 max_hr,8 rel_effort,
    # 12 filename, 15 elapsed.1,16 moving,17 distance.1,18 max_speed,19 avg_speed,20 elev_gain,21 elev_loss,34 calories
    # But be resilient: locate by header names when possible.
    def find_all(name: str) -> List[int]:
        name = name.lower().strip()
        return [i for i,h in enumerate(header) if h.lower().strip() == name]
    def find_one(*names: str) -> Optional[int]:
        for n in names:
            xs = find_all(n)
            if xs: return xs[0]
        return None

    # prefer the "seconds/meters" duplicates by taking the last occurrence for some fields
    def find_last(*names: str) -> Optional[int]:
        for n in names:
            xs = find_all(n)
            if xs: return xs[-1]
        return None

    idx_id = find_one('activity id','id de actividad')
    idx_date = find_one('activity date','fecha de la actividad')
    idx_name = find_one('activity name','nombre de la actividad')
    idx_type = find_one('activity type','tipo de actividad')
    idx_file = find_one('filename','nombre del archivo')
    idx_elapsed = find_last('elapsed time','tiempo transcurrido')
    idx_moving = find_last('moving time','tiempo en movimiento')
    idx_dist = find_last('distance','distancia')
    idx_elev = find_last('elevation gain','desnivel positivo')
    idx_elev_loss = find_last('elevation loss','desnivel negativo')
    idx_cal = find_one('calories','calorías','calorias')
    idx_max_speed = find_last('max speed','velocidad máxima','velocidad maxima')
    idx_avg_speed = find_last('average speed','velocidad promedio')
    idx_max_hr = find_one('max heart rate','frecuencia cardiaca máxima','frecuencia cardiaca maxima')
    idx_avg_hr = find_one('average heart rate','frecuencia cardiaca promedio')

    # Fallback to known positions if headers missing (Strava ES typical)
    def g(i, fallback): return i if i is not None else fallback
    idx_id=g(idx_id,0); idx_date=g(idx_date,1); idx_name=g(idx_name,2); idx_type=g(idx_type,3)
    idx_file=g(idx_file,12); idx_elapsed=g(idx_elapsed,15); idx_moving=g(idx_moving,16); idx_dist=g(idx_dist,17)
    idx_max_speed=g(idx_max_speed,18); idx_avg_speed=g(idx_avg_speed,19); idx_elev=g(idx_elev,20); idx_elev_loss=g(idx_elev_loss,21)
    idx_cal=g(idx_cal,34); idx_max_hr=g(idx_max_hr,31 if len(header)>31 else 7); idx_avg_hr=g(idx_avg_hr,32 if len(header)>32 else -1)

    out: List[Activity] = []
    for row in rows[1:]:
        if not row or len(row) < 4: continue
        dt = parse_date(_pick(row, idx_date))
        if not dt: continue
        sport_raw = _pick(row, idx_type).strip()
        sport = norm_sport(sport_raw)
        fname = _pick(row, idx_file).strip()
        moving = _to_float(_pick(row, idx_moving))
        elapsed = _to_float(_pick(row, idx_elapsed))
        dist = _to_float(_pick(row, idx_dist))
        # Strava CSV distance in meters for the second column; sometimes km for first. Heuristic: if moving>0 and dist>0 and dist/moving*3.6 < 0.5? no.
        # Real export: dist is meters (83192.0). Keep as meters.
        # But some exports give km; detect: if sport is ride/run and dist>0 and dist < 500 and moving>600 it's probably km.
        if dist > 0 and moving > 0:
            mps = dist / moving
            if sport in ('ride','run','walk','hike') and mps < 0.8 and dist < 1000:
                # likely km
                dist = dist * 1000
        max_hr = _to_float(_pick(row, idx_max_hr)) if idx_max_hr >= 0 else 0.0
        avg_hr = _to_float(_pick(row, idx_avg_hr)) if idx_avg_hr >= 0 else 0.0
        a = Activity(
            id=str(_pick(row, idx_id).strip() or f"row-{len(out)}"),
            source_file=fname or None,
            start=dt,
            sport=sport,
            sport_raw=sport_raw,
            name=_pick(row, idx_name).strip(),
            moving_s=moving,
            elapsed_s=elapsed,
            distance_m=dist,
            elev_gain_m=_to_float(_pick(row, idx_elev)),
            elev_loss_m=_to_float(_pick(row, idx_elev_loss)),
            calories=_to_float(_pick(row, idx_cal)),
            avg_speed_mps=_to_float(_pick(row, idx_avg_speed)),
            max_speed_mps=_to_float(_pick(row, idx_max_speed)),
            hr=HR(avg=avg_hr or None, max=max_hr or None, samples=1 if (avg_hr or max_hr) else 0),
            gps=GPS(),
            track=[],
            raw={"filename": fname}
        )
        out.append(a)
    return out
