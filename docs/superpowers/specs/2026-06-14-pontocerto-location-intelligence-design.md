# PontoCerto — AI Location Intelligence for New Small Businesses

**Design spec** · 2026-06-14 · working name: **PontoCerto**
Status: approved for implementation planning · Context: AI hackathon, ~24h build budget

---

## 1. Problem

New small-business owners pick where to open mostly by gut. Real **site-selection /
location-intelligence** data exists but is enterprise-priced (Placer.ai, SafeGraph, Geoblink),
so the people who most need it — first-time entrepreneurs — are the least served. The single
hardest input, real pedestrian counts ("how many people pass this street daily"), is exactly the
data that is proprietary and expensive.

## 2. Solution (one sentence)

**PontoCerto** lets an entrepreneur describe their business in plain language and compare a
**shortlist of candidate locations**: an AI turns the description into a transparent, weighted
**scoring model**, a deterministic engine scores each candidate against pre-baked São Paulo
geospatial data, and the app returns a ranked, explained comparison on a map.

## 3. Goals & Non-Goals

**Goals**
- Type one sentence about a business → get an explained, weighted ranking of candidate spots.
- Make the **"words → scoring model"** moment the unmistakable hero: show the weights, persona,
  radius, and competition stance the AI chose, and let the user *see the math*.
- Stay credible as a **data product** — deterministic, testable scoring; no hallucinated numbers.
- Run the demo **offline and instantly** (no live geo-API on stage).

**Non-Goals (explicit YAGNI for 24h)**
- No "discover best zones across a city" search — this is **compare-a-shortlist** only (§5).
- No real pedestrian counts — we use **open footfall proxies** and say so.
- No live geo-APIs on stage — data is **pre-baked** (§9).
- No accounts/auth, no persistence, no payments, no rent/cost-per-address data.
- No React/JS frontend — single Streamlit app (§4).

## 4. Constraints

- **Time:** ~24 hours; scope is ruthlessly sliced (§14).
- **Stack:** Python only — **Streamlit** UI + **pydeck** map; **geopandas/shapely** geospatial.
- **Geography:** one bounded **São Paulo** area for the demo.
- **LLM:** provider-agnostic behind one interface; default **mock** (offline safety net), a **free**
  provider (e.g. Gemini) for iteration, **Anthropic Claude** for the final MVP. Env `LLM_PROVIDER`.

## 5. Primary user & flow

Primary user: a **first-time small-business owner** with 2–4 candidate spots in mind.

```
describe business (1 sentence)  +  pick 2–4 candidate spots (curated SP shortlist)
        │
        ▼
1. model.build_model(description)  ── LLM HERO call
     → ScoringModel { target_persona, catchment_radius_m, weights{4}, competition_stance,
                      category_keywords, context_categories }
2. for each candidate: engine.score(candidate, model, dataset)
     footfall · demographics · competition · context_fit  → normalize 0–100 → weighted composite
3. rank by composite
4. model.verdict(ranked, model) → short plain-language explanation (or template)
        │
        ▼
results (layout A): AI-model strip · map (pydeck) · ranked cards w/ 4-signal breakdown · verdict
```

## 6. Architecture — four isolated, testable units

```
app.py        Streamlit UI (layout A) + pydeck map + orchestration only
model.py      LLMProvider.build_model(description)->ScoringModel ; verdict(ranked,model)->str
                providers: mock (default, safety net) | gemini | anthropic
engine.py     score(candidate, model, dataset)->ScoredCandidate   # pure, deterministic
data/         build_cache.py (one-time pre-bake) ; load_dataset()->Dataset
```

- **`engine.py` is pure** (no I/O, no network) → fully unit-testable with a fixture `Dataset`.
- **`model.py`** depends only on the `ScoringModel` shape, never on a specific provider.
- **`data/`** isolates all external-API work into a one-time pre-bake step.
- **`app.py`** does UI and wiring only — no scoring logic.

## 7. The AI contract — `ScoringModel` (the crux)

Output of the single hero AI call; validated by Pydantic.

