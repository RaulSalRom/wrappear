from __future__ import annotations
import json, os
from typing import List, Dict, Any, Optional, Tuple
from collections import Counter, defaultdict

try:
    from shapely.geometry import shape, Point
    from shapely.strtree import STRtree
except Exception:  # pragma: no cover
    shape = None
    Point = None
    STRtree = None

# Minimal name->ISO A2 for common cases; fallback to NAME.
ISO_BY_NAME = {
    'Spain':'ES','France':'FR','Portugal':'PT','Italy':'IT','Germany':'DE','United Kingdom':'GB','United States of America':'US',
    'Morocco':'MA','Andorra':'AD','Switzerland':'CH','Netherlands':'NL','Belgium':'BE','Ireland':'IE','Austria':'AT',
    'Canada':'CA','Mexico':'MX','Argentina':'AR','Chile':'CL','Colombia':'CO','Peru':'PE','Brazil':'BR',
}

def load_geojson(path: str) -> Dict[str, Any]:
    return json.load(open(path, encoding='utf-8'))

def detect_countries(activities: List[Dict[str,Any]]|List[Any], geojson_path: str, lang: str='es') -> Dict[str, Any]:
    """Mutates activities (if objects) by setting country/country_code; returns geo summary."""
    if shape is None or not os.path.exists(geojson_path):
        return {'countries': [], 'gps_activities': 0, 'no_gps_activities': 0, 'map_svg': None, 'warning': 'geo_unavailable'}
    geo = load_geojson(geojson_path)
    feats = geo.get('features', [])
    geoms = []
    meta = []
    for f in feats:
        try:
            g = shape(f['geometry'])
        except Exception:
            continue
        geoms.append(g)
        props = f.get('properties', {})
        name = props.get('NAME') or props.get('ADMIN') or props.get('name') or 'Unknown'
        iso = props.get('ISO_A2') or props.get('iso_a2') or ISO_BY_NAME.get(name) or ''
        if iso == '-99': iso = ISO_BY_NAME.get(name,'')
        meta.append({'name': name, 'iso': iso})
    if not geoms:
        return {'countries': [], 'gps_activities': 0, 'no_gps_activities': 0, 'map_svg': None}
    tree = STRtree(geoms)

    def country_of(lat, lon):
        p = Point(lon, lat)
        for i in tree.query(p):
            gi = int(i) if not hasattr(i,'geom_type') else None
            # shapely 2 returns indices
            if gi is None:
                # older shapely may return geoms; handle by identity
                try:
                    gi = geoms.index(i)
                except ValueError:
                    continue
            g = geoms[gi]
            try:
                if g.contains(p):
                    return meta[gi]
            except Exception:
                continue
        # nearest fallback for coastal points
        try:
            nearest = None; nd = 1e18
            for i,g in enumerate(geoms):
                d = g.distance(p)
                if d < nd: nd = d; nearest = i
            # ~0.01 deg ~ 1km; allow small tolerance
            if nearest is not None and nd < 0.05:
                return meta[nearest]
        except Exception:
            pass
        return None

    # normalize access
    def get_track(a):
        return getattr(a, 'track', None) if not isinstance(a, dict) else a.get('track')
    def set_country(a, name, iso):
        if isinstance(a, dict):
            a['country']=name; a['country_code']=iso
        else:
            a.country=name; a.country_code=iso
    def get_date(a):
        return getattr(a,'date',None) if not isinstance(a,dict) else (a.get('start','')[:10])
    def get_dist_km(a):
        if isinstance(a,dict): return (a.get('distance_m') or 0)/1000.0
        return (a.distance_m or 0)/1000.0

    counts = Counter(); km = defaultdict(float); days = defaultdict(set); points = Counter(); gps_acts=0
    for a in activities:
        tr = get_track(a) or []
        if tr: gps_acts += 1
        cc = Counter()
        for pt in tr:
            if not pt or len(pt) < 2: continue
            lat, lon = float(pt[0]), float(pt[1])
            info = country_of(lat, lon)
            if info:
                cc[info['name']] += 1
        if cc:
            top = cc.most_common(1)[0][0]
            # get iso
            iso = ''
            for k,_ in cc.most_common():
                # find iso
                for m in meta:
                    if m['name']==k: iso=m['iso']; break
                if iso: break
            set_country(a, top, iso)
            counts[top] += 1
            km[top] += get_dist_km(a)
            d = get_date(a)
            if d: days[top].add(d)
            points[top] += sum(cc.values())

    countries = []
    for name,c in counts.most_common():
        iso = ISO_BY_NAME.get(name,'')
        for m in meta:
            if m['name']==name and m.get('iso'): iso=m['iso']; break
        countries.append({'name': name, 'iso': iso, 'activities': c, 'km': round(km[name],1), 'days': len(days[name]), 'points': int(points[name])})

    map_svg = build_world_svg(geo, highlight={c['name'] for c in countries})
    return {
        'countries': countries,
        'gps_activities': gps_acts,
        'no_gps_activities': len(activities) - gps_acts,
        'map_svg': {'world': map_svg, 'zoom': None, 'tracks': None, 'labels': None, 'zoomBox': None}
    }

def _rings(geom):
    out=[]
    if geom.is_empty: return out
    gt = geom.geom_type
    if gt == 'Polygon':
        out.append(list(geom.exterior.coords))
    elif gt == 'MultiPolygon':
        for p in geom.geoms:
            if not p.is_empty: out.append(list(p.exterior.coords))
    return out

def _path(coords, project, prec=1):
    pts=[project(lon,lat) for lon,lat in coords]
    if len(pts) < 3: return ''
    return 'M' + ' '.join(f'{x:.{prec}f},{y:.{prec}f}' for x,y in pts) + 'Z'

def build_world_svg(geo: Dict[str,Any], highlight=set()) -> str:
    def proj(lon,lat):
        x = (lon + 180) / 360 * 1000
        y = (84 - lat) / 144 * 520
        return x,y
    parts=[]
    for f in geo.get('features',[]):
        props=f.get('properties',{})
        name = props.get('NAME') or props.get('ADMIN') or ''
        if name == 'Antarctica': continue
        try:
            g = shape(f['geometry']).simplify(0.25, preserve_topology=True)
        except Exception:
            continue
        ds=[]
        for ring in _rings(g):
            if len(ring) < 4: continue
            ds.append(_path(ring, proj, 1))
        if ds:
            cls = 'country es' if name in highlight else 'country'
            parts.append(f'<path class="{cls}" d="{" ".join(ds)}"/>')
    return ''.join(parts)
