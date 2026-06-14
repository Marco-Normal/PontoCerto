# Geosampa Zoning (LPUOS) Integration Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a zoning feasibility layer from SP's official LPUOS (Lei 18.177/2024) shapefile: every candidate gets a `ZoningAssessment` (zone code, zone name, feasibility verdict) displayed as a colored badge in the UI — without touching the 4-signal scoring math.

**Architecture:** Pure `pontocerto/zoning.py` module (tier table + feasibility matrix) → optional `Dataset.zoning` GeoDataFrame populated by `build_zoning()` in `build_cache.py` → point-in-polygon `assess_zoning()` called from `analyze()` → optional `ScoredCandidate.zoning` field → Streamlit badge. The AI emits `ScoringModel.zoning_intensity` (`baixa|media|alta`, default `media`) used in the feasibility comparison.

**Tech Stack:** Python, geopandas/pyogrio, Pydantic v2, pytest. Shapefile: `data/geosampa_raw/perimetro_zona_lei_18177_24.shp` (EPSG:31983, cols `cd_zoneame`, `tx_zoneame`). Already in the project root; a `data/geosampa_raw/` gitignore rule will be added.

---

## File structure

```
pontocerto/zoning.py                  ZONE_TIER table, feasibility(), ZoningAssessment
pontocerto/models.py                  ScoringModel.zoning_intensity (new optional field)
pontocerto/engine.py                  ScoredCandidate.zoning (new optional field)
pontocerto/data_loader.py             Dataset.zoning (GeoDataFrame | None); load_dataset()
scripts/build_cache.py                build_zoning() step
pontocerto/pipeline.py                assess_zoning() call, wire into analyze()
app.py                                badge rendering per candidate
tests/test_zoning.py                  pure logic tests (no shapefile needed)
tests/test_models.py                  new field tests (append)
tests/test_engine.py                  ScoredCandidate.zoning field test (append)
tests/test_pipeline.py                assess attached when Dataset.zoning is set (append)
```

**Canonical signatures:**
- `ZoningAssessment(zone_code:str, zone_name:str, tier:str, feasibility:str, note:str="")`
  - `tier`: `"alta"|"media"|"baixa"`
  - `feasibility`: `"permitido"|"restrito"|"não permitido"`
- `assess_zoning(point_metric: Point, zoning_gdf: gpd.GeoDataFrame, intensity: str) -> ZoningAssessment | None`
- `ScoredCandidate.zoning: ZoningAssessment | None = None`
- `ScoringModel.zoning_intensity: Literal["baixa","media","alta"] = "media"`
- `Dataset.zoning: gpd.GeoDataFrame | None = None`

---

## Task A: `pontocerto/zoning.py` — pure logic, no data needed

**Files:**
- Create: `pontocerto/zoning.py`
- Create: `tests/test_zoning.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_zoning.py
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
```

- [ ] **Step 2: Run to confirm fails**

```bash
cd /home/marco_note/tmp/Lastro/.worktrees/pontocerto
. .venv/bin/activate
pytest tests/test_zoning.py -v
```
Expected: FAIL `ModuleNotFoundError: pontocerto.zoning`

- [ ] **Step 3: Implement `pontocerto/zoning.py`**