```jsonc
{
  "business_type": "cafeteria artesanal",
  "target_persona": {
    "summary": "Jovens profissionais 25–40, renda média-alta, gostam de ambiente para trabalhar.",
    "age_range": [25, 40],
    "income_bracket": "media_alta",        // baixa | media | media_alta | alta
    "density_preference": "alta"           // baixa | media | alta
  },
  "catchment_radius_m": 500,               // AI-set per business; bounded 150–1500; UI slider overrides
  "weights": {                             // must sum to 1.0 (re-normalized if not)
    "footfall": 0.30, "demographics": 0.25, "competition": 0.15, "context_fit": 0.30
  },
  "competition_stance": "demand",          // threat | demand
  "category_keywords": ["cafe","coffee_shop","cafeteria"],          // same-category → competition
  "context_categories": ["office","coworking","bank","conference_centre"],  // ideal area character
  "rationale": "Café depende de fluxo e renda; aglomeração de cafés sinaliza demanda (efeito cluster)."
}
```

A **category-default `ScoringModel`** (keyed by inferred `business_type`) is the fallback when the
AI call fails or returns invalid output (§12).

## 8. The scoring engine — deterministic math

Per candidate `(lat, lon)`, neighborhood = buffer of `catchment_radius_m` (`R`).

1. **Footfall (0–100)** = `0.4·norm(POI_count) + 0.3·norm(transit_stops) + 0.3·norm(street_centrality)`
   — each component min–max normalized across the shortlist first, then blended. Our open proxy
   for "people passing." (*volume* of activity)
2. **Demographics (0–100)** = mean of three persona↔IBGE-sector matches: income closeness ·
   share of population in `age_range` · density vs `density_preference`. Area-weighted if the
   buffer spans multiple census sectors.
3. **Competition (0–100)** = count of `category_keywords` POIs within `R`, then:
   `threat` → fewer is better (invert); `demand` → more is better with a saturation cap (cluster
   effect without infinite reward).
4. **Context fit (0–100)** = count of `context_categories` POIs within `R`, normalized
   (more is better) — does the area have the right *character* (offices for a work-café, retail
   for a clothing shop)? (*character* of activity, distinct from raw volume)

**Normalization:** every raw count/component is min–max normalized **across the shortlist**
(best candidate anchors 100); demographics is already 0–100 from its match functions. This matches
the "compare these spots" framing. City-percentile baselines are a noted refinement, not 24h.

**Composite** = `100 · Σ weightᵢ · (signalᵢ / 100)`, ranked descending. Each `ScoredCandidate`
retains the four raw signals **and** their weighted contributions so the UI shows *why* a spot won.

*Note:* footfall and context_fit correlate (an office district scores high on both) but measure
volume vs character; the AI's weights decide which the business actually needs. Kept as separate
signals deliberately.

## 9. Data model & pre-baking

- **`build_cache.py`** (run once, before the demo): pull OSM POIs (Overpass) + IBGE census sectors
  (clipped to the bbox) + transit stops; precompute street centrality; write to
  `data/cache/*.parquet` / `*.geojson`.
- **`Dataset`** (loaded at startup, cached via `@st.cache_resource`): census-sectors GeoDataFrame
  (pop density, income, age), categorized POIs GeoDataFrame, transit-stops GeoDataFrame, all with a
  spatial index.
- **`candidates.json`**: ~6–10 curated SP addresses `{ name, lat, lon, address }` so the demo is
  controlled. Typing an arbitrary address (geocode within the bbox) is a stretch (§14).

## 10. LLM provider layer

```python
class LLMProvider(Protocol):
    def build_model(self, description: str) -> ScoringModel: ...
    def verdict(self, ranked: list[ScoredCandidate], model: ScoringModel) -> str: ...
```

- **MockProvider** (default, `LLM_PROVIDER=mock`): keyword-aware `ScoringModel` (e.g. "café"/"trabalh"
  → footfall+context heavy; "roupa"/"loja" → retail context). Zero cost, instant, **on-stage safety net**.
- **GeminiProvider** (`gemini`): free-tier iteration.
- **AnthropicProvider** (`anthropic`): Claude; forces valid JSON via tool/function schema. Final MVP.

Keys via `.env`.

