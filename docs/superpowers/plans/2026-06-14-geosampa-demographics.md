# Geosampa Demographics Upgrade Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the constant-fallback `sectors.parquet` build with 2022 Geosampa census data, making the demographics scoring signal actually differentiate between candidates instead of returning the same value for everyone.

**Architecture:** Extract the IPVS→income mapping into `pontocerto/demographics.py` (testable, no data needed). Rewrite `build_sectors()` in `scripts/build_cache.py` to read `densidade_demografica.shp` (with geobr fallback if absent), producing the same `pop_density / median_income / median_age / geometry` schema. No other module changes.

**Tech Stack:** Python, geopandas/pyogrio, pytest. Source spec: `docs/superpowers/specs/2026-06-14-geosampa-demographics-design.md`.

---

## File structure

```
pontocerto/demographics.py          NEW — IPVS_TO_INCOME_BRL + ipvs_income() helper
tests/test_demographics.py          NEW — tests for the mapping (no data needed)
scripts/build_cache.py              MODIFY — new DENSITY_SHP constant, rewrite build_sectors()
data/geosampa_raw/                  COPY — density shapefile sidecars into worktree
data/cache/sectors.parquet          REGENERATED — real 2022 data replaces constant fallback
```

**Canonical signatures:**
- `IPVS_TO_INCOME_BRL: dict[int, float]` — keys 1–6, values decreasing
- `ipvs_income(code: float | int | None) -> float` — maps a code to BRL; NaN/unknown → 2500.0

---

## Task 1: `pontocerto/demographics.py` + tests (TDD, no data needed)

**Files:**
- Create: `pontocerto/demographics.py`
- Create: `tests/test_demographics.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_demographics.py
import math
from pontocerto.demographics import IPVS_TO_INCOME_BRL, ipvs_income

def test_mapping_covers_all_six_groups():
    assert set(IPVS_TO_INCOME_BRL.keys()) == {1, 2, 3, 4, 5, 6}

def test_values_are_positive():
    assert all(v > 0 for v in IPVS_TO_INCOME_BRL.values())

def test_values_decrease_as_vulnerability_increases():
    # IPVS 1 = lowest vulnerability = highest income
    incomes = [IPVS_TO_INCOME_BRL[k] for k in sorted(IPVS_TO_INCOME_BRL)]
    assert incomes == sorted(incomes, reverse=True)

def test_ipvs_income_maps_known_code():
    assert ipvs_income(1) == 7000.0
    assert ipvs_income(6) == 700.0

def test_ipvs_income_float_code():
    # shapefile stores cd_indice_ as float
    assert ipvs_income(3.0) == 2500.0

def test_ipvs_income_nan_returns_fallback():
    assert ipvs_income(float("nan")) == 2500.0

def test_ipvs_income_none_returns_fallback():
    assert ipvs_income(None) == 2500.0

def test_ipvs_income_unknown_code_returns_fallback():
    assert ipvs_income(99) == 2500.0
```

- [ ] **Step 2: Run to confirm fails**

```bash
cd /home/marco_note/tmp/Lastro/.worktrees/pontocerto
uv run pytest tests/test_demographics.py -v
```
Expected: FAIL `ModuleNotFoundError: pontocerto.demographics`

- [ ] **Step 3: Implement `pontocerto/demographics.py`**

```python
"""IPVS (Índice Paulista de Vulnerabilidade Social) → income mapping.

Used by build_cache.py to convert per-sector vulnerability group codes from
densidade_demografica.shp (Geosampa/SMUL 2022) into estimated median monthly
household income (BRL). Group names sourced from ipvs_msp.csv (SEADE 2022).
Income estimates are approximate SEADE/IBGE SP reference brackets, suitable
for relative location scoring — not precise household income measurements.
"""
from __future__ import annotations
import math

# IPVS group code → estimated median household income (BRL/month)
# Key: cd_indice_ integer (1 = lowest vulnerability / highest income)
IPVS_TO_INCOME_BRL: dict[int, float] = {
    1: 7000.0,   # Baixíssima Vulnerabilidade
    2: 4500.0,   # Muito Baixa Vulnerabilidade
    3: 2500.0,   # Baixa Vulnerabilidade
    4: 1700.0,   # Média Vulnerabilidade
    5: 1100.0,   # Alta Vulnerabilidade
    6:  700.0,   # Muito Alta Vulnerabilidade
}

_FALLBACK_INCOME = 2500.0  # IPVS group 3 (Baixa Vulnerabilidade) — SP median


def ipvs_income(code: float | int | None) -> float:
    """Map a cd_indice_ code to median income BRL/month.

    Handles float codes (shapefile stores as float), NaN, None, and unknown
    values by returning the fallback (SP median income for IPVS group 3).
    """
    if code is None:
        return _FALLBACK_INCOME
    try:
        if math.isnan(float(code)):
            return _FALLBACK_INCOME
        return IPVS_TO_INCOME_BRL.get(int(code), _FALLBACK_INCOME)
    except (TypeError, ValueError):
        return _FALLBACK_INCOME
```

