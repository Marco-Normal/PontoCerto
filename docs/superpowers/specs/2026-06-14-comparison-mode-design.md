# Comparison Mode — Design Spec

**Date:** 2026-06-14
**Status:** approved for implementation planning

---

## 1. Problem

The current ranked list answers "which area is best?" but not "why exactly does #1 beat #2 for *my* business?" A user who is torn between two candidates has to mentally diff two separate card columns. There is no dedicated side-by-side view that names the winner on each scoring dimension.

## 2. Solution

A `st.multiselect` (max 2) below the verdict lets the user pick any two ranked areas. The moment two are selected, a side-by-side comparison renders: two header cards showing composite scores, a signal table with mini-bars and a ↑ winner column for each of the four dimensions, zoning badges, and a one-line summary ("Faria Lima vence em 3 de 4 sinais — especialmente em fluxo e contexto.").

No AI call. No new dependencies. Pure arithmetic on the scores that are already computed.

## 3. Files changed

| File | Change |
|---|---|
| `pontocerto/comparison.py` | **NEW** — `SignalComparison`, `AreaComparison` dataclasses + `compare_areas()` |
| `app.py` | **MODIFY** — add comparison expander below verdict |
| `tests/test_comparison.py` | **NEW** — unit tests for `compare_areas()` |

## 4. Data model

```python
from dataclasses import dataclass
from typing import Literal

@dataclass
class SignalComparison:
    name: str           # display label e.g. "Fluxo"
    key: str            # WEIGHT_KEYS key e.g. "footfall"
    score_a: float      # score for area_a
    score_b: float      # score for area_b
    winner: Literal["a", "b", "tie"]

@dataclass
class AreaComparison:
    area_a: "ScoredCandidate"
    area_b: "ScoredCandidate"
    signals: list[SignalComparison]   # always 4, in WEIGHT_KEYS order
    a_wins: int                       # count of signals where winner == "a"
    b_wins: int                       # count of signals where winner == "b"
    summary: str   # human-readable one-liner
```

## 5. `compare_areas(a, b) -> AreaComparison`

```python
def compare_areas(a: ScoredCandidate, b: ScoredCandidate) -> AreaComparison:
```

- Iterates `WEIGHT_KEYS` in order.
- For each signal: compares `score_a` vs `score_b`; `winner = "tie"` when `abs(score_a - score_b) < 1.0` (sub-point differences are noise).
- Counts `a_wins` and `b_wins` (ties count for neither).
- Builds `summary`:
  - If `a_wins > b_wins`: `"<name_a> vence em <a_wins> de 4 sinais"`
  - If `b_wins > a_wins`: `"<name_b> vence em <b_wins> de 4 sinais"`
  - If equal: `"Empate: cada área vence em <a_wins> sinais"`
  - Appends `" — especialmente em <top winning signals>"` when the winner has ≥ 2 winning signals.

**Signal display names** (for the `name` field):

| key | name |
|---|---|
| `footfall` | Fluxo |
| `demographics` | Demografia |
| `competition` | Concorrência |
| `context_fit` | Contexto |

## 6. App integration

Below `st.success(verdict)` and the export expander, add:

```python
with st.expander("⚖️ Comparar duas áreas"):
    area_names = [s.candidate.name for s in ranked]
    compare_picks = st.multiselect(
        "Escolha duas áreas para comparar:",
        area_names, max_selections=2,
        help="Selecione exatamente 2 áreas para ver a comparação lado a lado")
    if len(compare_picks) == 2:
        _ranked_by_name = {s.candidate.name: s for s in ranked}
        comp = compare_areas(_ranked_by_name[compare_picks[0]],
                             _ranked_by_name[compare_picks[1]])
        _render_comparison(comp, model)
```

`_render_comparison(comp, model)` is a local helper in `app.py` that renders the layout-A design:

1. **Two header cards** (`st.columns(2)`): area name, rank badge, composite score — winner card highlighted with green border.
2. **Signal table** (`st.columns(4)` per row: signal name | area-A bar + score | area-B bar + score | ↑ winner): four rows, one per signal.
3. **Zoning row** (`st.columns(2)`): zone code + feasibility badge for each area (if zoning data present).
4. **Summary** (`st.info`): the `comp.summary` string.

## 7. Tie threshold

Differences of less than 1.0 point on a 0–100 scale are treated as ties — this avoids "winners" on noise-level differences like 72.4 vs 72.1.

## 8. Testing (`tests/test_comparison.py`)

Uses the existing `dataset` and `two_candidates` fixtures from `conftest.py`.

- `compare_areas` returns `AreaComparison` with exactly 4 signals.
- Signal `winner` is `"a"` when `score_a > score_b + 1`.
- Signal `winner` is `"b"` when `score_b > score_a + 1`.
- Signal `winner` is `"tie"` when scores are within 1.0.
- `a_wins + b_wins ≤ 4` always.
- `summary` contains the name of the winning area when `a_wins != b_wins`.
- `summary` contains "Empate" when `a_wins == b_wins`.
- `area_a` and `area_b` fields preserved exactly from inputs.

## 9. Non-goals

- No AI-generated "why" text (pure arithmetic suffices and avoids a live LLM call).
- No comparison of more than 2 areas at once.
- No comparison across different business descriptions (Feature 3 of Tier 1 list — different spec).
- No property-level comparison (this compares area-level scores only).
