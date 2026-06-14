import pytest
import geopandas as gpd
from shapely.geometry import Point, box
from pontocerto.geo import METRIC_CRS
from pontocerto.zoning import (
    ZONE_TIER, FEASIBILITY_MATRIX, zone_tier,
    feasibility, ZoningAssessment, assess_zoning, DISCLAIMER,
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
    empty = gpd.GeoDataFrame(
        {"zone_code": [], "zone_name": []},
        geometry=[], crs=METRIC_CRS)
    assert assess_zoning(Point(99999, 99999), empty, "media") is None


def test_assess_zoning_none_gdf_returns_none():
    assert assess_zoning(Point(500, 500), None, "media") is None


def test_assess_zoning_gap_falls_back_to_nearest():
    # Point at (0,0) is NOT inside the polygon but nearby — fallback should find it
    gdf = gpd.GeoDataFrame(
        {"zone_code": ["ZC"], "zone_name": ["Zona Centralidade"]},
        geometry=[box(200, 200, 1000, 1000)], crs=METRIC_CRS)
    result = assess_zoning(Point(0, 0), gdf, "media")
    assert result is not None
    assert result.zone_code == "ZC"


def test_assess_zoning_gap_prefers_known_zone_over_unknown():
    # Two polygons: one with known ZONE_TIER code (ZM), one unknown (Praça), unknown is closer
    gdf = gpd.GeoDataFrame(
        {"zone_code": ["Praça/Canteiro", "ZM"],
         "zone_name": ["Praça Central", "Zona Mista"]},
        geometry=[box(100, 100, 300, 300), box(400, 400, 1000, 1000)],
        crs=METRIC_CRS)
    result = assess_zoning(Point(0, 0), gdf, "media")
    # Should prefer ZM (known zone) even though Praça is closer
    assert result is not None
    assert result.zone_code == "ZM"


def test_assess_zoning_nan_zone_name_replaced_by_code():
    gdf = gpd.GeoDataFrame(
        {"zone_code": ["ZER-1"], "zone_name": ["nan"]},
        geometry=[box(-500, -500, 500, 500)], crs=METRIC_CRS)
    result = assess_zoning(Point(0, 0), gdf, "baixa")
    assert result.zone_name == "ZER-1"  # fallback to code when name is "nan"


# Remaining feasibility matrix cells
def test_feasibility_alta_baixa_is_permitido():
    assert feasibility("alta", "baixa") == "permitido"

def test_feasibility_alta_media_is_permitido():
    assert feasibility("alta", "media") == "permitido"

def test_feasibility_media_baixa_is_permitido():
    assert feasibility("media", "baixa") == "permitido"

def test_feasibility_media_media_is_permitido():
    assert feasibility("media", "media") == "permitido"

def test_feasibility_baixa_alta_is_nao_permitido():
    assert feasibility("baixa", "alta") == "não permitido"

def test_feasibility_unknown_pair_defaults_to_restrito():
    assert feasibility("desconhecido", "desconhecido") == "restrito"

def test_zoning_assessment_note_is_disclaimer():
    a = ZoningAssessment(zone_code="ZM", zone_name="Zona Mista",
                         tier="media", feasibility="permitido")
    assert DISCLAIMER in a.note
