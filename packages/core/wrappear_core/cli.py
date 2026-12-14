from __future__ import annotations
import argparse
import json
import os
import sys

from .ingest import build_adapter, detect_source, open_source
from .normalize.dedupe import dedupe
from .metrics.core import compute_metrics, available_years
from .geo.countries import detect_countries


def _localize_warning(w, lang: str) -> dict:
    code = w.get('code', 'WARNING')
    if w.get('message'):
        return {'code': code, 'message': w['message']}
    if code == 'UNPARSED_FILES':
        n = w.get('count', 0)
        samples = ', '.join(s.get('file', '?') for s in w.get('samples', [])[:3])
        if lang == 'es':
            msg = f'{n} archivo(s) de actividad no se pudieron parsear.'
            if samples:
                msg += f' Ejemplos: {samples}.'
        else:
            msg = f'{n} activity file(s) could not be parsed.'
            if samples:
                msg += f' Examples: {samples}.'
        return {'code': code, 'message': msg}
    return {'code': code, 'message': code}


def _manifest_hint(tree, limit: int = 8) -> str:
    files = tree.manifest.files
    if not files:
        return 'No vi ningún archivo.'
    names = ', '.join(f.path for f in files[:limit])
    more = '' if len(files) <= limit else f' (+{len(files) - limit} más)'
    return f'Vi {len(files)} archivo(s): {names}{more}.'


def _print_list(tree, det) -> None:
    summary = tree.manifest.summary()
    print(f'source: {det.source} ({det.confidence})')
    if det.reasons:
        print('reasons: ' + '; '.join(det.reasons))
    print(f"manifest: {summary['total_files']} archivos, {summary['total_bytes']} bytes")
    counts = summary['counts']
    if counts:
        print('  ' + ' '.join(f'{k}={v}' for k, v in counts.items()))
    flags = [k for k, v in summary['flags'].items() if v]
    if flags:
        print('  flags: ' + ', '.join(flags))
    skipped = summary['skipped']
    if skipped['total']:
        reasons = ', '.join(f'{k}:{v}' for k, v in skipped['by_reason'].items())
        print(f"  skipped: {skipped['total']} ({reasons})")


