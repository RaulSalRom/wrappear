from __future__ import annotations
import argparse, json, os, sys
from .ingest.strava_zip import open_strava_export
from .parse.csv_strava import parse_activities_csv
from .normalize.merge import enrich_with_fits
from .metrics.core import compute_metrics, available_years
from .geo.countries import detect_countries

def cmd_build(args) -> int:
    src = args.input
    if not src:
        print('Error: --in es obligatorio (ZIP o carpeta del export de Strava).', file=sys.stderr)
        return 2
    if not os.path.exists(src):
        print(f'Error: no existe: {src}', file=sys.stderr)
        return 2
    export = open_strava_export(src)
    activities = parse_activities_csv(export.activities_csv)
    if not activities:
        print('Error: no se encontraron actividades en activities.csv.', file=sys.stderr)
        return 2
    fit_stats = enrich_with_fits(activities, export.fit_files)

    years = available_years(activities)
    year = args.year
    if isinstance(year, str) and year.lower() == 'all':
        year = None
    elif year is not None:
        year = int(year)
    if year is None and years:
        year = years[-1]
    if year and year not in years:
        print(f'Error: el año {year} no está en el export. Años disponibles: {years}', file=sys.stderr)
        return 2

    name = args.name or 'Tu año'
    if args.private:
        name = 'Tu año'
    lang = args.lang or 'es'
    units = args.units or 'metric'

    dataset = compute_metrics(activities, year=year, lang=lang, units=units, name=name)
    dataset['meta']['source_path'] = os.path.basename(src)
    dataset['meta']['fit_stats'] = fit_stats
    dataset['meta']['private'] = bool(args.private)

    # geo
    geojson_path = args.countries_geo
    if not geojson_path:
        # bundled
        here = os.path.dirname(__file__)
        geojson_path = os.path.abspath(os.path.join(here, '..', '..', 'web', 'assets', 'geo', 'countries-110m.geojson'))
    if not args.no_geo and os.path.exists(geojson_path):
        year_acts = [a for a in activities if a.year == year]
        geo = detect_countries(year_acts, geojson_path, lang=lang)
        dataset['geo'] = geo
        dataset['countries'] = geo.get('countries', [])
        if geo.get('warning') == 'geo_unavailable':
            dataset['warnings'].append({'code':'GEO_UNAVAILABLE','message':'No se pudo cargar el mapa de países (shapely/geojson).' if lang=='es' else 'Could not load country map (shapely/geojson).'})
    else:
        dataset['warnings'].append({'code':'GEO_SKIPPED','message':'Mapa de países omitido.' if lang=='es' else 'Country map skipped.'})

    # report
    report = {
        'input': os.path.basename(src),
        'year': year,
        'activities_total_in_export': len(activities),
        'activities_in_year': len([a for a in activities if a.year == year]),
        'fit': fit_stats,
        'coverage': dataset['coverage'],
        'warnings': dataset['warnings'],
        'available_years': years,
    }

    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)
    dataset_path = os.path.join(out_dir, 'dataset.json')
    report_path = os.path.join(out_dir, 'report.json')
    with open(dataset_path, 'w', encoding='utf-8') as f:
        json.dump(dataset, f, ensure_ascii=False)
    with open(report_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    # web-friendly dataset
    try:
        from .dataset.web import to_web_dataset
        web = to_web_dataset(dataset)
        web_path = os.path.join(out_dir, 'dataset.web.json')
        with open(web_path, 'w', encoding='utf-8') as f:
            json.dump(web, f, ensure_ascii=False)
        print(f"    wrote {web_path}")
    except Exception as e:
        print(f"    warn[WEB_DATASET]: no se pudo generar dataset.web.json: {e}")

    # human summary
    t = dataset['totals']
    print(f"OK  year={year} activities={t['sessions']} moving_h={t['moving_h']} km={t['distance_km']} elev_m={t['elev_m']}")
    print(f"    gps={dataset['coverage']['gps']['with_track']}/{t['sessions']} hr={dataset['coverage']['hr']['activities_with_hr']}/{t['sessions']}")
    if dataset['warnings']:
        for w in dataset['warnings']:
            print(f"    warn[{w['code']}]: {w['message']}")
    print(f"    wrote {dataset_path}")
    print(f"    wrote {report_path}")
    return 0

def build_parser():
    p = argparse.ArgumentParser(prog='wrappear-core', description='Analyze activity exports and build dataset.json')
    sub = p.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('build', help='Build dataset.json from a Strava export ZIP/folder')
    b.add_argument('--in', dest='input', required=True, help='Path to Strava export ZIP or folder')
    b.add_argument('--year', default=None, help='Year to summarize (default: latest year in export). Use "all" for all.')
    b.add_argument('--out', default='dist', help='Output directory')
    b.add_argument('--name', default=None, help='Display name (default: neutral)')
    b.add_argument('--lang', default='es', choices=['es','en'])
    b.add_argument('--units', default='metric', choices=['metric','imperial'])
    b.add_argument('--private', action='store_true', help='Force neutral name / hide personal labels')
    b.add_argument('--no-geo', action='store_true', help='Skip country detection/map')
    b.add_argument('--countries-geo', default=None, help='Path to countries geojson')
    b.set_defaults(func=cmd_build)
    return p

def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)

# patch: also write web dataset
