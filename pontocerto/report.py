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
