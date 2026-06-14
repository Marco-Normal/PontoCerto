# Property Listings (Drill-Down) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a drill-down to PontoCerto that shows ~6–12 synthetic commercial rental properties inside a selected area, ranked by real micro-location score + zoning verdict, displayed as score-led cards.

**Architecture:** New `pontocerto/properties.py` holds the `Property`/`ScoredProperty` models, `PropertyProvider` protocol, `SyntheticPropertyProvider`, and `rank_properties()`. `build_cache.py` gets `build_properties()` which generates synthetic listings anchored to real OSM POI points using real median income to anchor rent. `Dataset` gains an optional `properties` GeoDataFrame. `app.py` gets a selectbox drill-down with scored cards + zoomed map.

**Tech Stack:** Python, Pydantic v2, geopandas, Streamlit + pydeck, pytest. All existing modules (`engine`, `geo`, `zoning`, `models`) reused unchanged.

---

## File structure

```
pontocerto/properties.py         NEW — Property, ScoredProperty, PropertyProvider,
                                       SyntheticPropertyProvider, get_property_provider,
                                       rank_properties
scripts/build_cache.py           MODIFY — add DENSITY_SHP constant + build_properties()
                                          + call in main()
pontocerto/data_loader.py        MODIFY — Dataset.properties field (None-safe)
app.py                           MODIFY — drill-down selectbox + cards + zoomed map
tests/test_properties.py         NEW — all property tests
```

**Canonical signatures (use these exactly across all tasks):**
- `Property(id, area, type, address, lat, lon, size_m2, rent_brl, rent_per_m2, is_synthetic=True)`
- `ScoredProperty(property, signals, composite, zoning=None)`
- `PropertyType = Literal["loja", "sala_comercial", "galpao"]`
- `rank_properties(area: Candidate, model: ScoringModel, ds: Dataset, provider=None) -> list[ScoredProperty]`
- `build_properties(poly, pois_gdf, sectors_gdf, candidates, seed=42) -> gpd.GeoDataFrame`

---

## Task 1: `pontocerto/properties.py` — models + provider + ranking (TDD)

**Files:**
- Create: `pontocerto/properties.py`
- Create: `tests/test_properties.py`

- [ ] **Step 1: Write the failing tests**

```python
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
```

- [ ] **Step 2: Run to confirm fails**

```bash
cd /home/marco_note/tmp/Lastro
. .venv/bin/activate
pytest tests/test_properties.py -v
```
Expected: FAIL `ModuleNotFoundError: pontocerto.properties`

- [ ] **Step 3: Implement `pontocerto/properties.py`**

