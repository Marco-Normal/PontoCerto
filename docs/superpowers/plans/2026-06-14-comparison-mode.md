# Comparison Mode Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let users pick any two ranked areas from a multiselect and see a side-by-side signal comparison (mini-bars, ↑ winner column, zoning badges, summary sentence).

**Architecture:** New pure module `pontocerto/comparison.py` with `compare_areas()` function — no AI call, no new deps, pure arithmetic on existing `ScoredCandidate` scores. `app.py` adds an expander below the verdict with the `st.multiselect` trigger and a `_render_comparison()` helper. All logic is testable independently of Streamlit.

**Tech Stack:** Python dataclasses, Streamlit `st.multiselect(max_selections=2)`, pytest.

---

## File structure

```
pontocerto/comparison.py      NEW — SignalComparison, AreaComparison, compare_areas()
tests/test_comparison.py      NEW — unit tests (no Streamlit)
app.py                        MODIFY — comparison expander + _render_comparison()
```

**Canonical signatures (use identically across tasks):**
```python
# pontocerto/comparison.py
SIGNAL_LABELS: dict[str, str]  # {"footfall": "Fluxo", "demographics": "Demografia", ...}
TIE_THRESHOLD: float = 1.0

@dataclass
class SignalComparison:
    name: str           # display label
    key: str            # WEIGHT_KEYS key
    score_a: float
    score_b: float
    winner: Literal["a", "b", "tie"]

@dataclass
class AreaComparison:
    area_a: ScoredCandidate
    area_b: ScoredCandidate
    signals: list[SignalComparison]  # exactly 4
    a_wins: int
    b_wins: int
    summary: str

def compare_areas(a: ScoredCandidate, b: ScoredCandidate) -> AreaComparison: ...
```

---

## Task 1: `pontocerto/comparison.py` + tests (TDD)

**Files:**
- Create: `pontocerto/comparison.py`
- Create: `tests/test_comparison.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_comparison.py
import pytest
from pontocerto.engine import score_candidates  # triggers ScoredCandidate.model_rebuild()
from pontocerto.models import (
    Candidate, TargetPersona, ScoringModel, SignalScores, ScoredCandidate, WEIGHT_KEYS,
)
from pontocerto.comparison import compare_areas, AreaComparison, SignalComparison, SIGNAL_LABELS


def _make_scored(name: str, footfall: float, demographics: float,
                 competition: float, context_fit: float) -> ScoredCandidate:
    composite = (footfall + demographics + competition + context_fit) / 4
    return ScoredCandidate(
        candidate=Candidate(name=name, lat=-23.56, lon=-46.69),
        signals=SignalScores(footfall=footfall, demographics=demographics,
                             competition=competition, context_fit=context_fit),
        contributions={k: composite * 0.25 for k in WEIGHT_KEYS},
        composite=composite)


def test_compare_areas_returns_area_comparison():
    a = _make_scored("Faria Lima", 80, 62, 75, 85)
    b = _make_scored("Jardins",    65, 71, 68, 70)
    comp = compare_areas(a, b)
    assert isinstance(comp, AreaComparison)
    assert len(comp.signals) == 4


def test_compare_areas_preserves_inputs():
    a = _make_scored("A", 80, 60, 70, 80)
    b = _make_scored("B", 60, 80, 50, 60)
    comp = compare_areas(a, b)
    assert comp.area_a is a
    assert comp.area_b is b


def test_winner_a_when_score_a_clearly_higher():
    a = _make_scored("A", 80, 60, 70, 80)
    b = _make_scored("B", 60, 80, 50, 60)
    comp = compare_areas(a, b)
    footfall_sig = next(s for s in comp.signals if s.key == "footfall")
    assert footfall_sig.winner == "a"


def test_winner_b_when_score_b_clearly_higher():
    a = _make_scored("A", 80, 60, 70, 80)
    b = _make_scored("B", 60, 80, 50, 60)
    comp = compare_areas(a, b)
    demo_sig = next(s for s in comp.signals if s.key == "demographics")
    assert demo_sig.winner == "b"


def test_tie_when_scores_within_threshold():
    # Difference of exactly 0.5 — under the 1.0 threshold
    a = _make_scored("A", 70.5, 60, 70, 80)
    b = _make_scored("B", 70.0, 60, 70, 80)
    comp = compare_areas(a, b)
    footfall_sig = next(s for s in comp.signals if s.key == "footfall")
    assert footfall_sig.winner == "tie"


def test_a_wins_b_wins_sum_leq_4():
    a = _make_scored("A", 80, 62, 75, 85)
    b = _make_scored("B", 65, 71, 68, 70)
    comp = compare_areas(a, b)
    assert comp.a_wins + comp.b_wins <= 4


def test_summary_contains_winner_name_when_clear():
    a = _make_scored("Faria Lima", 80, 80, 80, 80)
    b = _make_scored("Jardins",    60, 60, 60, 60)
    comp = compare_areas(a, b)
    assert "Faria Lima" in comp.summary
    assert comp.a_wins == 4


def test_summary_contains_empate_when_tied():
    # 2 signals each — exact tie
    a = _make_scored("A", 80, 60, 80, 60)
    b = _make_scored("B", 60, 80, 60, 80)
    comp = compare_areas(a, b)
    assert "mpate" in comp.summary.lower()  # "Empate" case-insensitive


def test_signal_labels_cover_all_weight_keys():
    assert set(SIGNAL_LABELS.keys()) == set(WEIGHT_KEYS)


def test_signals_in_weight_keys_order():
    a = _make_scored("A", 80, 60, 70, 90)
    b = _make_scored("B", 60, 80, 50, 70)
    comp = compare_areas(a, b)
    assert [s.key for s in comp.signals] == list(WEIGHT_KEYS)
```

