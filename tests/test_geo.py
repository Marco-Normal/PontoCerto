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


def test_count_points_within_none_gdf():
    assert count_points_within(None, Point(0, 0), 400) == 0


def test_count_points_within_boundary_inclusive():
    # point exactly at radius_m should be counted (uses <=)
    pts = _pts([(400, 0)])
    assert count_points_within(pts, Point(0, 0), 400) == 1


def test_sector_weighted_attrs_none_gdf():
    assert sector_weighted_attrs(None, Point(0, 0), 400, ["median_income"]) is None


def test_sector_weighted_attrs_no_intersection_returns_none():
    # sector far away — buffer does not intersect it
    sectors = gpd.GeoDataFrame(
        {"median_income": [5000.0]},
        geometry=[box(5000, 5000, 6000, 6000)], crs=METRIC_CRS)
    result = sector_weighted_attrs(sectors, Point(0, 0), 400, ["median_income"])
    assert result is None


def test_sector_weighted_attrs_multiple_columns():
    sectors = gpd.GeoDataFrame(
        {"pop_density": [1000.0, 3000.0], "median_income": [2000.0, 6000.0]},
        geometry=[box(-500, -500, 0, 500), box(0, -500, 500, 500)], crs=METRIC_CRS)
    attrs = sector_weighted_attrs(sectors, Point(0, 0), 400, ["pop_density", "median_income"])
    assert "pop_density" in attrs and "median_income" in attrs
    assert 1000 < attrs["pop_density"] < 3000
    assert 2000 < attrs["median_income"] < 6000