```python
"""Zoning feasibility assessment using São Paulo LPUOS (Lei 18.177/2024).

Tier mapping based on allowed commercial intensity per zone class.
DISCLAIMER: this is an estimate — consult the official SMUL/Geoinfo
portal for legally binding use-of-land verification.
"""
from __future__ import annotations
from typing import Literal
from pydantic import BaseModel
from shapely.geometry import Point

# ------------------------------------------------------------------
# Zone → commercial-permissiveness tier
# Source: Lei 18.177/2024 zone descriptions
# ------------------------------------------------------------------
ZONE_TIER: dict[str, str] = {
    # Alta — commerce strongly permitted (centralities, axes, economic, industrial)
    "ZC":     "alta",   # Zona Centralidade
    "ZCa":    "alta",   # Zona Centralidade Ambiental
    "ZC-ZEIS":"alta",   # Zona Centralidade lindeira à ZEIS
    "ZEU":    "alta",   # Zona Eixo de Estruturação da Transformação Urbana
    "ZEUP":   "alta",   # Zona Eixo de Estruturação da Transformação Urbana Previsto
    "ZEUa":   "alta",   # Zona Eixo (variante ambiental)
    "ZEUPa":  "alta",   # Zona Eixo Previsto (variante ambiental)
    "ZEM":    "alta",   # Zona Eixo Metropolitana
    "ZEMP":   "alta",   # Zona Eixo Metropolitana Previsto
    "ZCOR-2": "alta",   # Zona Corredor 2
    "ZCOR-3": "alta",   # Zona Corredor 3
    "ZDE-1":  "alta",   # Zona de Desenvolvimento Econômico 1
    "ZDE-2":  "alta",   # Zona de Desenvolvimento Econômico 2
    "ZPI-1":  "alta",   # Zona Predominantemente Industrial 1
    "ZPI-2":  "alta",   # Zona Predominantemente Industrial 2
    # Média — mixed / moderate-intensity commerce
    "ZM":     "media",  # Zona Mista
    "ZMa":    "media",  # Zona Mista Ambiental
    "ZMIS":   "media",  # Zona Mista de Interesse Social
    "ZMISa":  "media",  # Zona Mista de Interesse Social Ambiental
    "ZPR":    "media",  # Zona Predominantemente Residencial
    "ZCOR-1": "media",  # Zona Corredor 1 (residential-adjacent)
    "ZCORa":  "media",  # Zona Corredor Ambiental
    "ZOE":    "media",  # Zona de Ocupação Especial
    # Baixa — residential-exclusive, preservation, housing-priority, clubs
    "ZER-1":  "baixa",  # Zona Exclusivamente Residencial 1
    "ZER-2":  "baixa",  # Zona Exclusivamente Residencial 2
    "ZERa":   "baixa",  # Zona Exclusivamente Residencial Ambiental
    "ZEPAM":  "baixa",  # Zona Especial de Preservação Ambiental
    "ZEP":    "baixa",  # Zona Especial de Preservação
    "ZPDS":   "baixa",  # Zona de Preservação e Desenvolvimento Sustentável
    "ZPDSr":  "baixa",  # Zona de Preservação e Desenvolvimento Sustentável Rural
    "ZEIS-1": "baixa",  # Zona Especial de Interesse Social 1
    "ZEIS-2": "baixa",  # Zona Especial de Interesse Social 2
    "ZEIS-3": "baixa",  # Zona Especial de Interesse Social 3
    "ZEIS-4": "baixa",  # Zona Especial de Interesse Social 4
    "ZEIS-5": "baixa",  # Zona Especial de Interesse Social 5
    "AC-1":   "baixa",  # Clubes Esportivos Sociais
    "AC-2":   "baixa",  # Clubes de Campo e Náuticos
}

# ------------------------------------------------------------------
# Feasibility matrix: zone tier × business intensity
# ------------------------------------------------------------------
FEASIBILITY_MATRIX: dict[tuple[str, str], str] = {
    ("alta",  "baixa"):  "permitido",
    ("alta",  "media"):  "permitido",
    ("alta",  "alta"):   "permitido",
    ("media", "baixa"):  "permitido",
    ("media", "media"):  "permitido",
    ("media", "alta"):   "restrito",
    ("baixa", "baixa"):  "restrito",
    ("baixa", "media"):  "não permitido",
    ("baixa", "alta"):   "não permitido",
}

DISCLAIMER = (
    "Estimativa baseada no zoneamento oficial da Prefeitura de SP (Lei 18.177/2024). "
    "Não substitui a consulta de uso do solo na SMUL."
)


def zone_tier(code: str) -> str:
    """Return commercial-permissiveness tier for a zone code; default 'media'."""
    return ZONE_TIER.get(code, "media")


def feasibility(tier: str, intensity: str) -> str:
    """Return feasibility verdict for a zone tier + business intensity."""
    return FEASIBILITY_MATRIX.get((tier, intensity), "restrito")


class ZoningAssessment(BaseModel):
    zone_code: str
    zone_name: str
    tier: Literal["alta", "media", "baixa"]
    feasibility: Literal["permitido", "restrito", "não permitido"]
    note: str = DISCLAIMER


def assess_zoning(
    point_metric: Point,
    zoning_gdf: "gpd.GeoDataFrame",
    intensity: str,
) -> ZoningAssessment | None:
    """Point-in-polygon lookup; returns None if no zone found."""
    if zoning_gdf is None or len(zoning_gdf) == 0:
        return None
    hits = zoning_gdf[zoning_gdf.geometry.contains(point_metric)]
    if hits.empty:
        # Nearest polygon fallback (handles boundary/gap cases)
        idx = zoning_gdf.geometry.distance(point_metric).idxmin()
        hits = zoning_gdf.loc[[idx]]
    row = hits.iloc[0]
    code = str(row["zone_code"])
    t = zone_tier(code)
    return ZoningAssessment(
        zone_code=code,
        zone_name=str(row["zone_name"]),
        tier=t,
        feasibility=feasibility(t, intensity),
    )
```

