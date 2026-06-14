# Export / Share Analysis — Design Spec

**Date:** 2026-06-14
**Status:** approved for implementation planning

---

## 1. Problem

An analysis done in PontoCerto lives only in the browser session. A business owner cannot:
- Send their analysis to a partner or investor for review
- Return to the same scenario later without re-entering inputs
- Produce an offline artifact to attach to a presentation or email

## 2. Solution

Two complementary capabilities, one new module:

1. **Shareable URL** — the analysis inputs are encoded into URL query parameters so anyone with the link can reload the exact same analysis.
2. **Downloadable HTML report** — a self-contained HTML file capturing the full analysis result, suitable for attaching to an email or dropping into a slide deck.

Both are served from a new `pontocerto/report.py` module plus small additions to `app.py`. Zero new package dependencies.

## 3. Shareable URL

### Encoding

When the user clicks **Analisar**, write three query parameters to `st.query_params`:

| Param | Content | Example |
|---|---|---|
| `desc` | Business description (URL-encoded string) | `cafeteria+artesanal` |
| `areas` | Comma-separated area names | `Faria+Lima,Jardins,Pinheiros` |
| `radius` | Integer radius in metres | `500` |

Streamlit handles URL-encoding automatically via `st.query_params`.

### Loading

On page load, if all three params are present:
1. Use their values as the default for the sidebar `text_area`, `multiselect`, and `slider`.
2. Set `st.session_state["_autorun"] = True` so the analysis fires immediately on the first render — the recipient sees results, not an empty form.
3. Clear `_autorun` after the analysis runs to avoid infinite reruns.

The mock provider is deterministic, so the result is stable for a given input. Anthropic will re-run but the result is semantically equivalent; the session-state results cache means it only fires once.

### UI

No explicit "copy link" button is needed — the URL in the browser address bar is the shareable link. Add a brief caption below the export expander explaining this:
> *"Para compartilhar, copie a URL do seu navegador. Ela já contém os parâmetros desta análise."*

## 4. Downloadable HTML Report

### `pontocerto/report.py` — pure function

```python
def generate_html_report(
    description: str,
    model: ScoringModel,
    ranked: list[ScoredCandidate],
    verdict: str,
    selected_area: str | None = None,
    prop_ranked: list[ScoredProperty] | None = None,
) -> str:
    """Return a self-contained UTF-8 HTML string of the analysis report."""
```

**No side effects. No I/O. Returns a `str`.**

### Report sections (in order)

1. **Header** — "PontoCerto · Análise de Localização Comercial" + generation timestamp.
2. **Negócio analisado** — business description; AI-inferred `business_type`; target persona summary; weights formatted as a horizontal bar chart (CSS only, no JS); AI rationale.
3. **Ranking de áreas** — table: rank, area name, composite score (0–100), four signal sub-scores (footfall / demografia / concorrência / contexto), zoning verdict if present (colored badge via inline `<span>` style).
4. **Veredito** — the verdict sentence from the AI/mock provider.
5. **Imóveis em [selected_area]** *(only if `prop_ranked` is provided)* — table: rank, type, address, score, zoning badge, rent, size, R$/m².
6. **Footer** — synthetic-data disclaimer + "Gerado em [date] · PontoCerto".

### Styling

Inline CSS only (no external stylesheets, no JavaScript). Clean, minimal, readable in any browser. Dark-on-light, sans-serif. The report must render correctly when opened as a local file.

### Zoning badge in HTML

```html
<span style="background:#2d7d2d;color:white;padding:2px 8px;
             border-radius:10px;font-size:.85em">ZM · permitido</span>
```
Colour mapping: `permitido` → `#2d7d2d` (green), `restrito` → `#b36a00` (orange),
`não permitido` → `#b30000` (red).

## 5. App integration (`app.py` changes)

### On analysis

```python
# After computing results, write URL params:
st.query_params["desc"] = desc
st.query_params["areas"] = ",".join(picked)
st.query_params["radius"] = str(radius)
```

### On load (before sidebar widgets)

```python
_qp = st.query_params
if "desc" in _qp and "areas" in _qp and "radius" in _qp:
    _default_desc = _qp["desc"]
    _default_areas = [a.strip() for a in _qp["areas"].split(",") if a.strip() in by_name]
    _default_radius = int(_qp.get("radius", 500))
    if "results" not in st.session_state:
        st.session_state["_autorun"] = True
```
Default values from query params override the hardcoded defaults in the sidebar widgets.

### `_autorun` trigger (inside `if go or st.session_state.pop("_autorun", False):`)

The `go` button condition is extended so the analysis fires when `_autorun` is set, consuming the flag atomically.

### Export / Share section

Below `st.success(verdict)`, add:

```python
with st.expander("📤 Exportar / Compartilhar"):
    st.caption("Para compartilhar, copie a URL do seu navegador — ela já contém os parâmetros desta análise.")
    html_bytes = generate_html_report(...).encode("utf-8")
    st.download_button(
        "⬇ Baixar relatório HTML",
        data=html_bytes,
        file_name=f"pontocerto-{model.business_type.replace(' ', '-')}.html",
        mime="text/html")
```

The report is generated with the results already in scope; if a property area was selected and `prop_ranked` is available, it is included.

## 6. Error handling

- If `areas` from URL params contains area names not in `by_name` (e.g. stale URL), unknown names are silently dropped. If the resulting list has fewer than 2 items, the form opens normally (no auto-run).
- `generate_html_report` must never raise: signal values are rounded, missing optional fields (`zoning`, `prop_ranked`) are handled with conditional rendering, and the timestamp always comes from `datetime.now()`.

## 7. Testing (`tests/test_report.py`)

Pure-function tests only (no Streamlit). The `ScoredCandidate` / `ScoredProperty` objects used in tests are constructed from existing fixtures.

- `generate_html_report` returns a non-empty string containing `<!DOCTYPE html>`.
- The HTML contains the description, `model.business_type`, and each area name from `ranked`.
- Each area's composite score appears in the HTML (rounded integer).
- Zoning badge colours appear when zoning data is present.
- Property section is absent when `prop_ranked=None`, present when supplied.
- All composite scores appear in the property section when `prop_ranked` is provided.
- Report is valid UTF-8 (no encoding errors with Portuguese characters).

## 8. Non-goals / YAGNI

- No PNG/PDF export (WeasyPrint dependency not worth it at this stage).
- No server-side URL shortening.
- No "copy link" JavaScript clipboard button — browser address bar is sufficient.
- No map image in the report — interactive pydeck maps cannot be embedded in static HTML without JS infrastructure.
- No versioning / persistence of saved reports server-side.
