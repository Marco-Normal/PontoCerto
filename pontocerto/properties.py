"""Property listings: models, provider protocol, synthetic provider, ranking.

The PropertyProvider protocol follows the same pattern as LLMProvider —
SyntheticPropertyProvider is the default, real sources swap in via
get_property_provider(ds). Ranking reuses engine.score_candidates so
micro-location signals are normalized within each area's property set.
"""
from __future__ import annotations

from typing import Literal, Protocol, TYPE_CHECKING
from pydantic import BaseModel

if TYPE_CHECKING:
    import geopandas as gpd

from .models import Candidate, ScoringModel, SignalScores
from .data_loader import Dataset
from .engine import score_candidates
from .geo import make_point_metric
from .zoning import ZoningAssessment

# ── types ─────────────────────────────────────────────────────────────────────

PropertyType = Literal["loja", "sala_comercial", "galpao"]


class Property(BaseModel):
    id: str
    area: str
    type: PropertyType
    address: str
    lat: float
    lon: float
    size_m2: float
    rent_brl: float
    rent_per_m2: int       # round(rent_brl / size_m2)
    is_synthetic: bool = True


class ScoredProperty(BaseModel):
    property: Property
    signals: SignalScores
    composite: float
    zoning: "ZoningAssessment | None" = None


# ── provider protocol ─────────────────────────────────────────────────────────

class PropertyProvider(Protocol):
    def list_properties(self, area: Candidate) -> list[Property]: ...


class SyntheticPropertyProvider:
    """Filters the pre-baked properties GeoDataFrame by area name."""

    def __init__(self, properties_gdf: "gpd.GeoDataFrame | None") -> None:
        self._gdf = properties_gdf

    def list_properties(self, area: Candidate) -> list[Property]:
        if self._gdf is None or len(self._gdf) == 0:
            return []
        rows = self._gdf[self._gdf["area"] == area.name]
        result = []
        for _, row in rows.iterrows():
            result.append(Property(
                id=str(row["id"]),
                area=str(row["area"]),
                type=row["type"],
                address=str(row["address"]),
                lat=float(row["lat"]),
                lon=float(row["lon"]),
                size_m2=float(row["size_m2"]),
                rent_brl=float(row["rent_brl"]),
                rent_per_m2=int(row["rent_per_m2"]),
                is_synthetic=bool(row.get("is_synthetic", True)),
            ))
        return result


def get_property_provider(ds: Dataset) -> PropertyProvider:
    """Return the default provider (synthetic). Swap for real source here."""
    return SyntheticPropertyProvider(ds.properties)


# ── ranking ───────────────────────────────────────────────────────────────────

def rank_properties(
    area: Candidate,
    model: ScoringModel,
    ds: Dataset,
    provider: PropertyProvider | None = None,
) -> list[ScoredProperty]:
    """Score each property's micro-location through the existing 4-signal engine,
    attach zoning, return sorted by composite descending."""
    if ds.properties is None:
        return []
    prov = provider or get_property_provider(ds)
    props = prov.list_properties(area)
    if not props:
        return []

    # Reuse score_candidates — properties are just point Candidates
    pts = [Candidate(name=p.id, lat=p.lat, lon=p.lon) for p in props]
    scored = score_candidates(pts, model, ds)
    by_id = {sc.candidate.name: sc for sc in scored}

    out: list[ScoredProperty] = []
    for p in props:
        sc = by_id[p.id]
        az: ZoningAssessment | None = None
        if ds.zoning is not None:
            from .zoning import assess_zoning
            az = assess_zoning(
                make_point_metric(p.lat, p.lon),
                ds.zoning,
                model.zoning_intensity)
        out.append(ScoredProperty(
            property=p,
            signals=sc.signals,
            composite=sc.composite,
            zoning=az))
    return sorted(out, key=lambda s: s.composite, reverse=True)
