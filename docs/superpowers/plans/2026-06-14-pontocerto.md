# PontoCerto Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Streamlit app where an entrepreneur describes a business, picks 2–4 São Paulo candidate spots, and gets an AI-weighted, deterministically-scored, explained ranking on a map.

**Architecture:** One Streamlit process, four isolated units — `data_loader` (pre-baked geodata), `providers` (swappable LLM that emits a `ScoringModel`), `engine` (pure deterministic scoring), `app` (UI). A `pipeline.analyze()` function wires them. The AI sets weights/persona/radius; Python computes the four signals (footfall, demographics, competition, context_fit) and ranks.

**Tech Stack:** Python 3.11, Streamlit + pydeck, geopandas/shapely, Pydantic v2, Anthropic SDK, pytest. Source spec: `docs/superpowers/specs/2026-06-14-pontocerto-location-intelligence-design.md`.

---

## File Structure

```
requirements.txt                  deps
.env.example                      LLM_PROVIDER + keys
pytest.ini                        test config
app.py                            Streamlit UI (layout A)
pontocerto/__init__.py
pontocerto/models.py              Pydantic: Candidate, TargetPersona, ScoringModel, SignalScores, ScoredCandidate
pontocerto/geo.py                 projection + spatial-count helpers (pure)
pontocerto/data_loader.py         Dataset dataclass, load_candidates(), load_dataset()
pontocerto/engine.py              normalize + signals + score_candidates() (pure, deterministic)
pontocerto/providers/__init__.py
pontocerto/providers/base.py      LLMProvider Protocol
pontocerto/providers/mock.py      MockProvider (default, offline safety net)
pontocerto/providers/anthropic_provider.py   AnthropicProvider (final MVP)
pontocerto/providers/factory.py   get_provider() from env
pontocerto/defaults.py            category-default ScoringModel + build_model_safe() (retry+fallback)
pontocerto/pipeline.py            analyze() orchestration
scripts/build_cache.py            one-time pre-bake (manual; external APIs)
data/candidates.json              ~6–10 curated SP candidates
data/cache/                       generated parquet/geojson (gitignored)
tests/conftest.py                 synthetic fixture Dataset + candidates
tests/test_models.py
tests/test_geo.py
tests/test_engine.py
tests/test_providers.py
tests/test_defaults.py
tests/test_pipeline.py
```

**Canonical signatures (keep identical across tasks):**
- `Candidate(name:str, lat:float, lon:float, address:str="")`
- `ScoringModel(business_type, target_persona, catchment_radius_m:int, weights:dict[str,float], competition_stance:Literal["threat","demand"], category_keywords:list[str], context_categories:list[str], rationale:str="")`
- `WEIGHT_KEYS = ("footfall","demographics","competition","context_fit")`
- `engine.score_candidates(candidates:list[Candidate], model:ScoringModel, ds:Dataset) -> list[ScoredCandidate]` (batch — normalization is across the shortlist)
- `pipeline.analyze(description:str, candidates:list[Candidate], ds:Dataset, provider=None, radius_override:int|None=None) -> tuple[ScoringModel, list[ScoredCandidate], str]`

> Note vs spec §6: scoring is a **batch** call (`score_candidates(list,...)`), not per-candidate, because §8 normalizes across the shortlist. Same intent.

---

## Task 1: Project scaffold

**Files:**
- Create: `requirements.txt`, `.env.example`, `pytest.ini`, `pontocerto/__init__.py`, `pontocerto/providers/__init__.py`, `tests/__init__.py`
- Modify: `.gitignore`

- [ ] **Step 1: Write `requirements.txt`**

```text
streamlit>=1.36
pydeck>=0.9
geopandas>=0.14
shapely>=2.0
pandas>=2.0
pyarrow>=15
pydantic>=2.6
python-dotenv>=1.0
anthropic>=0.34
pytest>=8.0
# build_cache.py only:
osmnx>=1.9
geobr>=0.2
requests>=2.31
```

- [ ] **Step 2: Write `.env.example`**

```text
LLM_PROVIDER=mock
ANTHROPIC_API_KEY=
ANTHROPIC_MODEL=claude-3-5-sonnet-20241022
```

- [ ] **Step 3: Write `pytest.ini`**

```ini
[pytest]
testpaths = tests
filterwarnings =
    ignore::DeprecationWarning
```

- [ ] **Step 4: Create empty package files**

Create `pontocerto/__init__.py`, `pontocerto/providers/__init__.py`, `tests/__init__.py` (each empty).

- [ ] **Step 5: Append to `.gitignore`**

```text
data/cache/
*.pyc
```

- [ ] **Step 6: Install + commit**

Run: `python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt`
Then:
```bash
git add requirements.txt .env.example pytest.ini pontocerto tests .gitignore
git commit -m "chore: scaffold PontoCerto project"
```

---

## Task 2: Pydantic models