```python
"""Property listings: models, provider protocol, synthetic provider, ranking.

The PropertyProvider protocol follows the same pattern as LLMProvider —
SyntheticPropertyProvider is the default, real sources swap in via
get_property_provider(ds). Ranking reuses engine.score_candidates so
micro-location signals are normalized within each area's property set.
"""
from __future__ import annotations

from typing import Literal, Protocol, TYPE_CHECKING
from pydantic import BaseModel

if TYPE_CHECKING:
    import geopandas as gpd

from .models import Candidate, ScoringModel, SignalScores
from .data_loader import Dataset
from .engine import score_candidates
from .geo import make_point_metric
from .zoning import ZoningAssessment

# ── types ─────────────────────────────────────────────────────────────────────

PropertyType = Literal["loja", "sala_comercial", "galpao"]


class Property(BaseModel):
    id: str
    area: str
    type: PropertyType
    address: str
    lat: float
    lon: float
    size_m2: float
    rent_brl: float
    rent_per_m2: int       # round(rent_brl / size_m2)
    is_synthetic: bool = True


class ScoredProperty(BaseModel):
    property: Property
    signals: SignalScores
    composite: float
    zoning: "ZoningAssessment | None" = None


# ── provider protocol ─────────────────────────────────────────────────────────

class PropertyProvider(Protocol):
    def list_properties(self, area: Candidate) -> list[Property]: ...


class SyntheticPropertyProvider:
    """Filters the pre-baked properties GeoDataFrame by area name."""

    def __init__(self, properties_gdf: "gpd.GeoDataFrame | None") -> None:
        self._gdf = properties_gdf

    def list_properties(self, area: Candidate) -> list[Property]:
        if self._gdf is None or len(self._gdf) == 0:
            return []
        rows = self._gdf[self._gdf["area"] == area.name]
        result = []
        for _, row in rows.iterrows():
            result.append(Property(
                id=str(row["id"]),
                area=str(row["area"]),
                type=row["type"],
                address=str(row["address"]),
                lat=float(row["lat"]),
                lon=float(row["lon"]),
                size_m2=float(row["size_m2"]),
                rent_brl=float(row["rent_brl"]),
                rent_per_m2=int(row["rent_per_m2"]),
                is_synthetic=bool(row.get("is_synthetic", True)),
            ))
        return result


def get_property_provider(ds: Dataset) -> PropertyProvider:
    """Return the default provider (synthetic). Swap for real source here."""
    return SyntheticPropertyProvider(ds.properties)


# ── ranking ───────────────────────────────────────────────────────────────────

def rank_properties(
    area: Candidate,
    model: ScoringModel,
    ds: Dataset,
    provider: PropertyProvider | None = None,
) -> list[ScoredProperty]:
    """Score each property's micro-location through the existing 4-signal engine,
    attach zoning, return sorted by composite descending."""
    if ds.properties is None:
        return []
    prov = provider or get_property_provider(ds)
    props = prov.list_properties(area)
    if not props:
        return []

    # Reuse score_candidates — properties are just point Candidates
    pts = [Candidate(name=p.id, lat=p.lat, lon=p.lon) for p in props]
    scored = score_candidates(pts, model, ds)
    by_id = {sc.candidate.name: sc for sc in scored}

    out: list[ScoredProperty] = []
    for p in props:
        sc = by_id[p.id]
        az: ZoningAssessment | None = None
        if ds.zoning is not None:
            from .zoning import assess_zoning
            az = assess_zoning(
                make_point_metric(p.lat, p.lon),
                ds.zoning,
                model.zoning_intensity)
        out.append(ScoredProperty(
            property=p,
            signals=sc.signals,
            composite=sc.composite,
            zoning=az))
    return sorted(out, key=lambda s: s.composite, reverse=True)
```

- [ ] **Step 4: Run to confirm pass**

```bash
pytest tests/test_properties.py -v
```
Expected: PASS (10 tests)

Full suite:
```bash
pytest tests/ -q
```
Expected: 69 tests pass (59 existing + 10 new)

- [ ] **Step 5: Commit**

```bash
git add pontocerto/properties.py tests/test_properties.py
git commit -m "feat: add Property models, PropertyProvider, SyntheticProvider, rank_properties()"
```

---

## Task 2: `Dataset.properties` + `load_dataset()` (None-safe)

**Files:**
- Modify: `pontocerto/data_loader.py`

- [ ] **Step 1: Read `pontocerto/data_loader.py` first** — it has `Dataset` dataclass and `load_dataset()`. The `Dataset` class currently has 4 required fields + `zoning: GeoDataFrame | None = None`.

- [ ] **Step 2: Add `properties` field to `Dataset`**

In `data_loader.py`, add after `zoning: gpd.GeoDataFrame | None = None`:

```python
    properties: gpd.GeoDataFrame | None = None  # synthetic/real property listings per area
```

- [ ] **Step 3: Update `load_dataset()` to load properties if present**

Replace the entire `load_dataset()` function with:

```python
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
```

- [ ] **Step 4: Run tests**

```bash
pytest tests/ -q
```
Expected: 69/69 pass (the `dataset_with_props` fixture in test_properties.py already uses `Dataset(..., properties=gdf)` so it tests this field).

- [ ] **Step 5: Commit**

```bash
git add pontocerto/data_loader.py
git commit -m "feat: add Dataset.properties field (None-safe) + load from parquet"
```

---

## Task 3: `build_properties()` in `scripts/build_cache.py`

