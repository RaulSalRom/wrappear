from __future__ import annotations
import csv, io, os, re, zipfile
from dataclasses import dataclass
from typing import List, Optional, Dict, Any, Tuple

@dataclass
class StravaExport:
    root: str
    zip_path: Optional[str]
    activities_csv: str
    fit_files: Dict[str, str]  # basename/relative -> absolute path
    profile: Dict[str, str]

ACTIVITY_CSV_NAMES = [
    "activities.csv",
    "activities/activities.csv",
]

def _find_activity_csv(names: List[str]) -> Optional[str]:
    lower = {n.lower(): n for n in names}
    for cand in ACTIVITY_CSV_NAMES:
        if cand in lower:
            return lower[cand]
    # fallback: any csv named activities.csv
    for n in names:
        if os.path.basename(n).lower() == "activities.csv":
            return n
    return None

def _read_profile(z: zipfile.ZipFile, names: List[str]) -> Dict[str, str]:
    # optional; never required
    for n in names:
        if os.path.basename(n).lower() == "profile.csv":
            try:
                with z.open(n) as f:
                    rows = list(csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")))
                return rows[0] if rows else {}
            except Exception:
                return {}
    return {}

def open_strava_export(path: str, extract_dir: Optional[str] = None) -> StravaExport:
    path = os.path.abspath(path)
    if os.path.isdir(path):
        # directory export
        names = []
        for base, _, files in os.walk(path):
            for fn in files:
                full = os.path.join(base, fn)
                names.append(os.path.relpath(full, path))
        csv_name = _find_activity_csv(names)
        if not csv_name:
            raise FileNotFoundError("No se encontró activities.csv en la carpeta del export.")
        fit_files = {}
        for n in names:
            ln = n.lower()
            if ln.endswith('.fit') or ln.endswith('.fit.gz'):
                fit_files[n.replace('\\','/')] = os.path.join(path, n)
                fit_files[os.path.basename(n)] = os.path.join(path, n)
        # profile
        profile = {}
        for n in names:
            if os.path.basename(n).lower() == 'profile.csv':
                try:
                    rows = list(csv.DictReader(open(os.path.join(path,n), encoding='utf-8-sig')))
                    profile = rows[0] if rows else {}
                except Exception:
                    pass
        return StravaExport(root=path, zip_path=None, activities_csv=os.path.join(path,csv_name), fit_files=fit_files, profile=profile)

    if not zipfile.is_zipfile(path):
        raise ValueError(f"El input no es un ZIP ni una carpeta válida: {path}")

    z = zipfile.ZipFile(path)
    names = z.namelist()
    csv_name = _find_activity_csv(names)
    if not csv_name:
        raise FileNotFoundError("No se encontró activities.csv dentro del ZIP de Strava.")
    if extract_dir is None:
        extract_dir = os.path.join(os.path.dirname(path), "_wrappear_extract")
    os.makedirs(extract_dir, exist_ok=True)
    # extract only what we need: activities.csv + fit/gz files + profile
    need = []
    for n in names:
        ln = n.lower()
        if n == csv_name or os.path.basename(ln) == 'profile.csv' or ln.endswith('.fit') or ln.endswith('.fit.gz'):
            need.append(n)
    for n in need:
        # safe extract
        target = os.path.join(extract_dir, n)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        if n.endswith('/'):
            continue
        with z.open(n) as src, open(target, 'wb') as dst:
            dst.write(src.read())
    fit_files = {}
    for n in need:
        ln = n.lower()
        if ln.endswith('.fit') or ln.endswith('.fit.gz'):
            absn = os.path.join(extract_dir, n)
            fit_files[n.replace('\\','/')] = absn
            fit_files[os.path.basename(n)] = absn
    profile = _read_profile(z, names)
    z.close()
    return StravaExport(root=extract_dir, zip_path=path, activities_csv=os.path.join(extract_dir,csv_name), fit_files=fit_files, profile=profile)