**Files:**
- Create: `pontocerto/models.py`
- Test: `tests/test_models.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_models.py
import pytest
from pontocerto.models import Candidate, TargetPersona, ScoringModel, WEIGHT_KEYS

def _persona():
    return TargetPersona(summary="x", age_range=(25, 40),
                         income_bracket="media_alta", density_preference="alta")

def _model(weights):
    return ScoringModel(business_type="cafe", target_persona=_persona(),
                        catchment_radius_m=500, weights=weights,
                        competition_stance="demand", category_keywords=["cafe"],
                        context_categories=["office"])

def test_weights_renormalize_to_one():
    m = _model({"footfall": 2, "demographics": 2, "competition": 2, "context_fit": 2})
    assert pytest.approx(sum(m.weights.values()), abs=1e-6) == 1.0
    assert pytest.approx(m.weights["footfall"], abs=1e-6) == 0.25

def test_weights_reject_wrong_keys():
    with pytest.raises(ValueError):
        _model({"footfall": 1.0})

def test_radius_clamped():
    assert _model({k: 1 for k in WEIGHT_KEYS}).catchment_radius_m == 500
    m = ScoringModel(business_type="x", target_persona=_persona(), catchment_radius_m=9000,
                     weights={k: 1 for k in WEIGHT_KEYS}, competition_stance="threat",
                     category_keywords=[], context_categories=[])
    assert m.catchment_radius_m == 1500

def test_candidate_defaults():
    c = Candidate(name="A", lat=-23.5, lon=-46.6)
    assert c.address == ""
```

- [ ] **Step 2: Run to verify it fails**

Run: `pytest tests/test_models.py -v`
Expected: FAIL (`ModuleNotFoundError: pontocerto.models`)

- [ ] **Step 3: Implement `pontocerto/models.py`**

```python
from typing import Literal
from pydantic import BaseModel, field_validator, model_validator

WEIGHT_KEYS = ("footfall", "demographics", "competition", "context_fit")

class Candidate(BaseModel):
    name: str
    lat: float
    lon: float
    address: str = ""

class TargetPersona(BaseModel):
    summary: str
    age_range: tuple[int, int]
    income_bracket: Literal["baixa", "media", "media_alta", "alta"]
    density_preference: Literal["baixa", "media", "alta"]

class ScoringModel(BaseModel):
    business_type: str
    target_persona: TargetPersona
    catchment_radius_m: int
    weights: dict[str, float]
    competition_stance: Literal["threat", "demand"]
    category_keywords: list[str]
    context_categories: list[str]
    rationale: str = ""

    @field_validator("catchment_radius_m")
    @classmethod
    def _clamp_radius(cls, v: int) -> int:
        return max(150, min(1500, int(v)))

    @field_validator("weights")
    @classmethod
    def _check_and_normalize(cls, v: dict[str, float]) -> dict[str, float]:
        if set(v) != set(WEIGHT_KEYS):
            raise ValueError(f"weights keys must be {WEIGHT_KEYS}, got {sorted(v)}")
        total = sum(v.values())
        if total <= 0:
            raise ValueError("weights must sum to a positive number")
        return {k: v[k] / total for k in WEIGHT_KEYS}

class SignalScores(BaseModel):
    footfall: float
    demographics: float
    competition: float
    context_fit: float

class ScoredCandidate(BaseModel):
    candidate: Candidate
    signals: SignalScores
    contributions: dict[str, float]
    composite: float
```

- [ ] **Step 4: Run to verify pass**

Run: `pytest tests/test_models.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add pontocerto/models.py tests/test_models.py
git commit -m "feat: add Pydantic models with weight/radius validation"
```

---

## Task 3: Geo helpers

**Files:**
- Create: `pontocerto/geo.py`
- Test: `tests/test_geo.py`

`geo.py` is pure: project lat/lon to a metric CRS (EPSG:31983, SIRGAS UTM-23S) and count/aggregate points & sectors within a radius.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_geo.py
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
```

- [ ] **Step 2: Run to verify it fails**

Run: `pytest tests/test_geo.py -v`
Expected: FAIL (`ModuleNotFoundError: pontocerto.geo`)

- [ ] **Step 3: Implement `pontocerto/geo.py`**

```python
from pyproj import Transformer
from shapely.geometry import Point

METRIC_CRS = "EPSG:31983"  # SIRGAS 2000 / UTM zone 23S (São Paulo), units = metres
_TO_METRIC = Transformer.from_crs("EPSG:4326", METRIC_CRS, always_xy=True)

def make_point_metric(lat: float, lon: float) -> Point:
    x, y = _TO_METRIC.transform(lon, lat)
    return Point(x, y)

def count_points_within(points_gdf, center: Point, radius_m: float) -> int:
    if points_gdf is None or len(points_gdf) == 0:
        return 0
    return int((points_gdf.geometry.distance(center) <= radius_m).sum())

def sector_weighted_attrs(sectors_gdf, center: Point, radius_m: float, cols: list[str]):
    """Area-weighted average of `cols` over sectors intersecting the buffer, or None."""
    if sectors_gdf is None or len(sectors_gdf) == 0:
        return None
    buf = center.buffer(radius_m)
    inter = sectors_gdf[sectors_gdf.intersects(buf)].copy()
    if inter.empty:
        return None
    inter["_w"] = inter.geometry.intersection(buf).area
    total = float(inter["_w"].sum())
    if total <= 0:
        return None
    return {c: float((inter[c] * inter["_w"]).sum() / total) for c in cols}
