# tests/test_properties.py
import math
import geopandas as gpd
import pytest
from shapely.geometry import Point, box

from pontocerto.geo import METRIC_CRS, make_point_metric
from pontocerto.models import Candidate, TargetPersona, ScoringModel, WEIGHT_KEYS
from pontocerto.data_loader import Dataset
from pontocerto.properties import (
    Property, ScoredProperty, PropertyType,
    SyntheticPropertyProvider, rank_properties,
)


# ── fixtures ──────────────────────────────────────────────────────────────────

def _model():
    return ScoringModel(
        business_type="cafeteria",
        target_persona=TargetPersona(
            summary="x", age_range=(25, 40),
            income_bracket="media_alta", density_preference="alta"),
        catchment_radius_m=500,
        weights={k: 1 for k in WEIGHT_KEYS},
        competition_stance="demand",
        category_keywords=["cafe"],
        context_categories=["office"])


def _area():
    return Candidate(name="Faria Lima", lat=-23.5672, lon=-46.6936,
                     address="Av. Brigadeiro Faria Lima, Itaim Bibi")


def _two_props():
    return [
        Property(id="fl-01", area="Faria Lima", type="loja",
                 address="Av. Brigadeiro Faria Lima, 100",
                 lat=-23.5672, lon=-46.6936,
                 size_m2=80.0, rent_brl=10000.0, rent_per_m2=125),
        Property(id="fl-02", area="Faria Lima", type="sala_comercial",
                 address="Av. Brigadeiro Faria Lima, 200",
                 lat=-23.5700, lon=-46.6950,
                 size_m2=50.0, rent_brl=6000.0, rent_per_m2=120),
    ]


@pytest.fixture
def dataset_with_props(dataset):
    """Extend the conftest.py 'dataset' fixture with a synthetic properties GDF."""
    import pandas as pd
    props = _two_props()
    rows = []
    for p in props:
        pt = make_point_metric(p.lat, p.lon)
        rows.append({
            "id": p.id, "area": p.area, "type": p.type,
            "address": p.address, "lat": p.lat, "lon": p.lon,
            "size_m2": p.size_m2, "rent_brl": p.rent_brl,
            "rent_per_m2": p.rent_per_m2, "is_synthetic": True,
            "geometry": pt,
        })
    gdf = gpd.GeoDataFrame(rows, crs=METRIC_CRS)
    return Dataset(
        pois=dataset.pois, sectors=dataset.sectors,
        transit=dataset.transit, intersections=dataset.intersections,
        zoning=None, properties=gdf)


# ── model tests ───────────────────────────────────────────────────────────────

def test_property_rent_per_m2_is_consistent():
    p = _two_props()[0]
    assert p.rent_per_m2 == round(p.rent_brl / p.size_m2)


def test_scored_property_defaults_zoning_none():
    from pontocerto.models import SignalScores
    sp = ScoredProperty(
        property=_two_props()[0],
        signals=SignalScores(footfall=80, demographics=70, competition=60, context_fit=50),
        composite=65.0)
    assert sp.zoning is None


# ── provider tests ────────────────────────────────────────────────────────────

def test_synthetic_provider_filters_by_area(dataset_with_props):
    provider = SyntheticPropertyProvider(dataset_with_props.properties)
    props = provider.list_properties(_area())
    assert all(p.area == "Faria Lima" for p in props)
    assert len(props) == 2


def test_synthetic_provider_returns_empty_for_unknown_area(dataset_with_props):
    provider = SyntheticPropertyProvider(dataset_with_props.properties)
    other = Candidate(name="Nonexistent", lat=0, lon=0)
    assert provider.list_properties(other) == []


def test_synthetic_provider_no_gdf_returns_empty():
    from pontocerto.properties import SyntheticPropertyProvider
    provider = SyntheticPropertyProvider(None)
    assert provider.list_properties(_area()) == []


# ── ranking tests ─────────────────────────────────────────────────────────────

def test_rank_properties_sorted_descending(dataset_with_props):
    ranked = rank_properties(_area(), _model(), dataset_with_props)
    assert len(ranked) == 2
    composites = [s.composite for s in ranked]
    assert composites == sorted(composites, reverse=True)


def test_rank_properties_returns_scored_property_objects(dataset_with_props):
    ranked = rank_properties(_area(), _model(), dataset_with_props)
    assert all(isinstance(s, ScoredProperty) for s in ranked)


def test_rank_properties_no_properties_gdf_returns_empty(dataset):
    """dataset fixture has no properties layer — should return empty gracefully."""
    assert rank_properties(_area(), _model(), dataset) == []


def test_property_is_synthetic_default():
    p = _two_props()[0]
    assert p.is_synthetic is True


def test_property_galpao_type_is_valid():
    import pytest
    p = Property(id="x", area="A", type="galpao", address="Rua X, 1",
                 lat=-23.5, lon=-46.6, size_m2=500.0, rent_brl=50000.0, rent_per_m2=100)
    assert p.type == "galpao"


def test_property_invalid_type_raises():
    import pytest
    with pytest.raises(Exception):
        Property(id="x", area="A", type="warehouse", address="Rua X, 1",
                 lat=-23.5, lon=-46.6, size_m2=100.0, rent_brl=5000.0, rent_per_m2=50)


def test_get_property_provider_returns_synthetic(dataset_with_props):
    from pontocerto.properties import get_property_provider, SyntheticPropertyProvider
    prov = get_property_provider(dataset_with_props)
    assert isinstance(prov, SyntheticPropertyProvider)


def test_rank_properties_provider_returns_empty_gives_empty(dataset_with_props):
    class _EmptyProvider:
        def list_properties(self, area): return []
    result = rank_properties(_area(), _model(), dataset_with_props, provider=_EmptyProvider())
    assert result == []


def test_rank_properties_custom_provider_used(dataset_with_props):
    from pontocerto.properties import SyntheticPropertyProvider
    custom = SyntheticPropertyProvider(dataset_with_props.properties)
    ranked = rank_properties(_area(), _model(), dataset_with_props, provider=custom)
    assert len(ranked) > 0


def test_rank_properties_attaches_zoning_when_available(dataset_with_props):
    """Add a zoning GDF that covers the area, verify zoning is attached."""
    a = make_point_metric(_area().lat, _area().lon)
    zoning_gdf = gpd.GeoDataFrame(
        {"zone_code": ["ZC"], "zone_name": ["Zona Centralidade"]},
        geometry=[box(a.x - 2000, a.y - 2000, a.x + 2000, a.y + 2000)],
        crs=METRIC_CRS)
    ds = Dataset(
        pois=dataset_with_props.pois, sectors=dataset_with_props.sectors,
        transit=dataset_with_props.transit, intersections=dataset_with_props.intersections,
        zoning=zoning_gdf, properties=dataset_with_props.properties)
    ranked = rank_properties(_area(), _model(), ds)
    assert any(s.zoning is not None for s in ranked)
