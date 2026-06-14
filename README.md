# 📍 PontoCerto

> **AI-powered location intelligence for Brazilian small businesses.**  
> Type one sentence about your business. Get a data-driven ranking of São Paulo neighbourhoods — with zoning compliance, micro-location scoring, and comparable rental properties.

---

## The problem

New small-business owners choose where to open mostly by gut. Real site-selection data exists, but it's enterprise-priced. **PontoCerto** brings that intelligence to first-time entrepreneurs — for free.

---

## What it does

```
"cafeteria artesanal onde profissionais possam trabalhar"
                ↓  AI interprets your business
        Persona · Weights · Catchment radius · Competition stance
                ↓  Scores 20 São Paulo neighbourhoods
        Footfall proxy · Demographics · Competition · Context fit
                ↓  Shows you
        Ranked areas  →  Drill into properties  →  Compare two areas
        Zoning verdict (LPUOS 2024)  →  Export / share
```

---

## Features

| Feature | Description |
|---|---|
| **AI scoring model** | One sentence → AI infers target customer, weights the 4 signals, explains why |
| **4-signal engine** | Footfall proxy · Demographics (IPVS 2022) · Competition stance · Context fit |
| **Zoning (LPUOS)** | Each candidate gets a zone verdict from SP's official LPUOS Lei 18.177/2024 |
| **Property drill-down** | ~6–12 synthetic listings per neighbourhood, ranked by micro-location score |
| **Comparison mode** | Pick any two areas: side-by-side signal breakdown with ↑ winner per dimension |
| **Export / Share** | Shareable URL (auto-populates on load) · Downloadable HTML report |
| **3 AI providers** | Mock (offline, instant) · Gemini (free tier) · Anthropic Claude |
| **163 tests** | Full TDD suite covering all modules |

---

## Quick start (Docker)

```bash
# 1. Clone and copy env template
git clone https://github.com/Marco-Normal/PontoCerto
cd PontoCerto
cp .env.example .env   # optionally add your GEMINI_API_KEY or ANTHROPIC_API_KEY

# 2. Build and run
docker compose up --build

# 3. Open http://localhost:8501
```

The image (~750 MB) includes the pre-baked São Paulo geodata — no setup needed.

---

## Local development

**Requirements:** Python 3.11+, [uv](https://docs.astral.sh/uv/)

```bash
# Install dependencies
uv sync

# Run the app
uv run streamlit run app.py

# Run the test suite
uv run pytest tests/
```

---

## Configuration (`.env`)

```bash
# AI provider — mock (default, free, offline), gemini, or anthropic
LLM_PROVIDER=mock

# Google Gemini (free tier: 1500 req/day)
# Get a key at https://aistudio.google.com/app/apikey
GEMINI_API_KEY=
GEMINI_MODEL=gemini-1.5-flash

# Anthropic Claude
ANTHROPIC_API_KEY=
ANTHROPIC_MODEL=claude-3-5-sonnet-20241022

# Logging level (INFO or DEBUG)
LOG_LEVEL=INFO
```

---

## Architecture

```
app.py                      Streamlit UI (layout, session state, map)
pontocerto/
  models.py                 Pydantic models: Candidate, ScoringModel, ScoredCandidate
  engine.py                 Deterministic 4-signal scorer (pure, testable)
  pipeline.py               analyze() — orchestrates model + scoring + zoning
  zoning.py                 LPUOS tier table + feasibility matrix (Lei 18.177/2024)
  properties.py             PropertyProvider + rank_properties()
  comparison.py             compare_areas() — side-by-side signal delta
  report.py                 generate_html_report() — self-contained HTML export
  demographics.py           IPVS → income mapping (Geosampa 2022)
  explain.py                Stance-aware signal explanations (no LLM)
  providers/
    mock.py                 Keyword-based offline provider (6 business types)
    gemini_provider.py      Google Gemini via google-genai v2 SDK
    anthropic_provider.py   Anthropic Claude via tool-use forced JSON
    factory.py              get_provider() — reads LLM_PROVIDER env var
  config.py                 Centralised env var loading (load_dotenv on import)
  obs.py                    Dual logging: readable console + JSON file
  geo.py                    Metric projection + spatial aggregation helpers
  data_loader.py            Dataset dataclass + load_dataset() / load_candidates()
scripts/
  build_cache.py            One-time pre-bake: OSM + IBGE + Geosampa → parquets
```

---

## Data sources

| Source | Used for | Year |
|---|---|---|
| OpenStreetMap (via osmnx) | POIs · transit stops · street network | Live |
| IBGE Censo Demográfico (via geobr) | Census sector geometry | 2010 |
| Geosampa `densidade_demografica.shp` | Population density + IPVS vulnerability index | 2022 |
| Geosampa `perimetro_zona_lei_18177_24.shp` | Zoning polygons (LPUOS) | 2024 |

Scores are **estimates based on open-data proxies**, not proprietary foot-traffic or rent data. The zoning verdict is informational — consult the official SMUL portal for binding use-of-land verification.

---

## Rebuilding the geodata cache

If you want to refresh the pre-baked data for a different area or after a zoning update:

```bash
# Requires: osmnx, geobr + network access to OSM Overpass & IBGE
uv run python scripts/build_cache.py
```

Place any Geosampa shapefiles in `data/geosampa_raw/` before running.

---

## Running tests

```bash
uv run pytest tests/ -v          # all 163 tests
uv run pytest tests/ -q          # summary only
uv run pytest tests/test_engine  # single module
```

---

## Tech stack

- **Python 3.12** · [uv](https://docs.astral.sh/uv/) package manager
- **Streamlit 1.58** · UI framework
- **pydeck** · WebGL map rendering
- **geopandas / shapely / pyogrio** · Geospatial processing
- **Pydantic v2** · Data validation
- **google-genai** · Gemini SDK (v2)
- **anthropic** · Claude SDK
- **Docker** · Container packaging
