import geopandas as gpd
from shapely.geometry import Point, box
from pontocerto.geo import METRIC_CRS, make_point_metric, count_points_within, sector_weighted_attrs

def _pts(coords):
    return gpd.GeoDataFrame({"category": ["cafe"] * len(coords)},
                            geometry=[Point(x, y) for x, y in coords], crs=METRIC_CRS)

def test_count_points_within_radius():
    center = Point(0, 0)
    pts = _pts([(0, 0), (100, 0), (1000, 0)])  # 2 within 400m
    assert count_points_within(pts, center, 400) == 2

def test_count_points_empty():
    empty = _pts([])
    assert count_points_within(empty, Point(0, 0), 400) == 0

def test_make_point_metric_is_projected():
    p = make_point_metric(-23.561, -46.656)  # Av. Paulista-ish
    assert 300000 < p.x < 360000 and 7380000 < p.y < 7410000

def test_sector_weighted_attrs():
    sectors = gpd.GeoDataFrame(
        {"median_income": [1000.0, 5000.0]},
        geometry=[box(-500, -500, 0, 500), box(0, -500, 500, 500)], crs=METRIC_CRS)
    attrs = sector_weighted_attrs(sectors, Point(0, 0), 400, ["median_income"])
    assert 2500 < attrs["median_income"] < 3500  # buffer split ~evenly