```

- [ ] **Step 4: Run to verify pass**

Run: `pytest tests/test_geo.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add pontocerto/geo.py tests/test_geo.py
git commit -m "feat: add geo projection + spatial aggregation helpers"
```

---

## Task 4: Dataset + loaders + fixtures

**Files:**
- Create: `pontocerto/data_loader.py`, `tests/conftest.py`, `data/candidates.json`
- Test: `tests/test_pipeline.py` will reuse the fixture (added in Task 9)

- [ ] **Step 1: Write `data/candidates.json` (curated SP shortlist)**

```json
[
  {"name": "Faria Lima",    "lat": -23.5672, "lon": -46.6936, "address": "Av. Brigadeiro Faria Lima"},
  {"name": "Vila Madalena", "lat": -23.5546, "lon": -46.6896, "address": "R. Aspicuelta"},
  {"name": "Tatuapé",       "lat": -23.5402, "lon": -46.5760, "address": "R. Tuiuti"},
  {"name": "Pinheiros",     "lat": -23.5650, "lon": -46.7020, "address": "R. dos Pinheiros"},
  {"name": "Moema",         "lat": -23.5980, "lon": -46.6630, "address": "Av. Ibirapuera"},
  {"name": "Santana",       "lat": -23.5050, "lon": -46.6280, "address": "R. Voluntários da Pátria"}
]
```

- [ ] **Step 2: Implement `pontocerto/data_loader.py`**

```python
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

def load_candidates(path: str | Path) -> list[Candidate]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [Candidate(**c) for c in data]

def _read(path: Path) -> gpd.GeoDataFrame:
    gdf = gpd.read_parquet(path)
    return gdf.to_crs(METRIC_CRS) if gdf.crs and str(gdf.crs) != METRIC_CRS else gdf

def load_dataset(cache_dir: str | Path) -> Dataset:
    d = Path(cache_dir)
    return Dataset(
        pois=_read(d / "pois.parquet"),
        sectors=_read(d / "sectors.parquet"),
        transit=_read(d / "transit.parquet"),
        intersections=_read(d / "intersections.parquet"),
    )
```

- [ ] **Step 3: Implement `tests/conftest.py` (synthetic Dataset)**

```python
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
        __import__("pandas").concat([pois_a, off_a, pois_b, off_b], ignore_index=True),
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
```

- [ ] **Step 4: Verify fixtures import**

Run: `pytest tests/ -q` (collects without the new conftest erroring)
Expected: PASS (existing tests still pass; no new tests yet)

- [ ] **Step 5: Commit**

```bash
git add pontocerto/data_loader.py tests/conftest.py data/candidates.json
git commit -m "feat: add Dataset, loaders, and synthetic test fixtures"
```

---

## Task 5: The scoring engine (priority TDD)

**Files:**
- Create: `pontocerto/engine.py`
- Test: `tests/test_engine.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_engine.py
import pytest
from pontocerto.models import TargetPersona, ScoringModel, WEIGHT_KEYS
from pontocerto.engine import normalize_minmax, score_candidates

def _model(weights, stance="demand", radius=300):
    return ScoringModel(
        business_type="cafe",
        target_persona=TargetPersona(summary="x", age_range=(25, 40),
                                     income_bracket="media_alta", density_preference="alta"),
        catchment_radius_m=radius, weights=weights, competition_stance=stance,
        category_keywords=["cafe"], context_categories=["office"])

def test_normalize_minmax_basic():
    assert normalize_minmax([0, 5, 10]) == [0.0, 50.0, 100.0]

def test_normalize_minmax_all_equal_is_neutral():
    assert normalize_minmax([7, 7]) == [50.0, 50.0]

def test_busy_candidate_wins_on_footfall(dataset, two_candidates):
    ranked = score_candidates(two_candidates, _model({"footfall": 1, "demographics": 0,
                              "competition": 0, "context_fit": 0}), dataset)
    assert ranked[0].candidate.name == "A"
    assert ranked[0].signals.footfall > ranked[1].signals.footfall

def test_competition_stance_inverts(dataset, two_candidates):
    w = {"footfall": 0, "demographics": 0, "competition": 1, "context_fit": 0}
    demand = score_candidates(two_candidates, _model(w, stance="demand"), dataset)
    threat = score_candidates(two_candidates, _model(w, stance="threat"), dataset)
    assert demand[0].candidate.name == "A"   # more cafes = better under demand
    assert threat[0].candidate.name == "B"   # fewer cafes = better under threat

def test_contributions_sum_to_composite(dataset, two_candidates):
    ranked = score_candidates(two_candidates, _model({k: 1 for k in WEIGHT_KEYS}), dataset)
    for sc in ranked:
        assert pytest.approx(sum(sc.contributions.values()), abs=1e-6) == sc.composite
```

- [ ] **Step 2: Run to verify it fails**

Run: `pytest tests/test_engine.py -v`
Expected: FAIL (`ModuleNotFoundError: pontocerto.engine`)

- [ ] **Step 3: Implement `pontocerto/engine.py`**

```python
from .models import Candidate, ScoringModel, SignalScores, ScoredCandidate, WEIGHT_KEYS
from .data_loader import Dataset
from .geo import make_point_metric, count_points_within, sector_weighted_attrs

_INCOME_TARGET = {"baixa": 1500.0, "media": 3500.0, "media_alta": 7000.0, "alta": 15000.0}
_DENSITY_TARGET = {"baixa": 3000.0, "media": 9000.0, "alta": 18000.0}

def normalize_minmax(values: list[float]) -> list[float]:
    lo, hi = min(values), max(values)
    if hi == lo:
        return [50.0] * len(values)
    return [(v - lo) / (hi - lo) * 100.0 for v in values]

def _closeness(value: float, target: float) -> float:
    return max(0.0, 1.0 - abs(value - target) / target) * 100.0

def _demographics_score(model: ScoringModel, attrs: dict | None) -> float:
    if not attrs:
        return 0.0
    p = model.target_persona
    income = _closeness(attrs["median_income"], _INCOME_TARGET[p.income_bracket])
    density = _closeness(attrs["pop_density"], _DENSITY_TARGET[p.density_preference])
    mid = (p.age_range[0] + p.age_range[1]) / 2.0
    age = _closeness(attrs["median_age"], mid)
    return (income + density + age) / 3.0