- [ ] **Step 4: Run to confirm pass**

```bash
uv run pytest tests/test_demographics.py -v
```
Expected: PASS (8 tests)

Full suite:
```bash
uv run pytest tests/ -q
```
Expected: 59 tests pass (51 existing + 8 new)

- [ ] **Step 5: Commit**

```bash
git add pontocerto/demographics.py tests/test_demographics.py
git commit -m "feat: add IPVS-to-income mapping module (pontocerto/demographics.py)"
```

---

## Task 2: Rewrite `build_sectors()` in `scripts/build_cache.py`

**Files:**
- Modify: `scripts/build_cache.py`

- [ ] **Step 1: Read the current file**

Read `scripts/build_cache.py` to confirm the exact current content before editing.
The existing `build_sectors()` is on lines 92–112. It will be replaced entirely.
`ZONING_SHP` on line 34 shows the pattern for new shapefile constants.

- [ ] **Step 2: Add the `DENSITY_SHP` constant**

After line 34 (`ZONING_SHP = GEOSAMPA_RAW / "perimetro_zona_lei_18177_24.shp"`), add:

```python
DENSITY_SHP = GEOSAMPA_RAW / "densidade_demografica.shp"
```

- [ ] **Step 3: Replace `build_sectors()` entirely**

Replace the entire `build_sectors()` function (lines 92–112) with:

```python
def build_sectors(poly=None):
    """Census sectors with pop_density, median_income, median_age.

    Primary source: Geosampa densidade_demografica.shp (SMUL/PMSP, 2022).
      - pop_density  = qt_habitan × 100  (hab/ha → hab/km²)
      - median_income = IPVS cd_indice_ mapped via pontocerto.demographics
      - median_age   = 35.0 (no age data in source; kept as constant)

    Fallback: geobr census 2010 + constant income/age (original behaviour),
    used when the shapefile is absent so build_cache still works without it.
    """
    from pontocerto.demographics import ipvs_income
    if not DENSITY_SHP.exists():
        print(f"Density shapefile not found at {DENSITY_SHP}, falling back to geobr.")
        return _build_sectors_geobr()

    from pyogrio import read_dataframe
    import pyproj
    # Convert WGS84 bbox to EPSG:31983 for pyogrio bbox filter
    transformer = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:31983", always_xy=True)
    if poly is not None:
        minx, miny = transformer.transform(poly.bounds[0], poly.bounds[1])
        maxx, maxy = transformer.transform(poly.bounds[2], poly.bounds[3])
        bbox = (minx, miny, maxx, maxy)
    else:
        bbox = None

    gdf = read_dataframe(
        str(DENSITY_SHP),
        columns=["qt_habitan", "cd_indice_"],
        bbox=bbox,
    )
    gdf["pop_density"] = gdf["qt_habitan"].fillna(0.0) * 100.0  # hab/ha → hab/km²
    gdf["median_income"] = gdf["cd_indice_"].apply(ipvs_income)
    gdf["median_age"] = 35.0
    return gdf[["pop_density", "median_income", "median_age", "geometry"]].copy()


def _build_sectors_geobr():
    """Fallback: geobr 2010 census sectors with constant income/age."""
    import geobr
    sectors = geobr.read_census_tract(code_tract=3550308, year=2010).to_crs(METRIC)
    sectors["area_km2"] = sectors.geometry.area / 1e6
    if "population" not in sectors.columns:
        sectors["population"] = 300.0
    sectors["pop_density"] = sectors["population"] / sectors["area_km2"].clip(lower=1e-3)
    from pathlib import Path as _Path
    fb = _Path("data/income_fallback.csv")
    if fb.exists():
        import pandas as pd
        f = pd.read_csv(fb)
        sectors = sectors.merge(f, how="left", left_on="name_district", right_on="district")
    sectors["median_income"] = sectors.get("median_income", 3500.0)
    sectors["median_age"] = sectors.get("median_age", 35.0)
    cols = ["pop_density", "median_income", "median_age", "geometry"]
    return sectors[cols].fillna({"median_income": 3500.0, "median_age": 35.0})
```

- [ ] **Step 4: Update `main()` to pass `poly` to `build_sectors()`**

In `main()`, find the line:
```python
    build_sectors().to_parquet(OUT / "sectors.parquet")
```
Replace with:
```python
    build_sectors(poly).to_parquet(OUT / "sectors.parquet")
```

- [ ] **Step 5: Update the docstring at the top of `build_cache.py`**

In the module docstring (lines 6–14), replace the `IBGE Census 2010` line and the "Noted future" section with:

```
Data sources used:
  - OpenStreetMap (via osmnx): POIs, transit, street network
  - Geosampa densidade_demografica.shp (PMSP/SMUL, 2022): census sectors
    with real population density (qt_habitan) and IPVS vulnerability index
    (cd_indice_) used as income proxy via pontocerto.demographics
  - IBGE Census 2010 via geobr: fallback if Geosampa shapefile is absent

Noted future free sources (not yet integrated):
  - CNPJ Register (dados.rfb.gov.br/CNPJ): all formal businesses geocoded by zip (heavy ETL)
  - RAIS (Ministry of Labor): formal employment density by sector/area (heavy ETL)
  - SPTrans GTFS (sptrans.com.br/desenvolvedores): complete bus network
```