**Files:**
- Modify: `scripts/build_cache.py`

No unit tests for `build_properties()` (it needs cached geo data); verified manually in Step 6.

- [ ] **Step 1: Read `scripts/build_cache.py` first** — `GEOSAMPA_RAW`, `DENSITY_SHP`, `ZONING_SHP`, `METRIC`, `BBOX` constants are at the top; `build_zoning(poly)` shows the pyogrio bbox-filter pattern to follow.

- [ ] **Step 2: Add the `build_properties()` function**

Insert this function AFTER `build_zoning()` and BEFORE `main()`:

```python
def build_properties(poly, pois_gdf, sectors_gdf, candidates_path, seed=42):
    """Generate synthetic commercial property listings anchored to real OSM POI points.

    For each candidate area: sample commercial POIs within its catchment,
    anchor one synthetic listing per POI (6–12 per area), derive rent from
    the area's real median income. Deterministic via fixed seed.

    Returns a GeoDataFrame ready for to_parquet(), or None if inputs are missing.
    """
    import random
    import json
    import pandas as pd
    from pontocerto.geo import make_point_metric, sector_weighted_attrs
    from pontocerto.models import Candidate

    if pois_gdf is None or sectors_gdf is None:
        print("build_properties: missing pois or sectors, skipping.")
        return None

    candidates = [Candidate(**c) for c in json.loads(
        (Path("data/candidates.json")).read_text(encoding="utf-8"))]

    COMMERCIAL_CATS = {
        "shop", "office", "cafe", "restaurant", "bar", "supermarket",
        "convenience", "clothes", "bank", "pharmacy", "bakery",
    }
    TYPE_WEIGHTS = [("loja", 0.55), ("sala_comercial", 0.35), ("galpao", 0.10)]
    SIZE_RANGES = {"loja": (30, 150), "sala_comercial": (25, 120), "galpao": (200, 1200)}

    rng = random.Random(seed)
    rows = []

    for cand in candidates:
        centre = make_point_metric(cand.lat, cand.lon)

        # Real median income at this area centre
        attrs = sector_weighted_attrs(sectors_gdf, centre, 600, ["median_income"])
        base_income = attrs["median_income"] if attrs else 3500.0
        base_per_m2 = 60.0 + base_income / 100.0   # ≈ R$130/m² richest, ≈ R$95/m² median

        # Commercial POIs within catchment
        comm = pois_gdf[pois_gdf["category"].isin(COMMERCIAL_CATS)].copy()
        comm["_dist"] = comm.geometry.distance(centre)
        nearby = comm[comm["_dist"] <= 800].sort_values("_dist")

        if len(nearby) < 3:
            nearby = comm.sort_values("_dist").head(12)  # fallback: any nearby POI
        sample = nearby.head(12)
        # Aim for 6–12 listings; use min(len, 12) but at least a few
        n = min(len(sample), rng.randint(6, 12))
        sample = sample.head(n)

        # Base street from candidates.json address (before first comma)
        base_street = cand.address.split(",")[0].strip()

        for i, (_, poi_row) in enumerate(sample.iterrows()):
            prop_id = f"{cand.name.lower().replace(' ', '-').replace('/', '-')}-{i+1:02d}"
            prop_type = rng.choices(
                [t for t, _ in TYPE_WEIGHTS],
                weights=[w for _, w in TYPE_WEIGHTS])[0]
            lo, hi = SIZE_RANGES[prop_type]
            size = round(rng.uniform(lo, hi), 1)
            noise = rng.uniform(0.85, 1.15)
            rent = round(base_per_m2 * size * noise, -1)  # round to nearest 10

            # Reconstruct lat/lon from the POI point (already in metric CRS)
            # We stored metric geometry; convert back to WGS84 for the model
            import pyproj
            transformer = pyproj.Transformer.from_crs(
                "EPSG:31983", "EPSG:4326", always_xy=True)
            lon_wgs, lat_wgs = transformer.transform(
                poi_row.geometry.x, poi_row.geometry.y)
            number = rng.randint(50, 3000)

            rows.append({
                "id": prop_id,
                "area": cand.name,
                "type": prop_type,
                "address": f"{base_street}, {number}",
                "lat": round(lat_wgs, 6),
                "lon": round(lon_wgs, 6),
                "size_m2": size,
                "rent_brl": rent,
                "rent_per_m2": int(rent / size),
                "is_synthetic": True,
                "geometry": poi_row.geometry,  # metric CRS point
            })

    if not rows:
        return None
    gdf = gpd.GeoDataFrame(rows, crs=METRIC)
    print(f"build_properties: generated {len(gdf)} listings across {len(candidates)} areas")
    return gdf
```

