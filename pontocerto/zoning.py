"""Zoning feasibility assessment using São Paulo LPUOS (Lei 18.177/2024).

Tier mapping based on allowed commercial intensity per zone class.
DISCLAIMER: this is an estimate — consult the official SMUL/Geoinfo
portal for legally binding use-of-land verification.
"""
from __future__ import annotations
from typing import Literal, TYPE_CHECKING
from pydantic import BaseModel
from shapely.geometry import Point

if TYPE_CHECKING:
    import geopandas as gpd

# ------------------------------------------------------------------
# Zone → commercial-permissiveness tier
# ------------------------------------------------------------------
ZONE_TIER: dict[str, str] = {
    # Alta — commerce strongly permitted
    "ZC":     "alta",
    "ZCa":    "alta",
    "ZC-ZEIS":"alta",
    "ZEU":    "alta",
    "ZEUP":   "alta",
    "ZEUa":   "alta",
    "ZEUPa":  "alta",
    "ZEM":    "alta",
    "ZEMP":   "alta",
    "ZCOR-2": "alta",
    "ZCOR-3": "alta",
    "ZDE-1":  "alta",
    "ZDE-2":  "alta",
    "ZPI-1":  "alta",
    "ZPI-2":  "alta",
    # Média — mixed / moderate-intensity commerce
    "ZM":     "media",
    "ZMa":    "media",
    "ZMIS":   "media",
    "ZMISa":  "media",
    "ZPR":    "media",
    "ZCOR-1": "media",
    "ZCORa":  "media",
    "ZOE":    "media",
    # Baixa — residential-exclusive, preservation, housing-priority, clubs
    "ZER-1":  "baixa",
    "ZER-2":  "baixa",
    "ZERa":   "baixa",
    "ZEPAM":  "baixa",
    "ZEP":    "baixa",
    "ZPDS":   "baixa",
    "ZPDSr":  "baixa",
    "ZEIS-1": "baixa",
    "ZEIS-2": "baixa",
    "ZEIS-3": "baixa",
    "ZEIS-4": "baixa",
    "ZEIS-5": "baixa",
    "AC-1":   "baixa",
    "AC-2":   "baixa",
}

# ------------------------------------------------------------------
# Feasibility matrix: zone tier × business intensity
# ------------------------------------------------------------------
FEASIBILITY_MATRIX: dict[tuple[str, str], str] = {
    ("alta",  "baixa"):  "permitido",
    ("alta",  "media"):  "permitido",
    ("alta",  "alta"):   "permitido",
    ("media", "baixa"):  "permitido",
    ("media", "media"):  "permitido",
    ("media", "alta"):   "restrito",
    ("baixa", "baixa"):  "restrito",
    ("baixa", "media"):  "não permitido",
    ("baixa", "alta"):   "não permitido",
}

DISCLAIMER = (
    "Estimativa baseada no zoneamento oficial da Prefeitura de SP (Lei 18.177/2024). "
    "Não substitui a consulta de uso do solo na SMUL."
)


def zone_tier(code: str) -> str:
    """Return commercial-permissiveness tier for a zone code; default 'media'."""
    return ZONE_TIER.get(code, "media")


def feasibility(tier: str, intensity: str) -> str:
    """Return feasibility verdict for a zone tier + business intensity."""
    return FEASIBILITY_MATRIX.get((tier, intensity), "restrito")


class ZoningAssessment(BaseModel):
    zone_code: str
    zone_name: str
    tier: Literal["alta", "media", "baixa"]
    feasibility: Literal["permitido", "restrito", "não permitido"]
    note: str = DISCLAIMER


def assess_zoning(
    point_metric: Point,
    zoning_gdf: "gpd.GeoDataFrame",
    intensity: str,
) -> ZoningAssessment | None:
    """Point-in-polygon lookup; returns None if no zone found.

    Fallback strategy: when the point lies in a gap (road/median/plaza),
    search the 10 nearest polygons and prefer the nearest one whose zone_code
    is in ZONE_TIER (i.e. a real land-use zone rather than Praça/Canteiro/
    Sistema Viário). Falls back to the absolute nearest if none qualify.
    """
    if zoning_gdf is None or len(zoning_gdf) == 0:
        return None
    hits = zoning_gdf[zoning_gdf.geometry.contains(point_metric)]
    if hits.empty:
        by_dist = zoning_gdf.copy()
        by_dist["_dist"] = zoning_gdf.geometry.distance(point_metric)
        by_dist = by_dist.sort_values("_dist")
        # Prefer the nearest polygon whose code is a known LPUOS zone
        known = by_dist.head(10)[by_dist.head(10)["zone_code"].isin(ZONE_TIER)]
        hits = known.head(1) if not known.empty else by_dist.head(1)
    row = hits.iloc[0]
    code = str(row["zone_code"])
    name = str(row["zone_name"])
    if name in ("nan", "None", ""):
        name = code  # use code as display name when name is absent
    t = zone_tier(code)
    return ZoningAssessment(
        zone_code=code,
        zone_name=name,
        tier=t,
        feasibility=feasibility(t, intensity),
    )