## 11. UI — layout A (approved)

Single Streamlit page.
- **Sidebar / input:** business-description textbox · candidate multiselect (curated shortlist) ·
  **Analisar** button · `catchment_radius_m` slider (appears after first analysis).
- **Main, two columns:**
  - **AI-model strip on top** (full width): "🧠 Como a IA leu seu negócio" — persona one-liner +
    weight chips + radius + competition stance. *The hero, visible immediately.*
  - **Left column:** pydeck map, candidate markers colored/ranked (winner = green).
  - **Right column:** ranked cards — composite score + four mini signal bars (footfall, demographics,
    competition, context_fit); winner highlighted.
  - **Verdict** below: short AI/templated explanation of why #1 wins.

## 12. Error handling & demo safety net

- AI failure/invalid output → retry once → **category-default `ScoringModel`** so scoring still runs.
- `LLM_PROVIDER=mock` default → entire flow works **offline**, no network on stage.
- Candidate outside cached bbox → flag "fora da área coberta" and exclude.
- No census sector at a point → nearest sector / city median, lower confidence.
- < 2 candidates selected → prompt to pick at least two.
- Streamlit reruns: dataset cached with `@st.cache_resource`; AI model cached per description so the
  **radius slider re-runs only the cheap engine**, not the LLM.

## 13. Testing

- **`engine.py` (priority):** fixture-dataset unit tests — more POIs ⇒ higher footfall; `threat`
  vs `demand` inverts competition; weighting, min–max normalization, and composite math correct.
- **`model.py`:** Pydantic validation; weights re-normalize to 1.0; mock returns a valid model;
  invalid-AI → category-default fallback.
- **`data`:** `load_dataset()` returns expected GeoDataFrame columns. `build_cache.py` is manual
  (external APIs), not unit-tested.
- **Manual:** full click-through on the demo scenario; radius slider shifts the ranking.

## 14. 24h scope slicing

- **Must finish (hero):** `build_cache` for one SP bbox + ~6–10 curated candidates · MockProvider
  `ScoringModel` · `engine.py` with all four signals · layout-A Streamlit (map + ranked breakdown
  + AI-model strip + templated verdict). Demo runs offline.
- **Should:** wire Claude for `build_model` · AI-written verdict · radius slider live re-rank.
- **Stretch:** typed arbitrary address (geocode within bbox) · Google Places popularity folded into
  footfall · city-percentile normalization.
- **Cut first if behind:** slider → fixed radius; AI verdict → template; trim to 4 candidates.

## 15. Demo narrative (the punchline sells it)

1. Type *"cafeteria artesanal onde profissionais possam trabalhar"* → pick 3 spots → **Analisar**.
2. The **AI-model strip** appears — persona + weights (footfall/context high) + radius. *It understood
   the business.*
3. Map + ranking: **Faria Lima wins**; the four-signal breakdown shows why (offices + flow;
   competition read as demand).
4. Drag the **radius slider** → ranking shifts → proves it's a live model, not canned.
5. **Swap** the description to *"loja de roupas femininas"* → weights + `context_categories` change →
   **a different spot wins.** Same engine; the AI re-read the business.

## 16. Risks & mitigations

| Risk | Mitigation |
|---|---|
| "Footfall proxy isn't real foot traffic" | Be explicit it's a proxy (POI/transit/centrality); frame honestly; proxies correlate well enough to rank. |
| Live geo-API fails / rate-limits on stage | Pre-baked dataset (§9); app never calls external geo-APIs during the demo. |
| LLM fails or hallucinates numbers | AI sets only the *model*, not the scores; mock default; category-default fallback; deterministic engine. |
| Scoring feels arbitrary | Show the breakdown and weights; radius slider + business-swap prove it's a real model. |
| Scope overrun in 24h | Strict slicing (§14); must-finish hero runs entirely on mock + pre-baked data. |

## 17. Future / reserved (roadmap)

"Discover best zones" heatmap search; real footfall data (Places popular-times, telco/mobility);
rent/cost-per-address; complementary-business and accessibility signals; multi-city support;
city-percentile baselines; save/compare past analyses; export a one-page location report.
