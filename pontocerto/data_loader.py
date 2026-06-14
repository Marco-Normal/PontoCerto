import json
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd

from .geo import METRIC_CRS
from .models import Candidate


@dataclass
class Dataset:
    pois: gpd.GeoDataFrame          # columns: category, geometry (Point), metric CRS
    sectors: gpd.GeoDataFrame       # columns: pop_density, median_income, median_age, geometry (Polygon)
    transit: gpd.GeoDataFrame       # geometry (Point)
    intersections: gpd.GeoDataFrame # geometry (Point)
    zoning: gpd.GeoDataFrame | None = None  # zone polygons: zone_code, zone_name, geometry
    properties: gpd.GeoDataFrame | None = None  # synthetic/real property listings per area


def load_candidates(path: str | Path) -> list[Candidate]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [Candidate(**c) for c in data]


def _read(path: Path) -> gpd.GeoDataFrame:
    gdf = gpd.read_parquet(path)
    from pyproj import CRS as _CRS
    return gdf.to_crs(METRIC_CRS) if gdf.crs and not gdf.crs.equals(_CRS(METRIC_CRS)) else gdf


def load_dataset(cache_dir: str | Path) -> Dataset:
    d = Path(cache_dir)
    zoning_path = d / "zoning.parquet"
    properties_path = d / "properties.parquet"
    return Dataset(
        pois=_read(d / "pois.parquet"),
        sectors=_read(d / "sectors.parquet"),
        transit=_read(d / "transit.parquet"),
        intersections=_read(d / "intersections.parquet"),
        zoning=_read(zoning_path) if zoning_path.exists() else None,
        properties=_read(properties_path) if properties_path.exists() else None,
    )
