# Property Listings (drill-down) — Design Spec

**Date:** 2026-06-14
**Status:** approved for implementation planning
**Builds on:** PontoCerto area scoring + zoning + demographics

---

## 1. Problem

PontoCerto recommends *areas* (neighbourhoods), but a business owner ultimately rents a
**specific property**. The "last mile" — *which property in this area* — is missing. The blocker
is data: there is **no free, live source for commercial rental listings in Brazil** (QuintoAndar,
Loft, ZAP/VivaReal, OLX, Imovelweb gate their data; scraping violates ToS and is brittle; no open
government dataset exists).

## 2. Solution

Build the **entire property pipeline** behind a swappable `PropertyProvider` interface — exactly
the pattern PontoCerto already uses for the LLM (`mock` default, real source pluggable). The
default `SyntheticPropertyProvider` produces realistic listings **anchored to real geography**
inside each area. A real source (API/scrape/CSV import) implements the same one-method interface
later with no other changes.

Crucially, each synthetic property is placed on a **real commercial POI point**, so its
**micro-location score** — the number used to rank it — is computed on real OSM/zoning data. Only
the listing *attributes* (rent, size) are invented, and even those are anchored to the area's real
median income.

## 3. User flow

1. User runs the existing area analysis (describe business → pick areas → ranked areas).
2. A new drill-down appears: `selectbox("Ver imóveis em:", <ranked area names>)`.
3. On selection, the area's synthetic listings are scored by **micro-location + zoning** and shown
   as **score-led cards** (chosen layout "A") plus a map zoomed to the area with numbered pins
   matching the cards.
4. A clear disclaimer marks the listings as synthetic demo data.

## 4. Architecture

New module `pontocerto/properties.py` (the whole property domain). Everything else reuses existing
units; **no engine changes**.

```
pontocerto/properties.py
  Property            Pydantic: id, area, type, address, lat, lon, size_m2, rent_brl,
                                rent_per_m2, is_synthetic
  ScoredProperty      Pydantic: property, signals (SignalScores), composite (float),
                                zoning (ZoningAssessment | None)
  PropertyType        Literal["loja", "sala_comercial", "galpao"]
  PropertyProvider    Protocol: list_properties(area: Candidate) -> list[Property]
  SyntheticPropertyProvider(properties_gdf): filters the pre-baked layer by area name
  get_property_provider(ds) -> PropertyProvider     # default synthetic; real source swaps here
  rank_properties(area, model, ds, provider=None) -> list[ScoredProperty]

scripts/build_cache.py     + build_properties(poly, pois, sectors) -> data/cache/properties.parquet
pontocerto/data_loader.py    Dataset gains: properties: GeoDataFrame | None = None  (None-safe)
app.py                      drill-down section (selectbox → style-A cards + zoomed map pins)
```

### Module dependencies (no cycles)
`properties.py` imports `models`, `geo`, `engine`, `zoning`. None of those import `properties`.

## 5. Data model

```python
PropertyType = Literal["loja", "sala_comercial", "galpao"]

class Property(BaseModel):
    id: str            # stable, e.g. "faria-lima-03"
    area: str          # candidate/neighbourhood name it belongs to
    type: PropertyType
    address: str       # real street name + synthetic number
    lat: float
    lon: float
    size_m2: float
    rent_brl: float    # total monthly rent
    rent_per_m2: float # rent_brl / size_m2 (rounded)
    is_synthetic: bool = True

class ScoredProperty(BaseModel):
    property: Property
    signals: SignalScores
    composite: float
    zoning: "ZoningAssessment | None" = None
```

## 6. Synthetic generation (`build_properties`)

Runs at build time, writes `data/cache/properties.parquet` (point geometry + the `Property` columns
+ `area`). Deterministic via a fixed seed so listings are stable across runs (important for a demo).

For each candidate area (loaded from `candidates.json`):
1. Find commercial POIs (`shop`/`office` categories) within the area's catchment (default 800 m of
   the area centre); fall back to all POIs if too few.
