from __future__ import annotations
import csv
import posixpath
from typing import Dict, List, Optional
from .base import LoadResult
from .fs import SourceTree
from ..parse.csv_strava import parse_activities_csv
from ..normalize.merge import enrich_with_fits

ACTIVITY_CSV_NAMES = ('activities.csv', 'activities/activities.csv')


def _find_activities_csv(tree: SourceTree) -> Optional[str]:
    names = [f.path for f in tree.files]
    lower = {n.lower(): n for n in names}
    for cand in ACTIVITY_CSV_NAMES:
        if cand in lower:
            return lower[cand]
    for n in names:
        if posixpath.basename(n).lower() == 'activities.csv':
            return n
    return None


def _fit_files(tree: SourceTree) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for f in tree.files:
        if f.ext not in ('.fit', '.fit.gz'):
            continue
        out[f.path] = f.abs_path
        out[posixpath.basename(f.path)] = f.abs_path
    return out


def _read_profile(tree: SourceTree) -> Dict[str, str]:
    for f in tree.files:
        if posixpath.basename(f.path).lower() != 'profile.csv':
            continue
        try:
            with open(f.abs_path, encoding='utf-8-sig', newline='') as fh:
                rows = list(csv.DictReader(fh))
            return rows[0] if rows else {}
        except Exception:
            return {}
    return {}


class StravaAdapter:
    source = 'strava'

    def load(self, tree: SourceTree) -> LoadResult:
        csv_rel = _find_activities_csv(tree)
        if not csv_rel:
            raise FileNotFoundError('No se encontró activities.csv en el export de Strava.')
        csv_abs = tree.abs(csv_rel)
        activities = parse_activities_csv(csv_abs)
        if not activities:
            raise ValueError('El activities.csv no contiene actividades legibles.')

        fits = _fit_files(tree)
        fit_stats = enrich_with_fits(activities, fits)
        for a in activities:
            a.source = 'strava_csv'
            a.source_id = a.source_id or a.id
            a.parse_confidence = 'high'
            a.raw_refs = [csv_rel]
            if a.raw.get('fit_path'):
                a.source = 'strava_csv+fit'
                a.raw_refs.append(a.raw['fit_path'])

        return LoadResult(
            activities=activities,
            source='strava',
            meta={
                'activities_csv': csv_rel,
                'profile': _read_profile(tree),
                'fit_stats': fit_stats,
            },
            stats={
                'scanned': len(tree.files),
                'parsed': len(activities),
                'skipped': 0,
                'unparsed': 0,
                'by_type': {'strava_csv': len(activities)},
                'unparsed_samples': [],
            },
        )
