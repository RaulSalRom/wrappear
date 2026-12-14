from __future__ import annotations
import os
import posixpath
import shutil
import tempfile
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Optional

ACTIVITY_EXTS = ('.fit', '.fit.gz', '.gpx', '.tcx')
EXTRACT_EXTS = ACTIVITY_EXTS + ('.csv',)
EXTRACT_CSV_NAMES = ('activities.csv', 'profile.csv')
MAX_EXTRACT_BYTES = 256 * 1024 * 1024
SKIPPED_SAMPLES = 12


def ext_of(name: str) -> str:
    low = name.lower()
    if low.endswith('.fit.gz'):
        return '.fit.gz'
    return os.path.splitext(low)[1]


def _safe_rel(name: str) -> Optional[str]:
    """Normaliza una ruta del ZIP y rechaza absolutas, .., unidades y symlinks."""
    rel = name.replace('\\', '/').strip()
    if not rel or rel.startswith('/') or ':' in rel:
        return None
    rel = posixpath.normpath(rel)
    if rel in ('.', '..') or rel.startswith('../'):
        return None
    return rel


def _is_symlink(info: zipfile.ZipInfo) -> bool:
    # Los ZIP guardan el modo POSIX en los bits altos de external_attr.
    return (info.external_attr >> 16) & 0o170000 == 0o120000


def _useful(rel: str, ext: str) -> bool:
    if ext in ACTIVITY_EXTS:
        return True
    return ext == '.csv' and posixpath.basename(rel).lower() in EXTRACT_CSV_NAMES


@dataclass
class SourceFile:
    path: str  # ruta relativa con "/"
    size: int
    ext: str
    abs_path: Optional[str] = None  # solo si está disponible/extraído


@dataclass
class Manifest:
    files: List[SourceFile] = field(default_factory=list)
    counts: Dict[str, int] = field(default_factory=dict)
    flags: Dict[str, bool] = field(default_factory=dict)
    skipped: List[Dict[str, str]] = field(default_factory=list)
    total_bytes: int = 0

    def summary(self) -> Dict[str, object]:
        by_reason = Counter(s.get('reason', '?') for s in self.skipped)
        return {
            'total_files': len(self.files),
            'total_bytes': self.total_bytes,
            'counts': dict(sorted(self.counts.items())),
            'flags': dict(sorted(self.flags.items())),
            'skipped': {
                'total': len(self.skipped),
                'by_reason': dict(by_reason),
                'samples': self.skipped[:SKIPPED_SAMPLES],
            },
        }


class SourceTree:
    """ZIP/carpeta/archivo abierto, indexado y con extracción segura a temp."""

    def __init__(self, root: str, manifest: Manifest, kind: str,
                 tmp: Optional[tempfile.TemporaryDirectory] = None):
        self.root = root
        self.manifest = manifest
        self.kind = kind  # zip | dir | file
        self._tmp = tmp

    @property
    def files(self) -> List[SourceFile]:
        return [f for f in self.manifest.files if f.abs_path]

    def abs(self, rel: str) -> Optional[str]:
        for f in self.manifest.files:
            if f.path == rel:
                return f.abs_path
        return None

    def close(self) -> None:
        if self._tmp is not None:
            self._tmp.cleanup()
            self._tmp = None

    def __enter__(self) -> 'SourceTree':
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def _finish_manifest(files: List[SourceFile], skipped: List[Dict[str, str]]) -> Manifest:
    counts = Counter(f.ext or '(sin ext)' for f in files)
    flags = {
        'has_activities_csv': any(posixpath.basename(f.path).lower() == 'activities.csv' for f in files),
        'has_profile_csv': any(posixpath.basename(f.path).lower() == 'profile.csv' for f in files),
        'has_activities_dir': any(f.path.lower().startswith('activities/') for f in files),
        'has_di_connect': any('/di_connect/' in f'/{f.path.lower()}/' for f in files),
        'has_summarized_activities': any(
            posixpath.basename(f.path).lower().startswith('summarizedactivities')
            and f.path.lower().endswith('.json')
            for f in files
        ),
        'has_export_xml': any(posixpath.basename(f.path).lower() == 'export.xml' for f in files),
    }
    return Manifest(
        files=files,
        counts=dict(counts),
        flags=flags,
        skipped=skipped,
        total_bytes=sum(f.size for f in files),
    )