- [ ] **Step 4: Run to confirm pass**

```bash
pytest tests/test_zoning.py -v
```
Expected: PASS (8 tests)

Run full suite:
```bash
pytest tests/ -q
```
Expected: all pass (47 tests)

- [ ] **Step 5: Commit**

```bash
git add pontocerto/zoning.py tests/test_zoning.py
git commit -m "feat: add LPUOS zoning tier table + feasibility matrix + ZoningAssessment"
```

---

## Task B: `ScoringModel.zoning_intensity` + mock/Anthropic updates

**Files:**
- Modify: `pontocerto/models.py`
- Modify: `pontocerto/providers/mock.py`
- Modify: `pontocerto/providers/anthropic_provider.py`
- Test: append to `tests/test_models.py`

- [ ] **Step 1: Write failing test (append to `tests/test_models.py`)**

```python
# append to tests/test_models.py
def test_zoning_intensity_defaults_to_media():
    from pontocerto.models import ScoringModel, TargetPersona, WEIGHT_KEYS
    m = ScoringModel(
        business_type="x",
        target_persona=TargetPersona(summary="s", age_range=(25, 40),
                                     income_bracket="media", density_preference="media"),
        catchment_radius_m=500, weights={k: 1 for k in WEIGHT_KEYS},
        competition_stance="threat", category_keywords=[], context_categories=[])
    assert m.zoning_intensity == "media"

def test_zoning_intensity_accepts_valid_values():
    from pontocerto.models import ScoringModel, TargetPersona, WEIGHT_KEYS
    for val in ("baixa", "media", "alta"):
        m = ScoringModel(
            business_type="x",
            target_persona=TargetPersona(summary="s", age_range=(25, 40),
                                         income_bracket="media", density_preference="media"),
            catchment_radius_m=500, weights={k: 1 for k in WEIGHT_KEYS},
            competition_stance="threat", category_keywords=[], context_categories=[],
            zoning_intensity=val)
        assert m.zoning_intensity == val
```

- [ ] **Step 2: Run to confirm fails**

```bash
pytest tests/test_models.py -v -k "zoning_intensity"
```
Expected: FAIL (AttributeError)

- [ ] **Step 3: Add field to `pontocerto/models.py`**

In `ScoringModel`, add after `rationale: str = ""`:

```python
    zoning_intensity: Literal["baixa", "media", "alta"] = "media"
```

Also ensure the `Literal` import already exists at the top of models.py (it does — check before adding).

- [ ] **Step 4: Update `pontocerto/providers/mock.py`**

Add `zoning_intensity` to each `ScoringModel(...)` call in `build_model`:

| business type | zoning_intensity |
|---|---|
| cafeteria | `"media"` — café fits most zones |
| loja de roupas | `"media"` |
| restaurante | `"media"` |
| academia/fitness | `"media"` |
| farmácia | `"baixa"` — quiet, fits even ZER |
| padaria | `"baixa"` — neighborhood-scale, quiet |
| generic fallback | `"media"` |

- [ ] **Step 5: Update `pontocerto/providers/anthropic_provider.py`**

In `_TOOL["input_schema"]["properties"]`, add:
```python
"zoning_intensity": {"enum": ["baixa", "media", "alta"]},
```

In `_TOOL["input_schema"]["required"]`, add `"zoning_intensity"`.

In `_SYSTEM`, append: `" Classifique a intensidade de uso do negócio (zoning_intensity): baixa (escritório quieto, farmácia), media (café, restaurante, loja), alta (bar, boate, indústria ruidosa)."`

- [ ] **Step 6: Run to confirm pass**

```bash
pytest tests/test_models.py tests/test_providers.py -q
```
Expected: all pass

- [ ] **Step 7: Commit**

