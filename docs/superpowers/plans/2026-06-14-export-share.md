# Export / Share Analysis — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let users share a PontoCerto analysis via a URL and download a self-contained HTML report of their results.

**Architecture:** New pure module `pontocerto/report.py` with a single `generate_html_report()` function (no Streamlit, no I/O, fully testable). `app.py` gains: URL query-param read/write so analysis inputs survive sharing; an `_autorun` flag so a shared URL opens directly to results; an export expander with the download button. Zero new package dependencies.

**Tech Stack:** Python, Streamlit (`st.query_params`, `st.download_button`), HTML/CSS (inline only), pytest.

---

## File structure

```
pontocerto/report.py        NEW  — generate_html_report() pure function
tests/test_report.py        NEW  — unit tests (no Streamlit)
app.py                      MODIFY — query-param read/write, _autorun, export expander
```

**Canonical signatures used across all tasks:**
```python
# pontocerto/report.py
def generate_html_report(
    description: str,
    model: ScoringModel,
    ranked: list[ScoredCandidate],
    verdict: str,
    selected_area: str | None = None,
    prop_ranked: list[ScoredProperty] | None = None,
) -> str: ...
```

---

## Task 1: `pontocerto/report.py` — pure HTML generator (TDD)

**Files:**
- Create: `pontocerto/report.py`
- Create: `tests/test_report.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_report.py
import pytest
from pontocerto.engine import score_candidates  # triggers ScoredCandidate.model_rebuild()
from pontocerto.models import (
    Candidate, TargetPersona, ScoringModel, SignalScores, ScoredCandidate, WEIGHT_KEYS,
)
from pontocerto.report import generate_html_report


def _model():
    return ScoringModel(
        business_type="cafeteria",
        target_persona=TargetPersona(
            summary="Jovens profissionais 25-40", age_range=(25, 40),
            income_bracket="media_alta", density_preference="alta"),
        catchment_radius_m=500, weights={k: 1 for k in WEIGHT_KEYS},
        competition_stance="demand", category_keywords=["cafe"],
        context_categories=["office"],
        rationale="Café depende de fluxo e renda.")


def _scored(name: str, score: float) -> ScoredCandidate:
    return ScoredCandidate(
        candidate=Candidate(name=name, lat=-23.56, lon=-46.69),
        signals=SignalScores(footfall=score, demographics=score,
                             competition=score, context_fit=score),
        contributions={k: score * 0.25 for k in WEIGHT_KEYS},
        composite=score)


def test_returns_html_doctype():
    html = generate_html_report("cafe test", _model(),
                                [_scored("Faria Lima", 80), _scored("Jardins", 60)],
                                "Faria Lima vence.")
    assert html.strip().startswith("<!DOCTYPE html")


def test_contains_description():
    html = generate_html_report("meu negócio especial", _model(),
                                [_scored("Faria Lima", 80)], "ok")
    assert "meu negócio especial" in html


def test_contains_business_type():
    html = generate_html_report("x", _model(),
                                [_scored("Faria Lima", 80)], "ok")
    assert "cafeteria" in html.lower()


def test_contains_all_area_names():
    html = generate_html_report("x", _model(),
                                [_scored("Faria Lima", 80), _scored("Jardins", 60),
                                 _scored("Santana", 40)], "ok")
    assert "Faria Lima" in html
    assert "Jardins" in html
    assert "Santana" in html


def test_contains_composite_scores():
    html = generate_html_report("x", _model(),
                                [_scored("Faria Lima", 87.5), _scored("Jardins", 63.2)],
                                "ok")
    assert "88" in html  # round(87.5)
    assert "63" in html  # round(63.2)


def test_contains_verdict():
    html = generate_html_report("x", _model(), [_scored("A", 70)],
                                "Faria Lima é a melhor escolha.")
    assert "Faria Lima é a melhor escolha." in html


def test_contains_weights():
    html = generate_html_report("x", _model(), [_scored("A", 70)], "ok")
    assert "footfall" in html.lower() or "fluxo" in html.lower()


def test_no_property_section_when_prop_ranked_none():
    html = generate_html_report("x", _model(), [_scored("A", 70)], "ok",
                                selected_area=None, prop_ranked=None)
    assert "Imóveis" not in html


def test_property_section_present_when_prop_ranked_supplied():
    from pontocerto.properties import Property, ScoredProperty
    from pontocerto.models import SignalScores
    prop = Property(id="fl-01", area="Faria Lima", type="loja",
                    address="Av. BFL, 100", lat=-23.56, lon=-46.69,
                    size_m2=80.0, rent_brl=10000.0, rent_per_m2=125)
    sp = ScoredProperty(property=prop,
                        signals=SignalScores(footfall=80, demographics=70,
                                            competition=60, context_fit=50),
                        composite=65.0)
    html = generate_html_report("x", _model(), [_scored("Faria Lima", 87)], "ok",
                                selected_area="Faria Lima", prop_ranked=[sp])
    assert "Faria Lima" in html
    assert "Av. BFL, 100" in html
    assert "10" in html  # part of rent R$10000


def test_valid_utf8_portuguese_chars():
    html = generate_html_report("padaria artesanal", _model(),
                                [_scored("Higienópolis", 75)], "Higienópolis vence.")
    html.encode("utf-8")  # must not raise


def test_zoning_badge_colour_in_html_when_present():
    from pontocerto.zoning import ZoningAssessment
    sc = _scored("Faria Lima", 80)
    sc_with_zone = sc.model_copy(update={"zoning": ZoningAssessment(
        zone_code="ZM", zone_name="Zona Mista", tier="media", feasibility="permitido")})
    html = generate_html_report("x", _model(), [sc_with_zone], "ok")
    assert "#2d7d2d" in html   # permitido = green
    assert "ZM" in html
```

