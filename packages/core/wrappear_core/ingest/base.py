from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Dict, List, Protocol, TYPE_CHECKING
from ..normalize.model import Activity

if TYPE_CHECKING:  # pragma: no cover
    from .fs import SourceTree


@dataclass
class LoadResult:
    """Salida común de cualquier adaptador de ingesta."""

    activities: List[Activity] = field(default_factory=list)
    source: str = 'unknown'
    meta: Dict[str, Any] = field(default_factory=dict)
    warnings: List[Dict[str, Any]] = field(default_factory=list)
    stats: Dict[str, Any] = field(default_factory=dict)


class Adapter(Protocol):
    source: str

    def load(self, tree: 'SourceTree') -> LoadResult:  # pragma: no cover
        ...