def cmd_build(args) -> int:
    src = args.input
    if not src:
        print('Error: --in es obligatorio (ZIP, carpeta o archivo de actividad).', file=sys.stderr)
        return 2
    if not os.path.exists(src):
        print(f'Error: no existe: {src}', file=sys.stderr)
        return 2

    try:
        tree_ctx = open_source(src)
    except (ValueError, FileNotFoundError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 2

    with tree_ctx as tree:
        try:
            det = detect_source(tree.manifest, args.source)
        except ValueError as exc:
            print(f'Error: {exc}', file=sys.stderr)
            return 2

        if args.list:
            _print_list(tree, det)
            return 0

        if det.source == 'unknown':
            print(
                f'Error: no encontré actividades soportadas en {os.path.basename(os.path.abspath(src))}. '
                + _manifest_hint(tree),
                file=sys.stderr,
            )
            return 2
        if det.source in ('garmin', 'apple'):
            print(
                f'Error: detecté un export de {det.source}, pero su adaptador aún no está implementado '
                '(fase 2/3). De momento acepto Strava o carpetas/ZIP con FIT/GPX/TCX.',
                file=sys.stderr,
            )
            return 2

        try:
            result = build_adapter(det.source).load(tree)
        except (NotImplementedError, FileNotFoundError, ValueError) as exc:
            print(f'Error: {exc}', file=sys.stderr)
            return 2

        manifest_summary = tree.manifest.summary()

    loaded = result.activities
    activities, dedupe_stats = dedupe(loaded)
    if not activities:
        print('Error: no se pudo leer ninguna actividad del input.', file=sys.stderr)
        for w in result.warnings:
            print(f"  {_localize_warning(w, args.lang or 'es')['message']}", file=sys.stderr)
        for s in result.stats.get('unparsed_samples', [])[:5]:
            print(f"  {s.get('file')}: {s.get('reason')}", file=sys.stderr)
        return 2
    if args.strict and result.stats.get('unparsed', 0) > 0:
        print(f"Error: {result.stats['unparsed']} archivo(s) no parseables (--strict).", file=sys.stderr)
        for s in result.stats.get('unparsed_samples', [])[:8]:
            print(f"  {s.get('file')}: {s.get('reason')}", file=sys.stderr)
        return 3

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
    if args.private:
        neutral = 'Actividad' if lang == 'es' else 'Activity'
        for a in activities:
            a.name = neutral

    dataset = compute_metrics(activities, year=year, lang=lang, units=units, name=name)
    fit_stats = (result.meta or {}).get('fit_stats') or {}
    dataset['meta']['source_path'] = os.path.basename(src)
    dataset['meta']['source'] = 'strava-export' if det.source == 'strava' else det.source
    dataset['meta']['source_detected'] = det.source
    dataset['meta']['source_confidence'] = det.confidence
    dataset['meta']['source_reasons'] = det.reasons
    dataset['meta']['fit_stats'] = fit_stats
    dataset['meta']['parse_stats'] = result.stats
    dataset['meta']['deduped'] = dedupe_stats['deduped']
    dataset['meta']['private'] = bool(args.private)

    for w in result.warnings:
        dataset['warnings'].append(_localize_warning(w, lang))

    # geo
    geojson_path = args.countries_geo
    if not geojson_path:
        here = os.path.dirname(__file__)
        geojson_path = os.path.abspath(os.path.join(here, '..', '..', 'web', 'assets', 'geo', 'countries-110m.geojson'))
    if not args.no_geo and os.path.exists(geojson_path):
        year_acts = [a for a in activities if a.year == year]
        geo = detect_countries(year_acts, geojson_path, lang=lang)
        dataset['geo'] = geo
        dataset['countries'] = geo.get('countries', [])
        if geo.get('warning') == 'geo_unavailable':
            dataset['warnings'].append({'code': 'GEO_UNAVAILABLE', 'message': 'No se pudo cargar el mapa de países (shapely/geojson).' if lang == 'es' else 'Could not load country map (shapely/geojson).'})
    else:
        dataset['warnings'].append({'code': 'GEO_SKIPPED', 'message': 'Mapa de países omitido.' if lang == 'es' else 'Country map skipped.'})

    report = {
        'input': os.path.basename(src),
        'year': year,
        'source_detected': {
            'source': det.source,
            'confidence': det.confidence,
            'reasons': det.reasons,
        },
        'manifest': manifest_summary,
        'activities_total_in_export': len(loaded),
        'activities_after_dedupe': len(activities),
        'activities_in_year': len([a for a in activities if a.year == year]),
        'fit': fit_stats,
        'parsed_by_type': result.stats.get('by_type', {}),
        'deduped': dedupe_stats['deduped'],
        'unparsed_samples': result.stats.get('unparsed_samples', []),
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
    try:
        from .dataset.web import to_web_dataset
        web = to_web_dataset(dataset)
        web_path = os.path.join(out_dir, 'dataset.web.json')
        with open(web_path, 'w', encoding='utf-8') as f:
            json.dump(web, f, ensure_ascii=False)
        print(f'    wrote {web_path}')
    except Exception as e:
        print(f'    warn[WEB_DATASET]: no se pudo generar dataset.web.json: {e}')

    t = dataset['totals']
    print(
        f"OK  source={det.source} year={year} activities={t['sessions']} "
        f"moving_h={t['moving_h']} km={t['distance_km']} elev_m={t['elev_m']}"
    )
    print(
        f"    gps={dataset['coverage']['gps']['with_track']}/{t['sessions']} "
        f"hr={dataset['coverage']['hr']['activities_with_hr']}/{t['sessions']} "
        f"deduped={dedupe_stats['deduped']}"
    )
    if dataset['warnings']:
        for w in dataset['warnings']:
            print(f"    warn[{w['code']}]: {w['message']}")
    print(f'    wrote {dataset_path}')
    print(f'    wrote {report_path}')
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog='wrappear-core', description='Analyze activity exports and build dataset.json')
    sub = p.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('build', help='Build dataset.json from a Strava export or activity files')
    b.add_argument('--in', dest='input', required=True, help='ZIP, folder or single activity file')
    b.add_argument('--year', default=None, help='Year to summarize (default: latest year in export). Use "all" for all.')
    b.add_argument('--out', default='dist', help='Output directory')
    b.add_argument('--name', default=None, help='Display name (default: neutral)')
    b.add_argument('--lang', default='es', choices=['es', 'en'])
    b.add_argument('--units', default='metric', choices=['metric', 'imperial'])
    b.add_argument('--private', action='store_true', help='Force neutral name / hide personal labels')
    b.add_argument('--no-geo', action='store_true', help='Skip country detection/map')
    b.add_argument('--countries-geo', default=None, help='Path to countries geojson')
    b.add_argument('--source', default='auto', choices=['auto', 'strava', 'garmin', 'files'], help='Force input source (default: auto)')
    b.add_argument('--list', action='store_true', help='Inspect manifest and detected source without generating output')
    b.add_argument('--strict', action='store_true', help='Fail if any activity file cannot be parsed')
    b.set_defaults(func=cmd_build)
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)