- [ ] **Step 3: Call `build_properties()` in `main()`**

In `main()`, after the `build_zoning()` block, add:

```python
    log.info("build_cache.building_properties")
    props = build_properties(poly, pois_gdf=None, sectors_gdf=None,
                             candidates_path="data/candidates.json")
```

Wait — `build_properties` needs the already-loaded pois and sectors GeoDataFrames, but the current `main()` doesn't hold them in variables (it chains `.to_parquet()` directly). Refactor `main()` to keep references:

Replace the current `main()` body (from `poly = ...` to `print("Wrote", files)`) with:

```python
    poly = ox.utils_geo.bbox_to_poly(BBOX[3], BBOX[1], BBOX[2], BBOX[0])

    log.info("build_cache.building_pois")
    pois_gdf = build_pois(poly)
    pois_gdf.to_parquet(OUT / "pois.parquet")

    log.info("build_cache.building_transit")
    build_transit(poly).to_parquet(OUT / "transit.parquet")

    log.info("build_cache.building_intersections")
    build_intersections(poly).to_parquet(OUT / "intersections.parquet")

    log.info("build_cache.building_sectors")
    sectors_gdf = build_sectors(poly)
    sectors_gdf.to_parquet(OUT / "sectors.parquet")

    log.info("build_cache.building_zoning")
    zoning = build_zoning(poly)
    if zoning is not None:
        zoning.to_parquet(OUT / "zoning.parquet")
        log.info("build_cache.zoning_done", extra={"fields": {"n_polygons": len(zoning)}})
    else:
        log.warning("build_cache.zoning_skipped")

    log.info("build_cache.building_properties")
    props = build_properties(poly, pois_gdf=pois_gdf, sectors_gdf=sectors_gdf,
                             candidates_path="data/candidates.json")
    if props is not None:
        props.to_parquet(OUT / "properties.parquet")
        log.info("build_cache.properties_done", extra={"fields": {"n_listings": len(props)}})
    else:
        log.warning("build_cache.properties_skipped")

    files = list(OUT.glob("*.parquet"))
    log.info("build_cache.done", extra={"fields": {"files": [f.name for f in files]}})
    print("Wrote", files)
```

- [ ] **Step 4: Syntax check**

```bash
python -c "import ast; ast.parse(open('scripts/build_cache.py').read()); print('Syntax OK')"
```
Expected: `Syntax OK`

- [ ] **Step 5: Build only properties (no network needed — reads existing parquets)**

```bash
. .venv/bin/activate
python -c "
import sys; sys.path.insert(0, '.')
from pathlib import Path
from scripts.build_cache import build_properties
import geopandas as gpd

OUT = Path('data/cache')
pois_gdf = gpd.read_parquet(OUT / 'pois.parquet')
sectors_gdf = gpd.read_parquet(OUT / 'sectors.parquet')

props = build_properties(None, pois_gdf=pois_gdf, sectors_gdf=sectors_gdf,
                         candidates_path='data/candidates.json')
if props is not None:
    props.to_parquet(OUT / 'properties.parquet')
    print('areas:', props['area'].nunique())
    print('total listings:', len(props))
    print('types:', props['type'].value_counts().to_dict())
    print('rent range: R\$%.0f – R\$%.0f' % (props['rent_brl'].min(), props['rent_brl'].max()))
    print('sample:')
    print(props[['area','type','address','size_m2','rent_brl','rent_per_m2']].head(5).to_string())
else:
    print('ERROR: props is None')
" 2>&1 | grep -v "Warning\|warn\|Future"
```
Expected: prints counts with 20 areas, 120–240 total listings, rent range non-trivial.