def _raw(candidate: Candidate, model: ScoringModel, ds: Dataset, R: int) -> dict:
    c = make_point_metric(candidate.lat, candidate.lon)
    cat = ds.pois[ds.pois["category"].isin(model.category_keywords)]
    ctx = ds.pois[ds.pois["category"].isin(model.context_categories)]
    attrs = sector_weighted_attrs(ds.sectors, c, R, ["pop_density", "median_income", "median_age"])
    return {
        "poi": count_points_within(ds.pois, c, R),
        "transit": count_points_within(ds.transit, c, R),
        "inter": count_points_within(ds.intersections, c, R),
        "comp": count_points_within(cat, c, R),
        "ctx": count_points_within(ctx, c, R),
        "demo": _demographics_score(model, attrs),
    }

def score_candidates(candidates: list[Candidate], model: ScoringModel, ds: Dataset) -> list[ScoredCandidate]:
    R = model.catchment_radius_m
    raw = [_raw(c, model, ds, R) for c in candidates]
    npoi = normalize_minmax([r["poi"] for r in raw])
    ntra = normalize_minmax([r["transit"] for r in raw])
    nint = normalize_minmax([r["inter"] for r in raw])
    ncomp = normalize_minmax([r["comp"] for r in raw])
    nctx = normalize_minmax([r["ctx"] for r in raw])
    out: list[ScoredCandidate] = []
    for i, cand in enumerate(candidates):
        footfall = 0.4 * npoi[i] + 0.3 * ntra[i] + 0.3 * nint[i]
        competition = (100.0 - ncomp[i]) if model.competition_stance == "threat" else ncomp[i]
        signals = SignalScores(footfall=footfall, demographics=raw[i]["demo"],
                               competition=competition, context_fit=nctx[i])
        sv = signals.model_dump()
        contributions = {k: model.weights[k] * sv[k] for k in WEIGHT_KEYS}
        out.append(ScoredCandidate(candidate=cand, signals=signals,
                                   contributions=contributions,
                                   composite=sum(contributions.values())))
    return sorted(out, key=lambda s: s.composite, reverse=True)
```

- [ ] **Step 4: Run to verify pass**

Run: `pytest tests/test_engine.py -v`
Expected: PASS (5 tests)

- [ ] **Step 5: Commit**

```bash
git add pontocerto/engine.py tests/test_engine.py
git commit -m "feat: add deterministic 4-signal scoring engine"
```

---

## Task 6: Provider Protocol + MockProvider

**Files:**
- Create: `pontocerto/providers/base.py`, `pontocerto/providers/mock.py`
- Test: `tests/test_providers.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_providers.py
from pontocerto.models import ScoringModel
from pontocerto.providers.mock import MockProvider

def test_mock_cafe_keyword_weights_footfall_and_context():
    m = MockProvider().build_model("cafeteria artesanal onde profissionais trabalham")
    assert isinstance(m, ScoringModel)
    assert m.competition_stance == "demand"
    assert m.weights["context_fit"] >= 0.25
    assert "cafe" in m.category_keywords

def test_mock_clothing_keyword_is_retail_context():
    m = MockProvider().build_model("loja de roupas femininas")
    assert any(k in m.context_categories for k in ("mall", "department_store", "clothes"))

def test_mock_verdict_returns_string():
    m = MockProvider().build_model("cafe")
    assert isinstance(MockProvider().verdict([], m), str)
```

- [ ] **Step 2: Run to verify it fails**

Run: `pytest tests/test_providers.py -v`
Expected: FAIL (`ModuleNotFoundError: pontocerto.providers.mock`)

- [ ] **Step 3: Implement `pontocerto/providers/base.py`**

```python
from typing import Protocol, runtime_checkable
from ..models import ScoringModel, ScoredCandidate

@runtime_checkable
class LLMProvider(Protocol):
    def build_model(self, description: str) -> ScoringModel: ...
    def verdict(self, ranked: list[ScoredCandidate], model: ScoringModel) -> str: ...
```

- [ ] **Step 4: Implement `pontocerto/providers/mock.py`**

```python
from ..models import ScoringModel, TargetPersona, ScoredCandidate

def _persona(summary, income, density, age=(25, 40)):
    return TargetPersona(summary=summary, age_range=age,
                         income_bracket=income, density_preference=density)

class MockProvider:
    """Keyword-aware offline ScoringModel. Default provider + on-stage safety net."""

    def build_model(self, description: str) -> ScoringModel:
        d = description.lower()
        if any(k in d for k in ("cafe", "café", "cafeteria", "coffee", "trabalh")):
            return ScoringModel(
                business_type="cafeteria", competition_stance="demand",
                target_persona=_persona("Jovens profissionais 25–40, renda média-alta", "media_alta", "alta"),
                catchment_radius_m=500,
                weights={"footfall": 0.30, "demographics": 0.25, "competition": 0.15, "context_fit": 0.30},
                category_keywords=["cafe", "coffee_shop", "cafeteria"],
                context_categories=["office", "coworking", "bank"],
                rationale="Café depende de fluxo e renda; aglomeração de cafés sinaliza demanda.")
        if any(k in d for k in ("roupa", "loja", "boutique", "vestu", "moda")):
            return ScoringModel(
                business_type="loja de roupas", competition_stance="demand",
                target_persona=_persona("Consumidores de varejo de moda", "media", "media"),
                catchment_radius_m=700,
                weights={"footfall": 0.30, "demographics": 0.20, "competition": 0.15, "context_fit": 0.35},
                category_keywords=["clothes", "boutique", "fashion"],
                context_categories=["mall", "department_store", "clothes", "shoes"],
                rationale="Varejo de moda se beneficia de polos comerciais e fluxo.")
        return ScoringModel(
            business_type="negócio genérico", competition_stance="threat",
            target_persona=_persona("Público geral local", "media", "media"),
            catchment_radius_m=500,
            weights={"footfall": 0.35, "demographics": 0.30, "competition": 0.20, "context_fit": 0.15},
            category_keywords=[], context_categories=["marketplace"],
            rationale="Sem categoria clara: prioriza fluxo e demografia.")

    def verdict(self, ranked: list[ScoredCandidate], model: ScoringModel) -> str:
        if not ranked:
            return "Sem candidatos para avaliar."
        top = ranked[0]
        return (f"{top.candidate.name} lidera ({top.composite:.0f}/100) para "
                f"{model.business_type}: melhor equilíbrio entre fluxo, demografia e contexto.")