- [ ] **Step 2: Run to confirm fails**

```bash
cd /home/marco_note/tmp/Lastro
. .venv/bin/activate
pytest tests/test_report.py -v 2>&1 | head -20
```
Expected: FAIL `ModuleNotFoundError: pontocerto.report`

- [ ] **Step 3: Implement `pontocerto/report.py`**

```python
"""Self-contained HTML report generator for PontoCerto analyses.

Pure function — no I/O, no Streamlit dependency.
"""
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .models import ScoringModel, ScoredCandidate
    from .properties import ScoredProperty

_ZONING_COLOURS = {
    "permitido":       "#2d7d2d",
    "restrito":        "#b36a00",
    "não permitido":   "#b30000",
}

_CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: system-ui, -apple-system, sans-serif; font-size: 15px;
       line-height: 1.6; color: #1a1a1a; background: #f9f9f9; padding: 2rem; }
.container { max-width: 860px; margin: 0 auto; background: #fff;
             border: 1px solid #e0e0e0; border-radius: 12px;
             padding: 2rem 2.5rem; }
h1  { font-size: 1.5rem; font-weight: 700; margin-bottom: .25rem; }
h2  { font-size: 1.1rem; font-weight: 600; margin: 1.75rem 0 .75rem;
      padding-bottom: .35rem; border-bottom: 1px solid #e8e8e8; }
.subtitle { color: #666; font-size: .9rem; }
.meta { font-size: .85rem; color: #555; margin: .75rem 0; }
.rationale { background: #f0f4ff; border-left: 3px solid #4a7aff;
             padding: .6rem .9rem; border-radius: 0 6px 6px 0;
             font-size: .9rem; margin: .5rem 0 1rem; }
table { width: 100%; border-collapse: collapse; font-size: .9rem; }
th    { text-align: left; padding: .5rem .75rem; background: #f3f3f3;
        font-weight: 600; border-bottom: 2px solid #ddd; }
td    { padding: .5rem .75rem; border-bottom: 1px solid #eeeeee; vertical-align: top; }
tr:first-child td { font-weight: 600; }
.score { font-size: 1.1rem; font-weight: 700; }
.badge { display: inline-block; color: #fff; padding: 1px 8px;
         border-radius: 10px; font-size: .8rem; white-space: nowrap; }
.weights { display: flex; gap: .5rem; flex-wrap: wrap; margin: .5rem 0; }
.weight-chip { background: #e8edf8; border-radius: 20px;
               padding: 2px 10px; font-size: .82rem; }
.verdict { background: #f0fff4; border: 1px solid #b7e3c4;
           border-radius: 8px; padding: .75rem 1rem; margin: 1rem 0; }
.footer { margin-top: 2rem; padding-top: 1rem; border-top: 1px solid #e8e8e8;
          font-size: .78rem; color: #999; }
"""


def _badge(feasibility: str) -> str:
    colour = _ZONING_COLOURS.get(feasibility, "#555")
    return (f'<span class="badge" style="background:{colour}">'
            f'{feasibility}</span>')


def _zone_cell(zoning) -> str:
    if zoning is None:
        return "—"
    return f'<b>{zoning.zone_code}</b> {_badge(zoning.feasibility)}'


def generate_html_report(
    description: str,
    model: "ScoringModel",
    ranked: "list[ScoredCandidate]",
    verdict: str,
    selected_area: str | None = None,
    prop_ranked: "list[ScoredProperty] | None" = None,
) -> str:
    """Return a self-contained UTF-8 HTML string of the analysis report."""
    ts = datetime.now().strftime("%d/%m/%Y %H:%M")

    # ── Weights section ───────────────────────────────────────────────────────
    weight_chips = "".join(
        f'<span class="weight-chip">{k} {int(v * 100)}%</span>'
        for k, v in model.weights.items())

    # ── Area ranking table ────────────────────────────────────────────────────
    rows_html = ""
    for i, sc in enumerate(ranked):
        zc = _zone_cell(sc.zoning)
        rows_html += (
            f"<tr>"
            f"<td>{i+1}</td>"
            f"<td>{sc.candidate.name}</td>"
            f'<td class="score">{round(sc.composite)}</td>'
            f"<td>{round(sc.signals.footfall)}</td>"
            f"<td>{round(sc.signals.demographics)}</td>"
            f"<td>{round(sc.signals.competition)}</td>"
            f"<td>{round(sc.signals.context_fit)}</td>"
            f"<td>{zc}</td>"
            f"</tr>\n"
        )

    area_table = f"""
<table>
  <thead>
    <tr>
      <th>#</th><th>Área</th><th>Nota</th>
      <th>Fluxo</th><th>Demo</th><th>Conc.</th><th>Ctx</th><th>Zoneamento</th>
    </tr>
  </thead>
  <tbody>{rows_html}</tbody>
</table>"""

    # ── Optional property section ─────────────────────────────────────────────
    prop_section = ""
    if prop_ranked and selected_area:
        prop_rows = ""
        for i, sp in enumerate(prop_ranked):
            p = sp.property
            zc = _zone_cell(sp.zoning)
            prop_rows += (
                f"<tr>"
                f"<td>{i+1}</td>"
                f"<td>{p.type.replace('_', ' ').title()}</td>"
                f"<td>{p.address}</td>"
                f'<td class="score">{round(sp.composite)}</td>'
                f"<td>{zc}</td>"
                f"<td>R$ {p.rent_brl:,.0f}</td>"
                f"<td>{p.size_m2:.0f} m²</td>"
                f"<td>R$ {p.rent_per_m2}/m²</td>"
                f"</tr>\n"
            )
        prop_section = f"""
<h2>Imóveis em {selected_area}</h2>
<table>
  <thead>
    <tr><th>#</th><th>Tipo</th><th>Endereço</th><th>Nota</th>
        <th>Zoneamento</th><th>Aluguel/mês</th><th>Área</th><th>R$/m²</th></tr>
  </thead>
  <tbody>{prop_rows}</tbody>
</table>
<p class="meta">⚠️ Imóveis sintéticos para demonstração — dados estimados.</p>"""

    # ── Assemble ──────────────────────────────────────────────────────────────
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>PontoCerto · {model.business_type}</title>
  <style>{_CSS}</style>
</head>
<body>
<div class="container">

  <h1>PontoCerto · Análise de Localização Comercial</h1>
  <p class="subtitle">Gerado em {ts}</p>

  <h2>Negócio analisado</h2>
  <p class="meta"><b>Descrição:</b> {description}</p>
  <p class="meta"><b>Tipo inferido:</b> {model.business_type}</p>
  <p class="meta"><b>Persona-alvo:</b> {model.target_persona.summary}</p>
  <p class="meta"><b>Raio de captação:</b> {model.catchment_radius_m} m ·
     <b>Concorrência:</b> {model.competition_stance}</p>
  <div class="weights">{weight_chips}</div>
  {f'<div class="rationale">{model.rationale}</div>' if model.rationale else ""}

  <h2>Ranking de áreas</h2>
  {area_table}

  <h2>Veredito</h2>
  <div class="verdict">{verdict}</div>

  {prop_section}

  <div class="footer">
    Dados: OpenStreetMap, IBGE Censo 2022, Geosampa LPUOS Lei 18.177/2024. ·
    Scores são estimativas baseadas em proxies de dados abertos, não em
    informações proprietárias de tráfego ou renda.
  </div>

</div>
</body>
</html>"""
```