```bash
git add pontocerto/models.py pontocerto/providers/mock.py pontocerto/providers/anthropic_provider.py tests/test_models.py
git commit -m "feat: add ScoringModel.zoning_intensity field + emit from mock and Anthropic"
```

---

## Task C: `build_zoning()` loader + `Dataset.zoning`

**Files:**
- Modify: `pontocerto/data_loader.py`
- Modify: `scripts/build_cache.py`
- Modify: `.gitignore`

The raw shapefile lives at `/home/marco_note/tmp/Lastro/data/geosampa_raw/perimetro_zona_lei_18177_24.shp`. The script copies relevant data from there (it does NOT need network access). No new tests needed — `load_dataset()` already has coverage; the zoning field is None-safe.

- [ ] **Step 1: Add `.gitignore` rule for `data/geosampa_raw/`**

Open `.gitignore` and add under the `# Generated data` section:
```
data/geosampa_raw/
```

- [ ] **Step 2: Extend `Dataset` dataclass in `pontocerto/data_loader.py`**

Add one field:
```python
    zoning: gpd.GeoDataFrame | None = None  # zone polygons: zone_code, zone_name, geometry
```

Update `load_dataset()` to load zoning if the parquet exists:
```python
    zoning_path = d / "zoning.parquet"
    zoning = _read(zoning_path) if zoning_path.exists() else None
    return Dataset(
        pois=_read(d / "pois.parquet"),
        sectors=_read(d / "sectors.parquet"),
        transit=_read(d / "transit.parquet"),
        intersections=_read(d / "intersections.parquet"),
        zoning=zoning,
    )
```

- [ ] **Step 3: Add `build_zoning()` to `scripts/build_cache.py`**

```python
GEOSAMPA_RAW = Path("data/geosampa_raw")
ZONING_SHP = GEOSAMPA_RAW / "perimetro_zona_lei_18177_24.shp"

def build_zoning(poly):
    """Read SP official LPUOS zoning shapefile (Lei 18.177/2024), clip to bbox."""
    from pyogrio import read_dataframe
    if not ZONING_SHP.exists():
        print(f"Zoning shapefile not found at {ZONING_SHP}, skipping.")
        return None
    gdf = read_dataframe(
        str(ZONING_SHP),
        columns=["cd_zoneame", "tx_zoneame"],
        bbox=poly.bounds,               # (minx, miny, maxx, maxy) in the file's CRS
    )
    gdf = gdf.rename(columns={"cd_zoneame": "zone_code", "tx_zoneame": "zone_name"})
    gdf = gdf[["zone_code", "zone_name", "geometry"]].copy()
    # Already EPSG:31983 — no reprojection needed
    return gdf
```

Call it in `main()` after `build_sectors()`:
```python
    log.info("build_cache.building_zoning")
    zoning = build_zoning(poly)
    if zoning is not None:
        zoning.to_parquet(OUT / "zoning.parquet")
        log.info("build_cache.zoning_done", extra={"fields": {"n_polygons": len(zoning)}})
    else:
        log.warning("build_cache.zoning_skipped")
```

- [ ] **Step 4: Copy raw shapefile into the worktree**

The raw file lives in the main repo. Copy all sidecars into `data/geosampa_raw/` within the worktree so `build_cache.py` can find it:

```bash
mkdir -p data/geosampa_raw
cp /home/marco_note/tmp/Lastro/data/geosampa_raw/perimetro_zona_lei_18177_24.* data/geosampa_raw/
ls -lh data/geosampa_raw/
```

- [ ] **Step 5: Run `build_zoning()` in isolation to verify it works**

```bash
uv run python -c "
import sys; sys.path.insert(0, '.')
from scripts.build_cache import build_zoning, BBOX
import osmnx as ox
poly = ox.utils_geo.bbox_to_poly(BBOX[3], BBOX[1], BBOX[2], BBOX[0])
gdf = build_zoning(poly)
print('rows:', len(gdf))
print('cols:', list(gdf.columns))
print(gdf.head(3).to_string())
print('zone_codes sample:', gdf['zone_code'].value_counts().head(5).to_dict())
"
```
Expected: prints rows/cols and zone_code distribution.

- [ ] **Step 6: Run full `build_cache.py`** (no network needed — reads local shapefile)

```bash
uv run python scripts/build_cache.py
ls -lh data/cache/
```
Expected: `zoning.parquet` appears alongside the existing parquet files.