2. Sample 6–12 of them as anchor points.
3. For each anchor, build a `Property`:
   - `type`: weighted choice (loja 55%, sala_comercial 35%, galpao 10%)
   - `size_m2`: per-type uniform range — loja 30–150, sala_comercial 25–120, galpao 200–1200
   - `address`: the area's street (the part of the `candidates.json` `address` before the first
     comma, e.g. "Av. Brigadeiro Faria Lima") + a synthetic building number. (Cached POIs carry only
     `category` + geometry — no street field — so we use the area street, which is offline-buildable.)
   - `rent_brl`: `base_per_m2 × size_m2 × noise`, where `base_per_m2` is derived from the area's
     **real median income** (`sector_weighted_attrs` at the anchor: higher income → higher R$/m²),
     e.g. `base_per_m2 = 60 + median_income / 100` (≈ R$130/m² in the richest areas, ≈ R$85/m² in
     mid areas — tunable constants), `noise ∈ [0.85, 1.15]`
   - `rent_per_m2 = round(rent_brl / size_m2)`
   - `is_synthetic = True`

If the density/POI layers are missing the function returns an empty frame (build still succeeds).

## 7. Ranking (`rank_properties`) — full engine reuse

```python
def rank_properties(area, model, ds, provider=None) -> list[ScoredProperty]:
    props = (provider or get_property_provider(ds)).list_properties(area)
    if not props:
        return []
    pts = [Candidate(name=p.id, lat=p.lat, lon=p.lon) for p in props]
    scored = score_candidates(pts, model, ds)        # normalized within THIS area's property set
    by_id = {sc.candidate.name: sc for sc in scored}
    out = []
    for p in props:
        sc = by_id[p.id]
        az = assess_zoning(make_point_metric(p.lat, p.lon), ds.zoning, model.zoning_intensity) \
             if ds.zoning is not None else None
        out.append(ScoredProperty(property=p, signals=sc.signals, composite=sc.composite, zoning=az))
    return sorted(out, key=lambda s: s.composite, reverse=True)
```

- Uses the **same `ScoringModel`** the area analysis produced (weights, radius, zoning_intensity) —
  business context flows down to property level.
- `score_candidates` normalizes signals across the property set, so micro-location differences
  between storefronts in the same area surface (busy corner vs dead side street).
- Zoning verdict per property via the existing `assess_zoning()`.

## 8. UI (drill-down, score-led cards)

In `app.py`, after the area results:
- `selectbox("Ver imóveis em:", [s.candidate.name for s in ranked])`
- `rank_properties(selected_area, model, ds)` (wrapped in `@st.cache_data` keyed on
  area name + description so it doesn't recompute on every rerun)
- Render, per property: rank number + composite score (prominent) + zoning badge, then
  `type · address`, then `R$ rent_brl/mês · size_m2 m² · R$ rent_per_m2/m²`
- pydeck map zoomed to the area with numbered pins matching the card order
- A caption disclaimer: *"Imóveis sintéticos para demonstração — fonte real plugável."*

## 9. Error handling (None-safe)

- `ds.properties is None` (no parquet) → drill-down section is not rendered; app behaves exactly as
  it does today.
- Selected area has 0 properties → "Nenhum imóvel sintético nesta área." message.
- The synthetic disclaimer renders whenever any shown property has `is_synthetic = True`.

## 10. Testing (`tests/test_properties.py`)

- `Property` / `ScoredProperty` models validate; `rent_per_m2` consistent with `rent_brl/size_m2`.
- `SyntheticPropertyProvider.list_properties(area)` returns only that area's properties.
- `rank_properties` returns `ScoredProperty` objects sorted by composite descending, with `zoning`
  attached when `ds.zoning` is set (uses the existing `dataset` fixture + a synthetic property GDF).
- Generation helpers are deterministic given a fixed seed; `rent_brl` increases with area income
  (monotonic check across two income levels).
- All existing tests continue to pass (Dataset gains an optional field; no existing call changes).

## 11. Scope / YAGNI (explicitly out)

- No real listings, no live API/scraping
- No photos (placeholder box only)
- No contact/booking/favourite actions
- No affordability/rent in the score (ranking is micro-location + zoning only)
- No cross-area property comparison
- ~6–12 properties per area

## 12. Honesty stance

The product is explicit that listings are synthetic demo data with a pluggable real source. The
*ranking* is computed on real geodata (the property points are real commercial locations); only the
listing attributes are generated, and even those are anchored to the area's real median income.