- [ ] **Step 4: Run to confirm pass**

```bash
pytest tests/test_report.py -v
```
Expected: PASS (11 tests)

Full suite:
```bash
pytest tests/ -q
```
Expected: 146 tests pass (135 existing + 11 new)

- [ ] **Step 5: Commit**

```bash
git add pontocerto/report.py tests/test_report.py
git commit -m "feat: add generate_html_report() pure function + tests"
```

---

## Task 2: URL query-param integration in `app.py`

**Files:**
- Modify: `app.py`

UI is manually verified. No new unit tests (Streamlit widget interactions are not unit-testable).

- [ ] **Step 1: Read `app.py` first**

The file is 251 lines. Key locations:
- Line 13: last existing import — add `generate_html_report` import here
- Lines 35–44: `ds, candidates = _data()` + sidebar widgets — add URL param reading before the sidebar defaults
- Line 47: `if go:` block — extend to also handle `_autorun`
- Lines 69–71: `st.session_state["results"] = …` — write `st.query_params` here
- Lines 238–249: end of property section — add export expander just before line 250 (`else:`)

- [ ] **Step 2: Add import**

After line 13 (`from pontocerto.properties import rank_properties`), add:

```python
from pontocerto.report import generate_html_report
```

- [ ] **Step 3: Read URL params and set sidebar defaults**

