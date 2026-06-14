from __future__ import annotations

from typing import TYPE_CHECKING

from pyproj import Transformer
from shapely.geometry import Point

if TYPE_CHECKING:
    import geopandas as gpd

METRIC_CRS = "EPSG:31983"  # SIRGAS 2000 / UTM zone 23S (São Paulo), units = metres
_TO_METRIC = Transformer.from_crs("EPSG:4326", METRIC_CRS, always_xy=True)


def make_point_metric(lat: float, lon: float) -> Point:
    x, y = _TO_METRIC.transform(lon, lat)
    return Point(x, y)


def count_points_within(points_gdf: gpd.GeoDataFrame | None, center: Point, radius_m: float) -> int:
    if points_gdf is None or len(points_gdf) == 0:
        return 0
    return int((points_gdf.geometry.distance(center) <= radius_m).sum())


def sector_weighted_attrs(sectors_gdf: gpd.GeoDataFrame | None, center: Point, radius_m: float, cols: list[str]) -> dict | None:
    """Area-weighted average of `cols` over sectors intersecting the buffer, or None."""
    if sectors_gdf is None or len(sectors_gdf) == 0:
        return None
    buf = center.buffer(radius_m)
    inter = sectors_gdf[sectors_gdf.intersects(buf)].copy()
    if inter.empty:
        return None
    inter["_w"] = inter.geometry.intersection(buf).area
    total = float(inter["_w"].sum())
    if total <= 0:
        return None
    return {c: float((inter[c] * inter["_w"]).sum() / total) for c in cols}