def _open_zip(path: str, cache_dir: Optional[str]) -> SourceTree:
    if not zipfile.is_zipfile(path):
        raise ValueError(f'El archivo no es un ZIP válido: {path}')
    tmp = tempfile.TemporaryDirectory(prefix='wrappear-', dir=cache_dir)
    root = os.path.realpath(tmp.name)
    files: List[SourceFile] = []
    skipped: List[Dict[str, str]] = []
    extracted: set[str] = set()
    try:
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                if info.is_dir():
                    continue
                rel = _safe_rel(info.filename)
                if rel is None:
                    skipped.append({'path': info.filename, 'reason': 'unsafe_path'})
                    continue
                if _is_symlink(info):
                    skipped.append({'path': rel, 'reason': 'symlink'})
                    continue
                sf = SourceFile(path=rel, size=info.file_size, ext=ext_of(rel))
                files.append(sf)
                if not _useful(rel, sf.ext):
                    skipped.append({'path': rel, 'reason': 'not_needed'})
                    continue
                if sf.size > MAX_EXTRACT_BYTES:
                    skipped.append({'path': rel, 'reason': 'too_big'})
                    continue
                if rel in extracted:
                    skipped.append({'path': rel, 'reason': 'duplicate'})
                    continue
                target = os.path.join(root, *rel.split('/'))
                real = os.path.realpath(target)
                if real != root and not real.startswith(root + os.sep):
                    skipped.append({'path': rel, 'reason': 'unsafe_path'})
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with z.open(info) as src, open(target, 'wb') as dst:
                    shutil.copyfileobj(src, dst)
                sf.abs_path = target
                extracted.add(rel)
    except Exception:
        tmp.cleanup()
        raise
    return SourceTree(root=root, manifest=_finish_manifest(files, skipped), kind='zip', tmp=tmp)


def _open_dir(path: str) -> SourceTree:
    root = os.path.abspath(path)
    files: List[SourceFile] = []
    for base, _, names in os.walk(root):
        for name in names:
            full = os.path.join(base, name)
            rel = os.path.relpath(full, root).replace(os.sep, '/')
            try:
                size = os.path.getsize(full)
            except OSError:
                size = 0
            files.append(SourceFile(path=rel, size=size, ext=ext_of(rel), abs_path=full))
    files.sort(key=lambda f: f.path)
    return SourceTree(root=root, manifest=_finish_manifest(files, []), kind='dir')


def _open_file(path: str) -> SourceTree:
    full = os.path.abspath(path)
    rel = os.path.basename(full)
    ext = ext_of(rel)
    if ext not in ACTIVITY_EXTS and rel.lower() not in EXTRACT_CSV_NAMES:
        raise ValueError(
            f'Archivo no soportado: {rel}. Esperaba un ZIP, una carpeta o un archivo '
            f'{", ".join(ACTIVITY_EXTS)}.'
        )
    sf = SourceFile(path=rel, size=os.path.getsize(full), ext=ext, abs_path=full)
    return SourceTree(root=os.path.dirname(full), manifest=_finish_manifest([sf], []), kind='file')


def open_source(path: str, cache_dir: Optional[str] = None) -> SourceTree:
    """Abre un ZIP, una carpeta o un archivo suelto como SourceTree."""
    path = os.path.abspath(path)
    if os.path.isdir(path):
        return _open_dir(path)
    if os.path.isfile(path):
        if zipfile.is_zipfile(path):
            return _open_zip(path, cache_dir)
        return _open_file(path)
    raise FileNotFoundError(f'No existe: {path}')