- [ ] **Step 6: Syntax check**

```bash
python -c "import ast; ast.parse(open('scripts/build_cache.py').read()); print('Syntax OK')"
```
Expected: `Syntax OK`

- [ ] **Step 7: Run full test suite**

```bash
uv run pytest tests/ -q
```
Expected: 59 tests pass (no existing test touches `build_sectors()` directly — it uses synthetic fixtures).

- [ ] **Step 8: Commit**

```bash
git add scripts/build_cache.py
git commit -m "feat: replace build_sectors() with Geosampa 2022 density + IPVS income mapping"
```

---

## Task 3: Copy data, rebuild sectors, verify, smoke test

No code changes — data pipeline execution and verification.

- [ ] **Step 1: Copy density shapefile sidecars into the worktree**

```bash
mkdir -p data/geosampa_raw
cp /home/marco_note/tmp/Lastro/data/geosampa_raw/densidade_demografica.* data/geosampa_raw/
ls -lh data/geosampa_raw/
```
Expected: `densidade_demografica.shp`, `.dbf`, `.prj`, `.shx` all present.

- [ ] **Step 2: Build only the sectors parquet (no network needed)**

```bash
uv run python -c "
import sys; sys.path.insert(0, '.')
from pathlib import Path
from scripts.build_cache import build_sectors, BBOX
import osmnx as ox
OUT = Path('data/cache'); OUT.mkdir(parents=True, exist_ok=True)
poly = ox.utils_geo.bbox_to_poly(BBOX[3], BBOX[1], BBOX[2], BBOX[0])
gdf = build_sectors(poly)
print('rows:', len(gdf))
print('pop_density range: min=%.0f max=%.0f mean=%.0f' % (
    gdf.pop_density.min(), gdf.pop_density.max(), gdf.pop_density.mean()))
print('median_income values (unique sample):',
    sorted(gdf.median_income.unique().tolist())[:10])
gdf.to_parquet(OUT / 'sectors.parquet')
print('Written sectors.parquet')
" 2>&1 | grep -v "Warning\|warn\|Future"
```
Expected output must show:
- Multiple distinct `median_income` values (not a single constant)
- `pop_density` range with realistic max (high-density SP areas reach 30 000+)

- [ ] **Step 3: Verify differentiation between candidates**

```bash
uv run python -c "
from pontocerto.data_loader import load_dataset, load_candidates
from pontocerto.geo import make_point_metric, sector_weighted_attrs

ds = load_dataset('data/cache')
cands = load_candidates('data/candidates.json')
print('Candidate demographics (income should now differ by location):')
for c in cands:
    pt = make_point_metric(c.lat, c.lon)
    attrs = sector_weighted_attrs(ds.sectors, pt, 500, ['pop_density','median_income'])
    if attrs:
        print(f'  {c.name:<25} income=R\${attrs[\"median_income\"]:,.0f}  '
              f'density={attrs[\"pop_density\"]:,.0f} hab/km²')
    else:
        print(f'  {c.name:<25} (no sector data at this point)')
" 2>&1 | grep -v "Warning\|warn"
```
Expected: different income values per candidate — Jardins/Faria Lima should be markedly
higher than areas with higher vulnerability. Any candidate showing R$3,500 uniformly
means the fallback ran (shapefile not found).

- [ ] **Step 4: Run final full test suite**

```bash
uv run pytest tests/ -q
```
Expected: 59/59 pass.

- [ ] **Step 5: Commit**

```bash
git add data/cache/sectors.parquet  # the regenerated file is gitignored — skip if so
git commit -m "chore: rebuild sectors.parquet with 2022 Geosampa density + IPVS income"
```

Note: `data/cache/` is gitignored (by design). This commit may be empty if git skips the parquet. That's fine — the important commits are in Tasks 1 and 2.

---

## Self-review (completed during planning)

- **Spec §2 (solution):** ✅ `build_sectors()` replaced, same output schema, fallback retained
- **Spec §3 (non-goals):** ✅ no UI changes, no model changes, no engine changes, CSV not loaded at runtime
- **Spec §5 (IPVS table):** ✅ all 6 entries in `IPVS_TO_INCOME_BRL`, NaN fallback = 2500.0
- **Spec §6 (output schema):** ✅ `pop_density = qt_habitan × 100`, same three columns
- **Spec §7 (fallback):** ✅ `_build_sectors_geobr()` extracted and called when shapefile absent
- **Spec §8 (testing):** ✅ `tests/test_demographics.py` covers all 6 keys, monotonicity, NaN, None, unknown
- **Placeholder scan:** no TBD/TODO in plan — all code blocks are complete and runnable
- **Type consistency:** `ipvs_income(code: float | int | None) -> float` used consistently in both demographics.py and build_cache.py