- [ ] **Step 7: Verify `load_dataset()` picks it up**

```bash
uv run python -c "
from pontocerto.data_loader import load_dataset
ds = load_dataset('data/cache')
print('zoning loaded:', ds.zoning is not None)
if ds.zoning is not None:
    print('zoning rows:', len(ds.zoning))
    print('sample zone_codes:', ds.zoning['zone_code'].value_counts().head(5).to_dict())
"
```
Expected: `zoning loaded: True` and sensible counts.

- [ ] **Step 8: Commit**

```bash
git add pontocerto/data_loader.py scripts/build_cache.py .gitignore
git commit -m "feat: build_zoning() loader + Dataset.zoning (None-safe)"
```

---

## Task D: `assess_zoning()` wired into `analyze()` + `ScoredCandidate.zoning`

**Files:**
- Modify: `pontocerto/engine.py` (`ScoredCandidate.zoning` field)
- Modify: `pontocerto/pipeline.py` (call `assess_zoning()` per candidate)
- Test: append to `tests/test_engine.py` and `tests/test_pipeline.py`

- [ ] **Step 1: Add `zoning` field to `ScoredCandidate` in `pontocerto/models.py`**

Add after `composite: float`:
```python
    zoning: "ZoningAssessment | None" = None
```

Also add the forward-ref import at the top:
```python
from __future__ import annotations
```
(models.py may not have this yet — add if absent to allow the forward reference)

- [ ] **Step 2: Write failing tests**

Append to `tests/test_engine.py`:
```python
def test_scored_candidate_zoning_field_defaults_none(dataset, two_candidates):
    from pontocerto.models import TargetPersona, ScoringModel, WEIGHT_KEYS
    model = ScoringModel(
        business_type="cafe",
        target_persona=TargetPersona(summary="x", age_range=(25, 40),
                                     income_bracket="media_alta", density_preference="alta"),
        catchment_radius_m=300, weights={k: 1 for k in WEIGHT_KEYS},
        competition_stance="demand", category_keywords=["cafe"], context_categories=["office"])
    ranked = score_candidates(two_candidates, model, dataset)
    assert all(s.zoning is None for s in ranked)
```

Append to `tests/test_pipeline.py`:
```python
def test_analyze_attaches_zoning_when_dataset_has_zoning(dataset, two_candidates):
    import geopandas as gpd
    from shapely.geometry import box
    from pontocerto.geo import METRIC_CRS, make_point_metric
    from pontocerto.providers.mock import MockProvider
    from pontocerto.data_loader import Dataset

    # Build a minimal synthetic zoning GDF that covers candidate A
    a = make_point_metric(two_candidates[0].lat, two_candidates[0].lon)
    zoning_gdf = gpd.GeoDataFrame(
        {"zone_code": ["ZC"], "zone_name": ["Zona Centralidade"]},
        geometry=[box(a.x - 1000, a.y - 1000, a.x + 1000, a.y + 1000)],
        crs=METRIC_CRS)
    ds_with_zoning = Dataset(
        pois=dataset.pois, sectors=dataset.sectors,
        transit=dataset.transit, intersections=dataset.intersections,
        zoning=zoning_gdf)

    _, ranked, _ = analyze("cafeteria", two_candidates, ds_with_zoning, provider=MockProvider())
    # At least candidate A (inside the polygon) should have zoning attached
    zoned = [s for s in ranked if s.zoning is not None]
    assert len(zoned) >= 1
    assert zoned[0].zoning.zone_code == "ZC"
    assert zoned[0].zoning.feasibility == "permitido"
```

- [ ] **Step 3: Run to confirm fails**

```bash
pytest tests/test_engine.py::test_scored_candidate_zoning_field_defaults_none \
       tests/test_pipeline.py::test_analyze_attaches_zoning_when_dataset_has_zoning -v
```

- [ ] **Step 4: Wire `assess_zoning` into `pontocerto/pipeline.py`**

Add import at top:
```python
from .zoning import assess_zoning
```

After the `ranked = score_candidates(...)` call, add a zoning enrichment pass:
```python
    if ds.zoning is not None:
        intensity = model.zoning_intensity
        enriched = []
        for sc in ranked:
            from .geo import make_point_metric
            pt = make_point_metric(sc.candidate.lat, sc.candidate.lon)
            az = assess_zoning(pt, ds.zoning, intensity)
            enriched.append(sc.model_copy(update={"zoning": az}))
            if az:
                log.info("zoning.assessed", extra={"fields": {
                    "candidate": sc.candidate.name,
                    "zone_code": az.zone_code,
                    "tier": az.tier,
                    "feasibility": az.feasibility,
                }})
        ranked = enriched
```

