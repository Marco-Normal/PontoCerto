import pandas as pd
import geopandas as gpd
import pytest
from shapely.geometry import Point, box

from pontocerto.geo import METRIC_CRS, make_point_metric
from pontocerto.models import Candidate
from pontocerto.data_loader import Dataset


def _grid_points(center, n, step, category):
    cx, cy = center
    geoms = [Point(cx + i * step, cy) for i in range(n)]
    return gpd.GeoDataFrame({"category": [category] * n}, geometry=geoms, crs=METRIC_CRS)


@pytest.fixture
def two_candidates():
    # A = busy (many POIs nearby), B = quiet
    return [Candidate(name="A", lat=-23.561, lon=-46.656),
            Candidate(name="B", lat=-23.640, lon=-46.720)]


@pytest.fixture
def dataset(two_candidates):
    a = make_point_metric(two_candidates[0].lat, two_candidates[0].lon)
    b = make_point_metric(two_candidates[1].lat, two_candidates[1].lon)
    # A: 10 cafes + 10 offices within 200m ; B: 1 cafe + 1 office
    pois_a = _grid_points((a.x, a.y), 10, 20, "cafe")
    off_a = _grid_points((a.x, a.y + 5), 10, 20, "office")
    pois_b = _grid_points((b.x, b.y), 1, 20, "cafe")
    off_b = _grid_points((b.x, b.y + 5), 1, 20, "office")
    pois = gpd.GeoDataFrame(
        pd.concat([pois_a, off_a, pois_b, off_b], ignore_index=True),
        crs=METRIC_CRS)
    transit = _grid_points((a.x, a.y), 5, 30, "stop")
    inter = _grid_points((a.x, a.y), 8, 25, "x")
    sectors = gpd.GeoDataFrame(
        {"pop_density": [16000.0, 4000.0],
         "median_income": [7000.0, 2000.0],
         "median_age": [33.0, 40.0]},
        geometry=[box(a.x - 600, a.y - 600, a.x + 600, a.y + 600),
                  box(b.x - 600, b.y - 600, b.x + 600, b.y + 600)],
        crs=METRIC_CRS)
    return Dataset(pois=pois, sectors=sectors, transit=transit, intersections=inter)
