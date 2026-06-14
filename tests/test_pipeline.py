from pontocerto.providers.mock import MockProvider
from pontocerto.pipeline import analyze

def test_analyze_ranks_and_explains(dataset, two_candidates):
    model, ranked, verdict = analyze("cafeteria para trabalhar", two_candidates, dataset,
                                     provider=MockProvider())
    assert len(ranked) == 2
    assert ranked[0].composite >= ranked[1].composite
    assert ranked[0].candidate.name in verdict
    assert model.business_type == "cafeteria"

def test_radius_override_changes_model(dataset, two_candidates):
    model, _, _ = analyze("cafe", two_candidates, dataset, provider=MockProvider(),
                          radius_override=900)
    assert model.catchment_radius_m == 900

def test_verdict_failure_falls_back_to_template(dataset, two_candidates):
    class _BadVerdict(MockProvider):
        def verdict(self, ranked, model): raise RuntimeError("down")
    _, ranked, verdict = analyze("cafe", two_candidates, dataset, provider=_BadVerdict())
    assert isinstance(verdict, str) and ranked[0].candidate.name in verdict

def test_analyze_uses_default_provider_when_none(dataset, two_candidates):
    # provider=None should use get_provider() which defaults to MockProvider
    model, ranked, verdict = analyze("cafeteria", two_candidates, dataset)
    assert len(ranked) == 2
    assert isinstance(verdict, str)


def test_analyze_empty_candidates_returns_empty(dataset):
    model, ranked, verdict = analyze("cafeteria", [], dataset, provider=MockProvider())
    assert ranked == []


def test_template_verdict_empty_ranked():
    from pontocerto.pipeline import _template_verdict
    from pontocerto.providers.mock import MockProvider
    m = MockProvider().build_model("cafe")
    assert _template_verdict([], m) == "Sem candidatos para avaliar."


def test_radius_override_clamped(dataset, two_candidates):
    # 9999 > 1500 max, should be clamped
    model, _, _ = analyze("cafe", two_candidates, dataset, provider=MockProvider(),
                          radius_override=9999)
    assert model.catchment_radius_m == 1500


def test_analyze_attaches_zoning_when_dataset_has_zoning(dataset, two_candidates):
    import geopandas as gpd
    from shapely.geometry import box
    from pontocerto.geo import METRIC_CRS, make_point_metric
    from pontocerto.providers.mock import MockProvider
    from pontocerto.data_loader import Dataset

    # Synthetic zoning GDF that covers candidate A
    a = make_point_metric(two_candidates[0].lat, two_candidates[0].lon)
    zoning_gdf = gpd.GeoDataFrame(
        {"zone_code": ["ZC"], "zone_name": ["Zona Centralidade"]},
        geometry=[box(a.x - 1000, a.y - 1000, a.x + 1000, a.y + 1000)],
        crs=METRIC_CRS)
    ds_with_zoning = Dataset(
        pois=dataset.pois, sectors=dataset.sectors,
        transit=dataset.transit, intersections=dataset.intersections,
        zoning=zoning_gdf)

    _, ranked, verdict = analyze("cafeteria", two_candidates, ds_with_zoning, provider=MockProvider())
    zoned = [s for s in ranked if s.zoning is not None]
    assert len(zoned) >= 1
    assert zoned[0].zoning.zone_code == "ZC"
    assert zoned[0].zoning.feasibility == "permitido"
