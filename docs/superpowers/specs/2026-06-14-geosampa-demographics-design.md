# Geosampa Demographics Upgrade — Design Spec

**Date:** 2026-06-14
**Status:** approved for implementation planning

---

## 1. Problem

The demographics scoring signal in PontoCerto is currently **non-functional in practice**:
- `median_income` is always R$3,500 (constant fallback — the IBGE join never ran)
- `pop_density` is derived from 2010 geobr data with a population fallback constant of 300

Because `median_income` is the same for every candidate, the income component of the
`_demographics_score()` function returns an identical value regardless of location. Two
candidates in Jardins (high income) and Itaquera (low income) score identically on
demographics. The signal is broken.

## 2. Solution

Replace `build_sectors()` in `scripts/build_cache.py` to read **`densidade_demografica.shp`**
(Geosampa / SMUL, 2022 census), which provides:
- **Real 2022 population density** per census sector (`qt_habitan`, hab/ha)
- **IPVS vulnerability index** per census sector (`cd_indice_`, 1–6 integer), a SEADE/IBGE
  socioeconomic classification usable as an income proxy

The output `sectors.parquet` schema stays **identical** — `pop_density`, `median_income`,
`median_age`, `geometry` — so zero changes are required in the engine, model, or tests.

## 3. Non-Goals

- No UI changes (the zoning badge pattern is not repeated here)
- No changes to `ScoringModel`, engine, or any module other than `build_cache.py`
- `median_age` remains a constant (35.0) — the density shapefile has no age data
- `ipvs_msp.csv` (district-level IPVS) is **not loaded at runtime** — the shapefile already
  provides per-sector IPVS codes, making the CSV redundant. The group name strings from the
  CSV are embedded in the code as documentation only.

## 4. Data sources

| File | Source | Year | Used for |
|---|---|---|---|
| `densidade_demografica.shp` | Geosampa / PMSP | 2022 | pop_density + income proxy |
| `ipvs_msp.csv` | SEADE | 2022 | group name documentation only |
| geobr 2010 sectors | IBGE | 2010 | fallback if shapefile is absent |

### Shapefile schema (relevant fields)

| Field | Type | Meaning |
|---|---|---|
| `cd_setor_c` | string | Census sector code (IBGE 2022) |
| `qt_habitan` | float | Inhabitants per hectare (real 2022 density) |
| `cd_indice_` | float | IPVS group code 1–6 (1=lowest vulnerability) |
| `geometry` | Polygon | Census sector boundary, EPSG:31983 |

## 5. IPVS → income mapping

The IPVS (Índice Paulista de Vulnerabilidade Social) classifies census sectors into 6 groups.
Income estimates are based on SEADE / IBGE SP household income reference brackets:

| `cd_indice_` | IPVS group name | `median_income` (BRL/month) |
|---|---|---|
| 1 | Baixíssima Vulnerabilidade | 7 000 |
| 2 | Muito Baixa Vulnerabilidade | 4 500 |
| 3 | Baixa Vulnerabilidade | 2 500 |
| 4 | Média Vulnerabilidade | 1 700 |
| 5 | Alta Vulnerabilidade | 1 100 |
| 6 | Muito Alta Vulnerabilidade | 700 |
| NaN / unknown | fallback | 2 500 |

These values are intentionally approximate: they serve as a relative ordering signal
for location scoring, not as precise household income measurements.

## 6. Output schema (unchanged)

```python
Dataset.sectors: GeoDataFrame with columns:
  pop_density   float  # hab/km²  (= qt_habitan × 100)
  median_income float  # BRL/month (from IPVS mapping above)
  median_age    float  # constant 35.0 (no age data in source)
  geometry      Polygon # EPSG:31983
```

The `sector_weighted_attrs()` call in `engine._raw()` already requests exactly these three
numeric columns — no engine change required.

## 7. Architecture — what changes

**Only `scripts/build_cache.py`:**
- `GEOSAMPA_DENSITY_SHP` constant pointing to `data/geosampa_raw/densidade_demografica.shp`
- `IPVS_TO_INCOME_BRL` mapping dict (the table in §5)
- `build_sectors()` rewritten to:
  1. Check if the shapefile exists; fall back to the old geobr path if not
  2. Read with pyogrio bbox filter (same `poly` used by other build functions)
  3. Compute `pop_density = qt_habitan * 100`
  4. Map `cd_indice_` → `median_income` via `IPVS_TO_INCOME_BRL`; NaN → 2500.0
  5. Set `median_age = 35.0`
  6. Return `GeoDataFrame[pop_density, median_income, median_age, geometry]`

**No other files change.**

## 8. Testing

- One new unit test in `tests/test_build_cache_helpers.py` (new file):
  - `IPVS_TO_INCOME_BRL` covers all 6 keys, values are positive and monotonically decreasing
  - NaN `cd_indice_` maps to the fallback value (2500.0)
- All 51 existing tests continue to pass unchanged (schema is identical, fixtures are synthetic)
- Manual verification: after rebuilding the cache, `Faria Lima` and `Itaquera` should have
  meaningfully different `median_income` values from `sector_weighted_attrs()`

## 9. Graceful fallback

If `data/geosampa_raw/densidade_demografica.shp` is not found, `build_sectors()` logs a
warning and runs the existing geobr path. The behaviour is identical to `build_zoning()`'s
None-safe pattern already in the codebase.

## 10. Deployment note

Before running `build_cache.py`, copy the shapefile and its sidecars into the worktree:

```bash
cp /home/marco_note/tmp/Lastro/data/geosampa_raw/densidade_demografica.* \
   /home/marco_note/tmp/Lastro/.worktrees/pontocerto/data/geosampa_raw/
```

`data/geosampa_raw/` is already gitignored.
