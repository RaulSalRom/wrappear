from __future__ import annotations
from dataclasses import dataclass, field
from typing import List
from .fs import Manifest

KNOWN_OVERRIDES = ('auto', 'strava', 'garmin', 'files')


@dataclass
class Detection:
    source: str  # strava | garmin | apple | files | unknown
    confidence: str  # high | medium | low | none | forced
    reasons: List[str] = field(default_factory=list)


def _activity_count(m: Manifest) -> int:
    return sum(m.counts.get(e, 0) for e in ('.fit', '.fit.gz', '.gpx', '.tcx'))


def detect_source(manifest: Manifest, override: str = 'auto') -> Detection:
    """Detección por firmas del manifiesto, no por confianza ciega en rutas."""
    override = (override or 'auto').lower()
    if override not in KNOWN_OVERRIDES:
        raise ValueError(f'--source no válido: {override}. Usa: {", ".join(KNOWN_OVERRIDES)}.')
    if override != 'auto':
        return Detection(override, 'forced', [f'forzado con --source {override}'])

    flags = manifest.flags
    has_csv = flags.get('has_activities_csv')
    has_fit = manifest.counts.get('.fit', 0) + manifest.counts.get('.fit.gz', 0) > 0
    has_activity_files = _activity_count(manifest) > 0

    if flags.get('has_di_connect') or flags.get('has_summarized_activities'):
        return Detection('garmin', 'high', ['DI_CONNECT/ o summarizedActivities*.json'])
    if flags.get('has_export_xml'):
        return Detection('apple', 'high', ['export.xml (Apple Health)'])
    if has_csv and (has_fit or flags.get('has_activities_dir')):
        return Detection('strava', 'high', ['activities.csv + actividades'])
    if has_csv:
        return Detection('strava', 'medium', ['activities.csv sin archivos FIT'])
    if has_activity_files:
        return Detection('files', 'medium', ['archivos FIT/GPX/TCX sueltos'])
    return Detection('unknown', 'none', ['sin firmas de actividad conocidas'])
