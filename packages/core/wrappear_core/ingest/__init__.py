from __future__ import annotations
from .base import Adapter, LoadResult
from .fs import SourceTree, open_source
from .detect import Detection, detect_source


def build_adapter(source: str) -> Adapter:
    """Devuelve el adaptador de una fuente detectada."""
    if source == 'strava':
        from .strava import StravaAdapter
        return StravaAdapter()
    if source == 'files':
        from .files import FilesAdapter
        return FilesAdapter()
    if source in ('garmin', 'apple'):
        raise NotImplementedError(
            f'La fuente "{source}" se ha detectado pero su adaptador aún no está implementado (fase 2/3).'
        )
    raise ValueError(f'Fuente desconocida: {source}')


__all__ = [
    'Adapter', 'LoadResult', 'SourceTree', 'open_source',
    'Detection', 'detect_source', 'build_adapter',
]
