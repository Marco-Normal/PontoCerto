import pytest
from pontocerto.zoning import (
    ZONE_TIER, FEASIBILITY_MATRIX, zone_tier,
    feasibility, ZoningAssessment, assess_zoning,
)

def test_zone_tier_all_known_codes_present():
    known = {"ZM","ZC","ZEU","ZMa","ZER-1","ZEIS-1","ZEUP","ZEPAM","ZEIS-3",
             "ZC-ZEIS","ZCOR-2","ZCa","ZCOR-1","ZEM","ZEUa","ZMIS","ZEIS-2",
             "ZPI-1","ZPR","ZEIS-5","ZERa","ZEMP","ZPDS","ZEP","ZMISa","ZDE-2",
             "ZDE-1","ZCOR-3","ZOE","ZEUPa","ZEIS-4","ZPI-2","ZER-2","ZPDSr",
             "ZCORa","AC-1","AC-2"}
    assert known <= set(ZONE_TIER)

def test_alta_zone_alta_intensity_is_permitido():
    assert feasibility("alta", "alta") == "permitido"

def test_media_zone_alta_intensity_is_restrito():
    assert feasibility("media", "alta") == "restrito"

def test_baixa_zone_media_intensity_is_nao_permitido():
    assert feasibility("baixa", "media") == "não permitido"

def test_baixa_zone_baixa_intensity_is_restrito():
    assert feasibility("baixa", "baixa") == "restrito"

def test_unknown_zone_defaults_to_media_tier():
    assert zone_tier("NONEXISTENT") == "media"

def test_assess_zoning_returns_assessment_object():
    import geopandas as gpd
    from shapely.geometry import Point, box
    from pontocerto.geo import METRIC_CRS
    gdf = gpd.GeoDataFrame(
        {"zone_code": ["ZM"], "zone_name": ["Zona Mista"]},
        geometry=[box(0, 0, 1000, 1000)], crs=METRIC_CRS)
    result = assess_zoning(Point(500, 500), gdf, "media")
    assert isinstance(result, ZoningAssessment)
    assert result.zone_code == "ZM"
    assert result.tier == "media"
    assert result.feasibility == "permitido"

def test_assess_zoning_returns_none_when_no_zone_found():
    import geopandas as gpd
    from shapely.geometry import Point
    from pontocerto.geo import METRIC_CRS
    empty = gpd.GeoDataFrame(
        {"zone_code": [], "zone_name": []},
        geometry=[], crs=METRIC_CRS)
    assert assess_zoning(Point(99999, 99999), empty, "media") is None