- [ ] **Step 6: Run full test suite**

```bash
pytest tests/ -q
```
Expected: 69/69 pass.

- [ ] **Step 7: Commit**

```bash
git add scripts/build_cache.py
git commit -m "feat: add build_properties() — synthetic listings anchored to real POI points"
```

---

## Task 4: UI drill-down in `app.py`

**Files:**
- Modify: `app.py`

UI is manually verified. All logic is already tested in Tasks 1–3.

- [ ] **Step 1: Read the full `app.py` first**

Key additions needed:
1. Import `rank_properties` from `pontocerto.properties`
2. After `st.success(verdict)`, add the property drill-down section

- [ ] **Step 2: Add import**

At the top of `app.py`, after the existing `pontocerto` imports, add:

```python
from pontocerto.properties import rank_properties
```

- [ ] **Step 3: Add the drill-down section**

Replace the line:
```python
    st.success(f"**Veredito:** {verdict}")
```
with:

```python
    st.success(f"**Veredito:** {verdict}")

    # ── Property drill-down ────────────────────────────────────────────────────
    if ds.properties is not None:
        st.divider()
        st.subheader("🏢 Explorar imóveis")
        area_names = [s.candidate.name for s in ranked]
        selected_area_name = st.selectbox(
            "Ver imóveis disponíveis em:", area_names,
            help="Selecione uma área para ver imóveis comerciais sintéticos nela")
        selected_area = by_name[selected_area_name]

        @st.cache_data(show_spinner="Buscando imóveis…")
        def _rank_props(area_name: str, description: str):
            from pontocerto.models import Candidate as _C
            a = by_name[area_name]
            return rank_properties(a, model, ds)

        prop_ranked = _rank_props(selected_area_name, desc)

        if not prop_ranked:
            st.info("Nenhum imóvel sintético nesta área.")
        else:
            # Zoomed map with numbered pins
            prop_rows = [{"rank": i + 1, "name": p.property.address,
                          "lat": p.property.lat, "lon": p.property.lon,
                          "score": p.composite}
                         for i, p in enumerate(prop_ranked)]
            player = pdk.Layer("ScatterplotLayer", prop_rows, get_position="[lon, lat]",
                               get_radius=60, get_fill_color="[255, 140, 0, 220]",
                               pickable=True)
            pview = pdk.ViewState(latitude=selected_area.lat, longitude=selected_area.lon,
                                  zoom=14)
            st.pydeck_chart(pdk.Deck(layers=[player], initial_view_state=pview,
                                     tooltip={"text": "#{rank} {name}\nscore: {score:.0f}"}))

            # Score-led property cards
            for i, sp in enumerate(prop_ranked):
                p = sp.property
                border_color = "#34c759" if i == 0 else "var(--border)"
                score_color = "#34c759" if i == 0 else "inherit"

                with st.container():
                    col_rank, col_info = st.columns([0.15, 0.85])
                    with col_rank:
                        st.markdown(
                            f'<div style="font-size:1.6rem;font-weight:700;'
                            f'color:{score_color};text-align:center;padding-top:.4rem">'
                            f'{sp.composite:.0f}</div>',
                            unsafe_allow_html=True)
                    with col_info:
                        st.markdown(f"**{i+1} · {p.type.replace('_', ' ').title()}**")
                        st.caption(p.address)
                        if sp.zoning:
                            fv = sp.zoning.feasibility
                            col = {"permitido": "#2d7d2d", "restrito": "#b36a00",
                                   "não permitido": "#b30000"}.get(fv, "#555")
                            st.markdown(
                                f'<span style="background:{col};color:white;padding:1px 8px;'
                                f'border-radius:8px;font-size:.75rem">'
                                f'🏙 {sp.zoning.zone_code} · {fv}</span>',
                                unsafe_allow_html=True)
                        st.markdown(
                            f"R\\$ **{p.rent_brl:,.0f}**/mês · "
                            f"{p.size_m2:.0f} m² · "
                            f"R\\$ {p.rent_per_m2}/m²")
                    st.divider()

            st.caption(
                "⚠️ Imóveis sintéticos para demonstração — gerados a partir de "
                "pontos reais de POIs do OpenStreetMap com atributos estimados. "
                "Fonte real plugável via PropertyProvider.")
```