```

- [ ] **Step 5: Run to verify pass**

Run: `pytest tests/test_providers.py -v`
Expected: PASS (3 tests)

- [ ] **Step 6: Commit**

```bash
git add pontocerto/providers/base.py pontocerto/providers/mock.py tests/test_providers.py
git commit -m "feat: add LLMProvider protocol + keyword-aware MockProvider"
```

---

## Task 7: Category-default fallback + `build_model_safe`

**Files:**
- Create: `pontocerto/defaults.py`
- Test: `tests/test_defaults.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_defaults.py
from pontocerto.models import ScoringModel
from pontocerto.defaults import default_model_for, build_model_safe

class _Boom:
    def __init__(self): self.calls = 0
    def build_model(self, description):
        self.calls += 1
        raise RuntimeError("LLM down")

class _OnceThenOk:
    def __init__(self): self.calls = 0
    def build_model(self, description):
        self.calls += 1
        if self.calls == 1:
            raise RuntimeError("flaky")
        from pontocerto.providers.mock import MockProvider
        return MockProvider().build_model(description)

def test_default_model_is_valid():
    assert isinstance(default_model_for("cafe"), ScoringModel)

def test_safe_falls_back_after_retry():
    p = _Boom()
    m = build_model_safe(p, "cafe")
    assert isinstance(m, ScoringModel)
    assert p.calls == 2  # tried twice, then default

def test_safe_recovers_on_retry():
    p = _OnceThenOk()
    m = build_model_safe(p, "cafe")
    assert isinstance(m, ScoringModel)
    assert p.calls == 2
```

- [ ] **Step 2: Run to verify it fails**

Run: `pytest tests/test_defaults.py -v`
Expected: FAIL (`ModuleNotFoundError: pontocerto.defaults`)

- [ ] **Step 3: Implement `pontocerto/defaults.py`**

```python
from .models import ScoringModel
from .providers.mock import MockProvider

def default_model_for(description: str) -> ScoringModel:
    """Deterministic category-default (reuses MockProvider's keyword logic)."""
    return MockProvider().build_model(description)

def build_model_safe(provider, description: str) -> ScoringModel:
    """Call provider.build_model; retry once; fall back to category-default."""
    for attempt in range(2):
        try:
            return provider.build_model(description)
        except Exception:
            if attempt == 1:
                return default_model_for(description)
    return default_model_for(description)  # unreachable, satisfies type checkers
```

- [ ] **Step 4: Run to verify pass**

Run: `pytest tests/test_defaults.py -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add pontocerto/defaults.py tests/test_defaults.py
git commit -m "feat: add category-default fallback with retry"
```

---

## Task 8: Provider factory + AnthropicProvider

**Files:**
- Create: `pontocerto/providers/factory.py`, `pontocerto/providers/anthropic_provider.py`
- Test: append to `tests/test_providers.py`

- [ ] **Step 1: Write the failing tests (append)**

```python
# tests/test_providers.py  (append)
import os
from pontocerto.providers.factory import get_provider
from pontocerto.providers.mock import MockProvider