- [ ] **Step 2: Run to confirm fails**

```bash
cd /home/marco_note/tmp/Lastro
. .venv/bin/activate
pytest tests/test_comparison.py -v 2>&1 | head -15
```
Expected: FAIL `ModuleNotFoundError: pontocerto.comparison`

- [ ] **Step 3: Implement `pontocerto/comparison.py`**

```python
"""Side-by-side area comparison — pure arithmetic, no AI call."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from .models import WEIGHT_KEYS

if TYPE_CHECKING:
    from .models import ScoredCandidate

TIE_THRESHOLD: float = 1.0   # scores within this many points are treated as a tie

SIGNAL_LABELS: dict[str, str] = {
    "footfall":     "Fluxo",
    "demographics": "Demografia",
    "competition":  "Concorrência",
    "context_fit":  "Contexto",
}


@dataclass
class SignalComparison:
    name: str                          # display label
    key: str                           # WEIGHT_KEYS key
    score_a: float
    score_b: float
    winner: Literal["a", "b", "tie"]


@dataclass
class AreaComparison:
    area_a: "ScoredCandidate"
    area_b: "ScoredCandidate"
    signals: list[SignalComparison]    # exactly 4, in WEIGHT_KEYS order
    a_wins: int
    b_wins: int
    summary: str


def compare_areas(a: "ScoredCandidate", b: "ScoredCandidate") -> AreaComparison:
    """Compare two scored candidates signal-by-signal.

    Differences < TIE_THRESHOLD (1.0 pt) are treated as ties to avoid
    declaring winners on noise-level variations.
    """
    signals: list[SignalComparison] = []
    a_wins = 0
    b_wins = 0
    a_winning_signals: list[str] = []
    b_winning_signals: list[str] = []

    sa = a.signals.model_dump()
    sb = b.signals.model_dump()

    for key in WEIGHT_KEYS:
        score_a = float(sa[key])
        score_b = float(sb[key])
        diff = score_a - score_b
        if abs(diff) < TIE_THRESHOLD:
            winner: Literal["a", "b", "tie"] = "tie"
        elif diff > 0:
            winner = "a"
            a_wins += 1
            a_winning_signals.append(SIGNAL_LABELS[key])
        else:
            winner = "b"
            b_wins += 1
            b_winning_signals.append(SIGNAL_LABELS[key])
        signals.append(SignalComparison(
            name=SIGNAL_LABELS[key], key=key,
            score_a=score_a, score_b=score_b, winner=winner))

    # Build summary
    name_a = a.candidate.name
    name_b = b.candidate.name
    if a_wins > b_wins:
        summary = f"{name_a} vence em {a_wins} de 4 sinais"
        if a_wins >= 2:
            summary += f" — especialmente em {' e '.join(a_winning_signals[:2])}"
    elif b_wins > a_wins:
        summary = f"{name_b} vence em {b_wins} de 4 sinais"
        if b_wins >= 2:
            summary += f" — especialmente em {' e '.join(b_winning_signals[:2])}"
    else:
        summary = f"Empate: cada área vence em {a_wins} sinal" + (
            "" if a_wins == 1 else "is")

    return AreaComparison(
        area_a=a, area_b=b,
        signals=signals,
        a_wins=a_wins, b_wins=b_wins,
        summary=summary)
```