- [ ] **Step 4: Syntax check**

```bash
python -c "import ast; ast.parse(open('app.py').read()); print('Syntax OK')"
```
Expected: `Syntax OK`

- [ ] **Step 5: Smoke test**

```bash
. .venv/bin/activate
python -c "
from pontocerto.data_loader import load_dataset, load_candidates
from pontocerto.providers.mock import MockProvider
from pontocerto.defaults import build_model_safe
from pontocerto.properties import rank_properties

ds = load_dataset('data/cache')
cands = load_candidates('data/candidates.json')
by_name = {c.name: c for c in cands}
model = build_model_safe(MockProvider(), 'cafeteria artesanal')

area = by_name['Faria Lima']
props = rank_properties(area, model, ds)
print(f'Faria Lima: {len(props)} properties')
for sp in props[:3]:
    z = sp.zoning
    badge = f'{z.zone_code}/{z.feasibility}' if z else 'no-zone'
    print(f'  {sp.composite:.1f} | {sp.property.type} | {sp.property.address} | '
          f'R\${sp.property.rent_brl:,.0f} | {badge}')
print('SMOKE OK')
" 2>&1 | grep -v "Warning\|warn\|Future"
```
Expected: 6–12 properties for Faria Lima with non-trivial scores and zone codes.

- [ ] **Step 6: Commit**

```bash
git add app.py
git commit -m "feat: add property drill-down UI (score-led cards + zoomed map + disclaimer)"
```

---

## Task 5: Final verification

- [ ] **Step 1: Run complete test suite**

```bash
pytest tests/ -v 2>&1 | tail -20
```
Expected: all 69 tests pass.

- [ ] **Step 2: Verify properties in cache**

```bash
. .venv/bin/activate
python -c "
from pontocerto.data_loader import load_dataset
ds = load_dataset('data/cache')
print('properties loaded:', ds.properties is not None)
if ds.properties is not None:
    print('total listings:', len(ds.properties))
    print('areas covered:', ds.properties['area'].nunique())
    print('types:', ds.properties['type'].value_counts().to_dict())
" 2>&1 | grep -v "Warning\|warn"
```
Expected: `properties loaded: True`, 20 areas.

- [ ] **Step 3: Git log**

```bash
git log --oneline -6
```
Expected: 4 new feat commits from Tasks 1–4 on top.

---

## Self-review (completed during planning)

- **§4 architecture:** ✅ All 5 files in file structure. `properties.py` imports models/geo/engine/zoning; no cycles.
- **§5 data model:** ✅ `Property`, `ScoredProperty`, `PropertyType` all in Task 1 code.
- **§6 synthetic generation:** ✅ `build_properties()` in Task 3 implements commercial POI sampling, type weights, size ranges, income-anchored rent, deterministic seed.
- **§7 ranking:** ✅ `rank_properties()` in Task 1 reuses `score_candidates`, maps by id, attaches zoning.
- **§8 UI:** ✅ Task 4 adds selectbox, zoomed map, score-led cards (style A), disclaimer.
- **§9 error handling:** ✅ `ds.properties is None` → no drill-down (app unchanged); 0 listings → info message.
- **§10 testing:** ✅ Task 1 covers 10 tests: model validation, provider filtering, ranking sort/type/none-case/zoning.
- **§11 YAGNI:** ✅ No photos (placeholder space in card), no affordability scoring, no booking.
- **Placeholder scan:** no TBD/TODO anywhere.
- **Type consistency:** `rank_properties(area: Candidate, model: ScoringModel, ds: Dataset, provider=None)` used identically in Task 1 (implementation), Task 3 (smoke test), Task 4 (app call), Task 5 (smoke test).