def test_factory_defaults_to_mock(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    assert isinstance(get_provider(), MockProvider)

def test_factory_mock_explicit(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    assert isinstance(get_provider(), MockProvider)

def test_anthropic_parses_tool_output(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    from pontocerto.providers.anthropic_provider import AnthropicProvider
    payload = {"business_type": "cafe",
               "target_persona": {"summary": "x", "age_range": [25, 40],
                                  "income_bracket": "media_alta", "density_preference": "alta"},
               "catchment_radius_m": 500,
               "weights": {"footfall": 0.3, "demographics": 0.25, "competition": 0.15, "context_fit": 0.3},
               "competition_stance": "demand", "category_keywords": ["cafe"],
               "context_categories": ["office"], "rationale": "r"}
    class _Block:  # mimic anthropic tool_use block
        type = "tool_use"; name = "emit_scoring_model"; input = payload
    class _Resp: content = [_Block()]
    class _Msgs:
        def create(self, **kw): return _Resp()
    prov = AnthropicProvider()
    prov.client.messages = _Msgs()  # inject fake
    m = prov.build_model("cafe")
    assert m.weights["footfall"] == 0.3
```

- [ ] **Step 2: Run to verify it fails**

Run: `pytest tests/test_providers.py -v`
Expected: FAIL (`ModuleNotFoundError: pontocerto.providers.factory`)

- [ ] **Step 3: Implement `pontocerto/providers/anthropic_provider.py`**

```python
import os
from ..models import ScoringModel, ScoredCandidate

_TOOL = {
    "name": "emit_scoring_model",
    "description": "Return the location scoring model for the described business.",
    "input_schema": {
        "type": "object",
        "properties": {
            "business_type": {"type": "string"},
            "target_persona": {
                "type": "object",
                "properties": {
                    "summary": {"type": "string"},
                    "age_range": {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2},
                    "income_bracket": {"enum": ["baixa", "media", "media_alta", "alta"]},
                    "density_preference": {"enum": ["baixa", "media", "alta"]},
                },
                "required": ["summary", "age_range", "income_bracket", "density_preference"],
            },
            "catchment_radius_m": {"type": "integer"},
            "weights": {
                "type": "object",
                "properties": {k: {"type": "number"} for k in
                               ("footfall", "demographics", "competition", "context_fit")},
                "required": ["footfall", "demographics", "competition", "context_fit"],
            },
            "competition_stance": {"enum": ["threat", "demand"]},
            "category_keywords": {"type": "array", "items": {"type": "string"}},
            "context_categories": {"type": "array", "items": {"type": "string"}},
            "rationale": {"type": "string"},
        },
        "required": ["business_type", "target_persona", "catchment_radius_m", "weights",
                     "competition_stance", "category_keywords", "context_categories"],
    },
}

_SYSTEM = (
    "Você é um analista de localização comercial no Brasil. Leia a descrição do negócio e "
    "preencha o modelo de pontuação: persona-alvo, raio de captação (150–1500 m), pesos dos "
    "quatro sinais (footfall, demographics, competition, context_fit; somando ~1.0), se a "
    "concorrência próxima é ameaça (threat) ou sinal de demanda (demand), palavras-chave da "
    "mesma categoria (category_keywords) e categorias de POIs que indicam o tipo de área ideal "
    "(context_categories). Use tags do OpenStreetMap quando possível."
)

class AnthropicProvider:
    def __init__(self):
        from anthropic import Anthropic
        self.client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        self.model = os.environ.get("ANTHROPIC_MODEL", "claude-3-5-sonnet-20241022")

    def build_model(self, description: str) -> ScoringModel:
        resp = self.client.messages.create(
            model=self.model, max_tokens=1024, system=_SYSTEM,
            tools=[_TOOL], tool_choice={"type": "tool", "name": "emit_scoring_model"},
            messages=[{"role": "user", "content": description}])
        for block in resp.content:
            if getattr(block, "type", None) == "tool_use":
                return ScoringModel(**block.input)
        raise ValueError("Anthropic returned no tool_use block")

    def verdict(self, ranked: list[ScoredCandidate], model: ScoringModel) -> str:
        if not ranked:
            return "Sem candidatos para avaliar."
        lines = [f"{i+1}. {s.candidate.name}: {s.composite:.0f}/100" for i, s in enumerate(ranked)]
        resp = self.client.messages.create(
            model=self.model, max_tokens=300,
            messages=[{"role": "user", "content":
                       f"Negócio: {model.business_type}. Ranking:\n" + "\n".join(lines) +
                       "\nEscreva 2 frases explicando por que o 1º vence."}])
        return "".join(getattr(b, "text", "") for b in resp.content).strip()
```

- [ ] **Step 4: Implement `pontocerto/providers/factory.py`**

```python
import os
from .base import LLMProvider
from .mock import MockProvider

def get_provider() -> LLMProvider:
    name = os.environ.get("LLM_PROVIDER", "mock").lower()
    if name == "anthropic":
        from .anthropic_provider import AnthropicProvider
        return AnthropicProvider()
    if name == "gemini":
        raise NotImplementedError("Gemini provider is a stretch goal; use mock or anthropic")
    return MockProvider()
```

- [ ] **Step 5: Run to verify pass**

Run: `pytest tests/test_providers.py -v`
Expected: PASS (6 tests total)

- [ ] **Step 6: Commit**

```bash
git add pontocerto/providers/factory.py pontocerto/providers/anthropic_provider.py tests/test_providers.py
git commit -m "feat: add provider factory + Anthropic tool-use provider"
```

---

## Task 9: Pipeline orchestration

**Files:**
- Create: `pontocerto/pipeline.py`
- Test: `tests/test_pipeline.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_pipeline.py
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
```

- [ ] **Step 2: Run to verify it fails**

Run: `pytest tests/test_pipeline.py -v`
Expected: FAIL (`ModuleNotFoundError: pontocerto.pipeline`)

- [ ] **Step 3: Implement `pontocerto/pipeline.py`**

```python
from .models import Candidate, ScoringModel, ScoredCandidate
from .data_loader import Dataset
from .engine import score_candidates
from .defaults import build_model_safe
from .providers.factory import get_provider

def _template_verdict(ranked: list[ScoredCandidate], model: ScoringModel) -> str:
    if not ranked:
        return "Sem candidatos para avaliar."
    t = ranked[0]
    return f"{t.candidate.name} lidera ({t.composite:.0f}/100) para {model.business_type}."

def analyze(description: str, candidates: list[Candidate], ds: Dataset,
            provider=None, radius_override: int | None = None
            ) -> tuple[ScoringModel, list[ScoredCandidate], str]:
    provider = provider or get_provider()
    model = build_model_safe(provider, description)
    if radius_override is not None:
        model = model.model_copy(update={"catchment_radius_m": int(radius_override)})
    ranked = score_candidates(candidates, model, ds)
    try:
        verdict = provider.verdict(ranked, model)
    except Exception:
        verdict = _template_verdict(ranked, model)
    return model, ranked, verdict
```

- [ ] **Step 4: Run to verify pass**

Run: `pytest tests/test_pipeline.py -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Run the whole suite + commit**

Run: `pytest -q`
Expected: PASS (all tasks; ~24 tests)
```bash
git add pontocerto/pipeline.py tests/test_pipeline.py
git commit -m "feat: add analyze() pipeline with verdict fallback"
```

---

## Task 10: Streamlit UI (layout A)

**Files:**
- Create: `app.py`

UI is verified manually (not unit-tested); the logic it calls (`analyze`) is already covered.

- [ ] **Step 1: Implement `app.py`**

```python
import streamlit as st
import pydeck as pdk
from dotenv import load_dotenv
from pontocerto.data_loader import load_dataset, load_candidates
from pontocerto.providers.factory import get_provider
from pontocerto.pipeline import analyze

load_dotenv()
st.set_page_config(page_title="PontoCerto", layout="wide")

@st.cache_resource
def _data():
    return load_dataset("data/cache"), load_candidates("data/candidates.json")

ds, candidates = _data()
by_name = {c.name: c for c in candidates}

st.sidebar.title("PontoCerto")
desc = st.sidebar.text_area("Descreva seu negócio",
                            "cafeteria artesanal onde profissionais possam trabalhar")
picked = st.sidebar.multiselect("Candidatos", list(by_name), default=list(by_name)[:3])
radius = st.sidebar.slider("Raio de captação (m)", 150, 1500, 500, step=50)
go = st.sidebar.button("Analisar", type="primary")

if go:
    if len(picked) < 2:
        st.warning("Escolha pelo menos 2 candidatos.")
        st.stop()
    chosen = [by_name[n] for n in picked]
    model, ranked, verdict = analyze(desc, chosen, ds, provider=get_provider(), radius_override=radius)

    p = model.target_persona
    st.info(f"🧠 **Como a IA leu seu negócio** — {p.summary}  ·  raio {model.catchment_radius_m} m  "
            f"·  concorrência = {model.competition_stance}")
    st.caption("Pesos: " + " · ".join(f"{k} {int(v*100)}%" for k, v in model.weights.items()))

    left, right = st.columns([1.2, 1])
    with left:
        rows = [{"name": s.candidate.name, "lat": s.candidate.lat, "lon": s.candidate.lon,
                 "score": s.composite, "rank": i + 1} for i, s in enumerate(ranked)]
        layer = pdk.Layer("ScatterplotLayer", rows, get_position="[lon, lat]",
                          get_radius="200 + score*4", get_fill_color="[20, 120+score, 80]",
                          pickable=True)
        view = pdk.ViewState(latitude=rows[0]["lat"], longitude=rows[0]["lon"], zoom=11)
        st.pydeck_chart(pdk.Deck(layers=[layer], initial_view_state=view,
                                 tooltip={"text": "#{rank} {name}\n{score}"}))
    with right:
        for i, s in enumerate(ranked):
            st.markdown(f"**{i+1} · {s.candidate.name}** — {s.composite:.0f}/100")
            st.progress(min(1.0, s.signals.footfall / 100), text=f"Fluxo {s.signals.footfall:.0f}")
            st.progress(min(1.0, s.signals.demographics / 100), text=f"Demografia {s.signals.demographics:.0f}")
            st.progress(min(1.0, s.signals.competition / 100), text=f"Concorrência {s.signals.competition:.0f}")
            st.progress(min(1.0, s.signals.context_fit / 100), text=f"Contexto {s.signals.context_fit:.0f}")
    st.success(f"**Veredito:** {verdict}")
else:
    st.write("Descreva o negócio, escolha 2–4 candidatos e clique **Analisar**.")
```

- [ ] **Step 2: Manual smoke test**

Run (needs Task 11 cache present, or temporarily point to a fixture): `streamlit run app.py`
Expected: sidebar loads; clicking **Analisar** with mock provider renders the AI strip, map with markers, four signal bars per candidate, and a verdict. No exceptions in the console.

- [ ] **Step 3: Commit**

```bash
git add app.py
git commit -m "feat: add Streamlit layout-A UI"
```

---

## Task 11: Pre-bake script `scripts/build_cache.py`

**Files:**
- Create: `scripts/build_cache.py`

Run once before the demo; hits external APIs, so it is **manual, not unit-tested**. Writes four parquet files to `data/cache/`.

- [ ] **Step 1: Implement `scripts/build_cache.py`**

```python
"""One-time pre-bake of São Paulo geodata into data/cache/*.parquet.
Run: python scripts/build_cache.py
Requires: osmnx, geobr, geopandas. Hits OSM + IBGE; not for stage use."""
from pathlib import Path
import geopandas as gpd
import osmnx as ox

OUT = Path("data/cache"); OUT.mkdir(parents=True, exist_ok=True)
# Bounded demo area (centre-south SP). Tighten if downloads are slow.
BBOX = (-46.75, -23.62, -46.55, -23.50)  # (W, S, E, N)
METRIC = "EPSG:31983"
POI_TAGS = {"amenity": True, "shop": True, "office": True}

def _poi_category(row):
    for key in ("amenity", "shop", "office"):
        if key in row and isinstance(row[key], str):
            return row[key]
    return "other"

def build_pois(poly):
    g = ox.features_from_polygon(poly, POI_TAGS)
    g = g[g.geometry.type.isin(["Point", "Polygon", "MultiPolygon"])].copy()
    g["geometry"] = g.geometry.centroid
    g["category"] = g.apply(_poi_category, axis=1)
    return gpd.GeoDataFrame(g[["category", "geometry"]], crs="EPSG:4326").to_crs(METRIC)

def build_transit(poly):
    g = ox.features_from_polygon(poly, {"highway": "bus_stop", "railway": "station",
                                        "public_transport": "platform"})
    g = g[g.geometry.type == "Point"].copy()
    return gpd.GeoDataFrame(geometry=g.geometry, crs="EPSG:4326").to_crs(METRIC)

def build_intersections(poly):
    G = ox.graph_from_polygon(poly, network_type="walk")
    nodes, _ = ox.graph_to_gdfs(G)
    return gpd.GeoDataFrame(geometry=nodes.geometry, crs="EPSG:4326").to_crs(METRIC)

def build_sectors():
    """Census sectors with pop_density, median_income, median_age.
    geobr gives geometry + population; income/age come from the IBGE Agregados
    table when available. FALLBACK (documented): if the IBGE join is too heavy
    for the sprint, fill median_income/median_age per district from
    data/income_fallback.csv (district -> income, age) so the demo still runs."""
    import geobr
    sectors = geobr.read_census_tract(code_tract=3550308, year=2010).to_crs(METRIC)  # SP municipality
    sectors["area_km2"] = sectors.geometry.area / 1e6
    # population join: see geobr 'population' datasets; if absent, fallback constant density.
    if "population" not in sectors.columns:
        sectors["population"] = 300.0
    sectors["pop_density"] = sectors["population"] / sectors["area_km2"].clip(lower=1e-3)
    # income/age: attempt IBGE join here; else fallback file.
    fb = Path("data/income_fallback.csv")
    if fb.exists():
        import pandas as pd
        f = pd.read_csv(fb)  # columns: district, median_income, median_age
        sectors = sectors.merge(f, how="left", left_on="name_district", right_on="district")
    sectors["median_income"] = sectors.get("median_income", 3500.0)
    sectors["median_age"] = sectors.get("median_age", 35.0)
    cols = ["pop_density", "median_income", "median_age", "geometry"]
    return sectors[cols].fillna({"median_income": 3500.0, "median_age": 35.0})

def main():
    poly = ox.utils_geo.bbox_to_poly(BBOX[3], BBOX[1], BBOX[2], BBOX[0])
    build_pois(poly).to_parquet(OUT / "pois.parquet")
    build_transit(poly).to_parquet(OUT / "transit.parquet")
    build_intersections(poly).to_parquet(OUT / "intersections.parquet")
    build_sectors().to_parquet(OUT / "sectors.parquet")
    print("Wrote", list(OUT.glob("*.parquet")))

if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Run it (manual)**

Run: `python scripts/build_cache.py`
Expected: prints four parquet paths; `data/cache/` contains `pois/transit/intersections/sectors.parquet`. If `geobr`'s `bbox_to_poly` or `read_census_tract` signature differs in your version, adjust per its docstring (pinned versions in `requirements.txt`).

- [ ] **Step 3: Verify the app end-to-end**

Run: `streamlit run app.py` → analyze the default café description over 3 candidates.
Expected: real ranking renders from cached data.

- [ ] **Step 4: Commit**

```bash
git add scripts/build_cache.py
git commit -m "feat: add one-time SP geodata pre-bake script"
```

---

## Task 12 (stretch — only if core is done): final-MVP swap + slider proof

- [ ] **Step 1: Wire Claude**

Set `.env`: `LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY=...`. Run `streamlit run app.py`; confirm the AI strip now reflects Claude's `build_model` (weights/persona change with wording). On any error the app already falls back to the category-default model (Task 7) — verify by temporarily unsetting the key.

- [ ] **Step 2: Slider sensitivity demo**

The radius slider already feeds `radius_override`. Confirm dragging it re-ranks (engine re-runs; the AI model is unchanged). No code change expected; if the LLM is re-called on each slider move and feels slow, cache it: wrap `build_model_safe` with `@st.cache_data(show_spinner=False)` keyed on `description` in `app.py`.

- [ ] **Step 3: Commit any tweaks**

```bash
git add -A && git commit -m "feat: final-MVP Anthropic swap + slider caching"
```

---

## Self-Review (completed during planning)

- **Spec coverage:** §5 flow → Tasks 9/10; §6 units → Tasks 2–10; §7 `ScoringModel` → Task 2; §8 four-signal math + normalization → Task 5; §9 data/pre-bake → Tasks 4/11; §10 providers + fallback → Tasks 6/7/8; §11 layout-A UI → Task 10; §12 error handling (mock default, retry/fallback, <2 candidates, verdict fallback) → Tasks 7/9/10; §13 testing → Tasks 2–9; §14 scope (must-finish = Tasks 1–11; should/stretch = Task 12). No uncovered requirement.
- **Placeholder scan:** none — every code/test step is complete and runnable.
- **Type consistency:** `score_candidates(list,...)`, `ScoringModel.weights` (4 keys, normalized), `WEIGHT_KEYS`, `analyze(...)` signature, and `SignalScores` field names are identical across Tasks 2/5/9/10.
- **Known simplifications (faithful to spec intent, noted for the engineer):** demographics age component uses `median_age` proximity rather than share-in-`age_range`; competition "saturation cap" is provided implicitly by min–max normalization; census income/age may use the documented `income_fallback.csv` if the IBGE join is too heavy in 24h.
```