- [ ] **Step 4: Run to confirm pass**

```bash
pytest tests/test_comparison.py -v
```
Expected: PASS (10 tests)

Full suite:
```bash
pytest tests/ -q
```
Expected: 163 tests pass (153 + 10 new)

- [ ] **Step 5: Commit**

```bash
git add pontocerto/comparison.py tests/test_comparison.py
git commit -m "feat: add compare_areas() — side-by-side signal comparison with tie threshold"
```

---

## Task 2: Comparison UI in `app.py`

**Files:**
- Modify: `app.py`

UI is manually verified (no new unit tests — rendering logic is covered by Task 1's pure-function tests).

- [ ] **Step 1: Read `app.py` first**

Key location: the comparison expander goes between `st.success(verdict)` (line 171) and the `# ── Export / Share` expander (line 270). Both are inside the `if "results" in st.session_state:` block.

- [ ] **Step 2: Add import**

After `from pontocerto.properties import rank_properties`, add:

```python
from pontocerto.comparison import compare_areas, SIGNAL_LABELS
```

- [ ] **Step 3: Add `_render_comparison` helper function**

This is a module-level function (not inside the `if` block). Add it after the `_rank_props` cached function (around line 33) and before `ds, candidates = _data()`:

```python
def _render_comparison(comp, model) -> None:
    """Render the side-by-side area comparison (layout A)."""
    import streamlit as st  # already imported at top, but explicit for clarity
    name_a = comp.area_a.candidate.name
    name_b = comp.area_b.candidate.name

    # ── Two header cards ──────────────────────────────────────────────────────
    col_a, col_b = st.columns(2)
    border_a = "2px solid #34c759" if comp.a_wins >= comp.b_wins else "1px solid #e0e0e0"
    border_b = "2px solid #34c759" if comp.b_wins > comp.a_wins else "1px solid #e0e0e0"
    with col_a:
        st.markdown(
            f'<div style="border:{border_a};border-radius:10px;padding:.6rem 1rem;text-align:center">'
            f'<div style="font-size:.7rem;color:#888;">Área A</div>'
            f'<div style="font-weight:700;font-size:1rem;">{name_a}</div>'
            f'<div style="font-size:1.6rem;font-weight:800;color:#34c759">'
            f'{comp.area_a.composite:.0f}</div></div>',
            unsafe_allow_html=True)
    with col_b:
        st.markdown(
            f'<div style="border:{border_b};border-radius:10px;padding:.6rem 1rem;text-align:center">'
            f'<div style="font-size:.7rem;color:#888;">Área B</div>'
            f'<div style="font-weight:700;font-size:1rem;">{name_b}</div>'
            f'<div style="font-size:1.6rem;font-weight:800;">'
            f'{comp.area_b.composite:.0f}</div></div>',
            unsafe_allow_html=True)

    st.markdown("---")

    # ── Signal table ──────────────────────────────────────────────────────────
    for sig in comp.signals:
        c_label, c_a, c_b, c_winner = st.columns([0.18, 0.36, 0.36, 0.10])
        with c_label:
            st.markdown(f"**{sig.name}**")
        with c_a:
            colour_a = "#34c759" if sig.winner == "a" else "#cccccc"
            st.progress(min(1.0, sig.score_a / 100),
                        text=f"{sig.score_a:.0f}")
        with c_b:
            colour_b = "#34c759" if sig.winner == "b" else "#cccccc"
            st.progress(min(1.0, sig.score_b / 100),
                        text=f"{sig.score_b:.0f}")
        with c_winner:
            if sig.winner == "a":
                st.markdown(f"**A ↑**")
            elif sig.winner == "b":
                st.markdown(f"**B ↑**")
            else:
                st.markdown("—")

    # ── Zoning row ────────────────────────────────────────────────────────────
    za = comp.area_a.zoning
    zb = comp.area_b.zoning
    if za or zb:
        st.markdown("---")
        col_za, col_zb = st.columns(2)
        zcolors = {"permitido": "#2d7d2d", "restrito": "#b36a00",
                   "não permitido": "#b30000"}
        with col_za:
            if za:
                c = zcolors.get(za.feasibility, "#555")
                st.markdown(
                    f'<span style="background:{c};color:white;padding:2px 8px;'
                    f'border-radius:8px;font-size:.8rem">'
                    f'🏙 {za.zone_code} · {za.feasibility}</span>',
                    unsafe_allow_html=True)
                st.caption(za.zone_name)
        with col_zb:
            if zb:
                c = zcolors.get(zb.feasibility, "#555")
                st.markdown(
                    f'<span style="background:{c};color:white;padding:2px 8px;'
                    f'border-radius:8px;font-size:.8rem">'
                    f'🏙 {zb.zone_code} · {zb.feasibility}</span>',
                    unsafe_allow_html=True)
                st.caption(zb.zone_name)

    # ── Summary ───────────────────────────────────────────────────────────────
    st.info(f"⚖️ {comp.summary}")
```

- [ ] **Step 4: Add the comparison expander into the results section**

Find the line `st.success(f"**Veredito:** {verdict}")` (line 171). After that line and **before** the `# ── Export / Share` expander, insert:

```python
    # ── Comparison ────────────────────────────────────────────────────────────
    with st.expander("⚖️ Comparar duas áreas"):
        _area_names = [s.candidate.name for s in ranked]
        _compare_picks = st.multiselect(
            "Escolha duas áreas para comparar:",
            _area_names, max_selections=2,
            help="Selecione exatamente 2 áreas para ver a comparação lado a lado")
        if len(_compare_picks) == 2:
            _ranked_by_name = {s.candidate.name: s for s in ranked}
            _comp = compare_areas(
                _ranked_by_name[_compare_picks[0]],
                _ranked_by_name[_compare_picks[1]])
            _render_comparison(_comp, model)
```

- [ ] **Step 5: Syntax check**

```bash
python -c "import ast; ast.parse(open('app.py').read()); print('Syntax OK')"
```
Expected: `Syntax OK`

- [ ] **Step 6: Smoke test**

```bash
. .venv/bin/activate
python -c "
from pontocerto.data_loader import load_dataset, load_candidates
from pontocerto.defaults import build_model_safe
from pontocerto.engine import score_candidates
from pontocerto.providers.mock import MockProvider
from pontocerto.comparison import compare_areas

ds = load_dataset('data/cache')
cands = load_candidates('data/candidates.json')[:4]
model = build_model_safe(MockProvider(), 'cafeteria artesanal')
ranked = score_candidates(cands, model, ds)
comp = compare_areas(ranked[0], ranked[1])
print('A:', comp.area_a.candidate.name, round(comp.area_a.composite))
print('B:', comp.area_b.candidate.name, round(comp.area_b.composite))
print('a_wins:', comp.a_wins, '| b_wins:', comp.b_wins)
print('summary:', comp.summary)
print('Smoke OK')
" 2>&1 | grep -v 'Warning\|warn\|Future'
```
Expected: prints names, wins, summary, then `Smoke OK`.

- [ ] **Step 7: Full test suite**

```bash
pytest tests/ -q
```
Expected: 163/163 pass.

- [ ] **Step 8: Commit**

```bash
git add app.py
git commit -m "feat: add comparison mode UI — multiselect 2 areas, side-by-side signal delta"
```

---

## Self-review (completed during planning)

- **Spec §4 data model** → `SignalComparison`, `AreaComparison` in Task 1 ✅
- **Spec §5 `compare_areas`** → Task 1 step 3 — tie threshold, winner detection, summary with "especialmente" ✅
- **Spec §5 signal display names** → `SIGNAL_LABELS` dict, all 4 WEIGHT_KEYS covered ✅
- **Spec §6 multiselect** → Task 2 step 4, `max_selections=2` ✅
- **Spec §6 two header cards + signal table + zoning row + summary** → `_render_comparison` in Task 2 step 3 ✅
- **Spec §7 tie threshold** → `TIE_THRESHOLD = 1.0`, used in `compare_areas` ✅
- **Spec §8 tests** → 10 tests in Task 1 covering all 8 spec requirements ✅
- **Placeholder scan** — no TBD/TODO anywhere ✅
- **Type consistency** — `compare_areas(a, b)` signature identical in Task 1 (implementation), Task 1 (tests), Task 2 (app call) ✅