- [ ] **Step 5: Run to confirm pass**

```bash
pytest tests/test_engine.py tests/test_pipeline.py tests/test_zoning.py -q
```
Expected: all pass

Full suite:
```bash
pytest tests/ -q
```

- [ ] **Step 6: Commit**

```bash
git add pontocerto/models.py pontocerto/pipeline.py tests/test_engine.py tests/test_pipeline.py
git commit -m "feat: assess_zoning() wired into analyze(), ScoredCandidate.zoning field"
```

---

## Task E: UI badge + disclaimer + logging

**Files:**
- Modify: `app.py`

UI is manually verified. No new unit tests — logic is in `zoning.py` (tested in A).

- [ ] **Step 1: Update `app.py`**

Add import at top:
```python
from pontocerto.zoning import DISCLAIMER as ZONING_DISCLAIMER
```

Replace the right-column signal-bars section with this updated version that adds a zoning badge per candidate:

```python
    with right:
        for i, s in enumerate(ranked):
            st.markdown(f"**{i + 1} · {s.candidate.name}** — {s.composite:.0f}/100")

            # Zoning badge
            if s.zoning:
                f_val = s.zoning.feasibility
                color = {"permitido": "green", "restrito": "orange",
                         "não permitido": "red"}.get(f_val, "gray")
                st.markdown(
                    f'<span style="background:{color};color:white;padding:2px 8px;'
                    f'border-radius:10px;font-size:.8rem">'
                    f'🏙 {s.zoning.zone_code} · {f_val}</span>',
                    unsafe_allow_html=True)
                st.caption(f"{s.zoning.zone_name} — {ZONING_DISCLAIMER}")

            st.progress(min(1.0, s.signals.footfall / 100), text=f"Fluxo {s.signals.footfall:.0f}")
            st.progress(min(1.0, s.signals.demographics / 100), text=f"Demografia {s.signals.demographics:.0f}")
            st.progress(min(1.0, s.signals.competition / 100),
                        text=f"Concorrência ({hint}) {s.signals.competition:.0f}")
            st.progress(min(1.0, s.signals.context_fit / 100), text=f"Contexto {s.signals.context_fit:.0f}")
```

- [ ] **Step 2: Syntax check**

```bash
python -c "import ast; ast.parse(open('app.py').read()); print('Syntax OK')"
```

- [ ] **Step 3: Smoke test**

```bash
uv run python -c "
from pontocerto.data_loader import load_dataset, load_candidates
from pontocerto.defaults import build_model_safe
from pontocerto.engine import score_candidates
from pontocerto.providers.mock import MockProvider
from pontocerto.pipeline import analyze

ds = load_dataset('data/cache')
cands = load_candidates('data/candidates.json')[:5]
_, ranked, verdict = analyze('cafeteria artesanal', cands, ds, provider=MockProvider())
print('verdict:', verdict)
for s in ranked:
    z = s.zoning
    badge = f'{z.zone_code} / {z.tier} / {z.feasibility}' if z else 'no zoning'
    print(f'  {s.candidate.name}: {s.composite:.1f} | zoning: {badge}')
"
```
Expected: each candidate has a zone code + feasibility verdict.

- [ ] **Step 4: Commit**

```bash
git add app.py
git commit -m "feat: zoning badge (zone code + feasibility + disclaimer) per candidate in UI"
```

---

## Task F: Full-suite verification + gitignore check

- [ ] **Step 1: Run complete test suite**

```bash
pytest tests/ -v 2>&1 | tail -30
```
Expected: all tests pass.

- [ ] **Step 2: Verify `data/geosampa_raw/` is gitignored**

```bash
git status --short | grep geosampa
```
Expected: nothing printed (the directory is ignored).

- [ ] **Step 3: Check git log**

```bash
git log --oneline -6
```
Expected: the 5 new feat commits from Tasks A–E visible on `feat/pontocerto`.

- [ ] **Step 4: Report complete**

Print:
- Test count and all-pass confirmation
- The zoning parquet row count
- A sample of candidates with their zone codes + feasibility verdicts