Between the `by_name = …` line (line 36) and the `# ── Sidebar` comment (line 38), insert:

```python
# ── URL query-param defaults (shareable links) ────────────────────────────────
_qp = st.query_params
_qp_desc    = _qp.get("desc", "")
_qp_areas   = [a.strip() for a in _qp.get("areas", "").split(",")
               if a.strip() in by_name]
_qp_radius  = int(_qp.get("radius", 0)) or 0
if _qp_desc and len(_qp_areas) >= 2 and "results" not in st.session_state:
    st.session_state["_autorun"] = True
```

- [ ] **Step 4: Apply URL defaults to sidebar widgets**

Change the three sidebar widget definitions (lines 40–44) to use the URL param values as defaults when present:

```python
desc = st.sidebar.text_area(
    "Descreva seu negócio",
    value=_qp_desc or "cafeteria artesanal onde profissionais possam trabalhar")
picked = st.sidebar.multiselect(
    "Candidatos", list(by_name),
    default=_qp_areas if _qp_areas else list(by_name)[:3])
radius = st.sidebar.slider(
    "Raio de captação (m)", 150, 1500,
    value=_qp_radius if 150 <= _qp_radius <= 1500 else 500, step=50)
go = st.sidebar.button("Analisar", type="primary")
```

- [ ] **Step 5: Extend the analysis trigger to handle `_autorun`**

Change line 47 from:
```python
if go:
```
to:
```python
if go or st.session_state.pop("_autorun", False):
```

- [ ] **Step 6: Write URL params when analysis runs**

Inside the `if go or …:` block, after `st.session_state["results"] = {…}` (currently line 69–71), add:

```python
    # Write inputs to URL so this analysis is shareable
    st.query_params["desc"] = desc
    st.query_params["areas"] = ",".join(picked)
    st.query_params["radius"] = str(radius)
```

- [ ] **Step 7: Add the export expander**

