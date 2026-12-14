from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any

@dataclass
class HR:
    avg: Optional[float] = None
    max: Optional[float] = None
    samples: int = 0

@dataclass
class GPS:
    has_track: bool = False
    points: int = 0
    bbox: Optional[List[float]] = None  # [minlat,minlon,maxlat,maxlon]

@dataclass
class Activity:
    id: str
    source_file: Optional[str]
    start: str  # ISO local-ish string from export
    sport: str  # normalized: ride, run, swim, walk, hike, workout, weights, other
    sport_raw: str
    name: str
    # provenance
    source: str = 'unknown'  # strava_csv | fit | gpx | tcx | combinación con "+"
    source_id: Optional[str] = None
    tz: Optional[str] = None
    parse_confidence: str = 'unknown'  # high | medium | low
    raw_refs: List[str] = field(default_factory=list)
    moving_s: float = 0.0
    elapsed_s: float = 0.0
    distance_m: float = 0.0
    elev_gain_m: float = 0.0
    elev_loss_m: float = 0.0
    calories: float = 0.0
    avg_speed_mps: float = 0.0
    max_speed_mps: float = 0.0
    hr: HR = field(default_factory=HR)
    gps: GPS = field(default_factory=GPS)
    track: List[List[float]] = field(default_factory=list)  # [lat,lon]
    country: Optional[str] = None
    country_code: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict)

    @property
    def date(self) -> str:
        return self.start[:10]

    @property
    def year(self) -> Optional[int]:
        try:
            return int(self.start[:4])
        except Exception:
            return None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        return d