Just before the final `else:` clause (line 250: `else:`), add the export section.
Find the exact location by looking for the `scroll_to_props` block which ends around line 249.
Insert after that block, before `else:`:

```python
    # ── Export / Share ─────────────────────────────────────────────────────────
    st.divider()
    with st.expander("📤 Exportar / Compartilhar"):
        st.caption(
            "**Compartilhar:** copie a URL do seu navegador — ela já contém "
            "os parâmetros desta análise e abrirá os mesmos resultados.")

        # Collect optional property data if a drill-down is in progress
        _sel_area = st.session_state.get("selected_prop_area") or \
                    (area_names[default_idx] if ds.properties is not None else None)
        _prop_data = None
        if _sel_area and ds.properties is not None:
            _prop_data = _rank_props(_sel_area, desc, config.llm_provider())

        _html = generate_html_report(
            description=desc,
            model=model,
            ranked=ranked,
            verdict=verdict,
            selected_area=_sel_area,
            prop_ranked=_prop_data,
        )
        st.download_button(
            label="⬇ Baixar relatório HTML",
            data=_html.encode("utf-8"),
            file_name=f"pontocerto-{model.business_type.replace(' ', '-')}.html",
            mime="text/html",
        )
```

NOTE: `area_names` and `default_idx` are defined in the property drill-down section (they exist in scope when `ds.properties is not None`). If `ds.properties is None`, `_sel_area` will be `None` and the report will have no property section — that's correct.

- [ ] **Step 8: Syntax check**

```bash
python -c "import ast; ast.parse(open('app.py').read()); print('Syntax OK')"
```
Expected: `Syntax OK`

- [ ] **Step 9: Smoke test**

```bash
. .venv/bin/activate
python -c "
from pontocerto.data_loader import load_dataset, load_candidates
from pontocerto.defaults import build_model_safe
from pontocerto.engine import score_candidates
from pontocerto.providers.mock import MockProvider
from pontocerto.report import generate_html_report

ds = load_dataset('data/cache')
cands = load_candidates('data/candidates.json')[:4]
model = build_model_safe(MockProvider(), 'cafeteria artesanal')
ranked = score_candidates(cands, model, ds)
html = generate_html_report('cafeteria artesanal', model, ranked, 'Faria Lima vence.')
assert '<!DOCTYPE html' in html
assert 'cafeteria' in html.lower()
assert all(c.name in html for c in cands)
print('Smoke OK — report', len(html), 'bytes')
" 2>&1 | grep -v "Warning\|warn\|Future"
```
Expected: `Smoke OK — report NNNN bytes`

- [ ] **Step 10: Run full test suite**

```bash
pytest tests/ -q
```
Expected: 146/146 pass.

- [ ] **Step 11: Commit**

```bash
git add app.py
git commit -m "feat: shareable URL via query params + export HTML report button"
```

---

## Self-review (completed during planning)

**Spec coverage:**
- §3 Shareable URL (encoding, loading, _autorun, caption) → Task 2 steps 3–6 ✅
- §4 `generate_html_report` signature + all report sections → Task 1 step 3 ✅
- §4 Zoning badge colours → `_ZONING_COLOURS` + `_badge()` in report.py ✅
- §5 App integration (import, query params, expander, download button) → Task 2 ✅
- §6 Error handling (unknown area names dropped, missing fields handled) → Task 2 step 3 (`if a.strip() in by_name`) + Task 1 (conditional `prop_section`) ✅
- §7 Testing → Task 1 (11 tests) ✅
- §8 Non-goals (no PDF, no JS in report) → report.py uses inline CSS only, no `<script>` ✅

**Placeholder scan:** No TBD/TODO anywhere. All code blocks are complete. ✅

**Type consistency:** `generate_html_report` signature is identical in Task 1 (definition), Task 1 (tests), and Task 2 (call site). ✅

**Known scope edge:** The export expander references `area_names` and `default_idx` which are only defined inside `if ds.properties is not None:`. If that block doesn't execute (no properties parquet), `_sel_area` stays `None` via `st.session_state.get("selected_prop_area")` fallback, which is safe. ✅
