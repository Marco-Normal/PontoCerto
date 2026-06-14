import streamlit as st
import streamlit.components.v1 as components
import pydeck as pdk
from pontocerto import config  # loads .env on import
from pontocerto.data_loader import load_dataset, load_candidates
from pontocerto.providers.factory import get_provider
from pontocerto.defaults import build_model_safe
from pontocerto.engine import score_candidates
from pontocerto.models import ScoringModel
from pontocerto.obs import configure_logging
from pontocerto.explain import explain_signals, competition_hint, SCORE_NOTE
from pontocerto.zoning import DISCLAIMER as ZONING_DISCLAIMER
from pontocerto.properties import rank_properties
from pontocerto.comparison import compare_areas, SIGNAL_LABELS
from pontocerto.report import generate_html_report

configure_logging()
st.set_page_config(page_title="PontoCerto", layout="wide")

@st.cache_resource
def _data():
    return load_dataset("data/cache"), load_candidates("data/candidates.json")

@st.cache_data(show_spinner="Analisando com IA…")
def _build_model(description: str, provider_name: str) -> ScoringModel:
    """Cache AI model per description + provider. Slider re-runs skip LLM."""
    return build_model_safe(get_provider(), description)

@st.cache_data(show_spinner="Buscando imóveis…")
def _rank_props(area_name: str, description: str, provider_name: str):
    """Cache property rankings per (area, description, provider)."""
    area = by_name[area_name]
    # Re-derive model from cache so we don't close over a non-hashable
    model = _build_model(description, provider_name)
    return rank_properties(area, model, ds)

def _render_comparison(comp, model) -> None:
    """Render the side-by-side area comparison (layout A: delta cards)."""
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
            st.progress(min(1.0, sig.score_a / 100), text=f"{sig.score_a:.0f}")
        with c_b:
            st.progress(min(1.0, sig.score_b / 100), text=f"{sig.score_b:.0f}")
        with c_winner:
            if sig.winner == "a":
                st.markdown("**A ↑**")
            elif sig.winner == "b":
                st.markdown("**B ↑**")
            else:
                st.markdown("—")

    # ── Zoning row ────────────────────────────────────────────────────────────
    za = comp.area_a.zoning
    zb = comp.area_b.zoning
    if za or zb:
        st.markdown("---")
        col_za, col_zb = st.columns(2)
        _zcolors = {"permitido": "#2d7d2d", "restrito": "#b36a00",
                    "não permitido": "#b30000"}
        with col_za:
            if za:
                c = _zcolors.get(za.feasibility, "#555")
                st.markdown(
                    f'<span style="background:{c};color:white;padding:2px 8px;'
                    f'border-radius:8px;font-size:.8rem">'
                    f'🏙 {za.zone_code} · {za.feasibility}</span>',
                    unsafe_allow_html=True)
                st.caption(za.zone_name)
        with col_zb:
            if zb:
                c = _zcolors.get(zb.feasibility, "#555")
                st.markdown(
                    f'<span style="background:{c};color:white;padding:2px 8px;'
                    f'border-radius:8px;font-size:.8rem">'
                    f'🏙 {zb.zone_code} · {zb.feasibility}</span>',
                    unsafe_allow_html=True)
                st.caption(zb.zone_name)

    # ── Summary ───────────────────────────────────────────────────────────────
    st.info(f"⚖️ {comp.summary}")


ds, candidates = _data()
by_name = {c.name: c for c in candidates}

# ── URL query-param defaults (shareable links) ────────────────────────────────
_qp = st.query_params
_qp_desc   = _qp.get("desc", "")
_qp_areas  = [a.strip() for a in _qp.get("areas", "").split(",")
              if a.strip() in by_name]
_qp_radius = int(_qp.get("radius", 0)) or 0
if _qp_desc and len(_qp_areas) >= 2 and "results" not in st.session_state:
    st.session_state["_autorun"] = True

# ── Sidebar ────────────────────────────────────────────────────────────────────
st.sidebar.title("PontoCerto")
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

# ── Compute & persist results in session state ─────────────────────────────────
if go or st.session_state.pop("_autorun", False):
    if len(picked) < 2:
        st.warning("Escolha pelo menos 2 candidatos.")
        st.stop()
    chosen = [by_name[n] for n in picked]
    model = _build_model(desc, config.llm_provider())
    model = model.model_copy(update={"catchment_radius_m": int(radius)})
    ranked = score_candidates(chosen, model, ds)
    if ds.zoning is not None:
        from pontocerto.zoning import assess_zoning
        from pontocerto.geo import make_point_metric
        ranked = [
            sc.model_copy(update={"zoning": assess_zoning(
                make_point_metric(sc.candidate.lat, sc.candidate.lon),
                ds.zoning, model.zoning_intensity)})
            for sc in ranked
        ]
    try:
        verdict = get_provider().verdict(ranked, model)
    except Exception:
        verdict = f"{ranked[0].candidate.name} lidera ({ranked[0].composite:.0f}/100) para {model.business_type}."

    st.session_state["results"] = {
        "model": model, "ranked": ranked, "verdict": verdict, "desc": desc,
    }
    # Write inputs to URL so this analysis is shareable
    st.query_params["desc"] = desc
    st.query_params["areas"] = ",".join(picked)
    st.query_params["radius"] = str(radius)

# ── Render (survives map-click reruns via session state) ───────────────────────
if "results" in st.session_state:
    res = st.session_state["results"]
    model: ScoringModel = res["model"]
    ranked = res["ranked"]
    verdict: str = res["verdict"]
    desc: str = res["desc"]

    p = model.target_persona
    st.info(f"🧠 **Como a IA leu seu negócio** — {p.summary}  ·  raio {model.catchment_radius_m} m")
    if model.rationale:
        st.caption(f"**Por que estes pesos:** {model.rationale}")
    st.caption("Pesos: " + " · ".join(f"{k} {int(v * 100)}%" for k, v in model.weights.items()))
    st.caption(SCORE_NOTE)
    with st.expander("ℹ️ O que cada nota significa"):
        for text in explain_signals(model).values():
            st.markdown(f"- {text}")

    hint = competition_hint(model)
    left, right = st.columns([1.2, 1])
    with left:
        # Pre-round scores — pydeck tooltips don't support Python format specs
        rows = [{"name": s.candidate.name, "lat": s.candidate.lat, "lon": s.candidate.lon,
                 "score": round(s.composite), "rank": i + 1,
                 "rank_str": str(i + 1)} for i, s in enumerate(ranked)]
        area_scatter = pdk.Layer("ScatterplotLayer", rows, id="areas-layer",
                                 get_position="[lon, lat]",
                                 get_radius="200 + score*4",
                                 get_fill_color="[20, 120+score, 80]",
                                 pickable=True)
        area_labels = pdk.Layer("TextLayer", rows,
                                get_position="[lon, lat]",
                                get_text="rank_str",
                                get_size=18,
                                get_color=[255, 255, 255, 255],
                                get_alignment_baseline="'center'",
                                get_text_anchor="'middle'")
        view = pdk.ViewState(latitude=rows[0]["lat"], longitude=rows[0]["lon"], zoom=11)
        area_event = st.pydeck_chart(
            pdk.Deck(layers=[area_scatter, area_labels], initial_view_state=view,
                     tooltip={"text": "#{rank} {name}\nNota: {score}\nClique para ver imóveis"}),
            on_select="rerun",
            selection_mode="single-object",
            key="area_map")

        # Extract clicked area name (if any); map click also triggers scroll
        clicked_area: str | None = None
        if area_event and area_event.selection and area_event.selection.objects:
            objs = area_event.selection.objects.get("areas-layer", [])
            if objs:
                clicked_area = objs[0].get("name")
                st.session_state["scroll_to_props"] = True

    with right:
        for i, s in enumerate(ranked):
            _c_name, _c_btn = st.columns([0.85, 0.15])
            with _c_name:
                st.markdown(f"**{i + 1} · {s.candidate.name}** — {s.composite:.0f}/100")
            with _c_btn:
                if st.button("🏢", key=f"prop_btn_{i}",
                             help=f"Ver imóveis em {s.candidate.name}"):
                    st.session_state["selected_prop_area"] = s.candidate.name
                    st.session_state["scroll_to_props"] = True
                    st.rerun()
            if s.zoning:
                f_val = s.zoning.feasibility
                color = {"permitido": "#2d7d2d", "restrito": "#b36a00",
                         "não permitido": "#b30000"}.get(f_val, "#555")
                st.markdown(
                    f'<span style="background:{color};color:white;padding:2px 10px;'
                    f'border-radius:10px;font-size:.8rem;font-weight:500">'
                    f'🏙 {s.zoning.zone_code} · {f_val}</span>',
                    unsafe_allow_html=True)
                st.caption(f"{s.zoning.zone_name} — {ZONING_DISCLAIMER}")
            st.progress(min(1.0, s.signals.footfall / 100), text=f"Fluxo {s.signals.footfall:.0f}")
            st.progress(min(1.0, s.signals.demographics / 100), text=f"Demografia {s.signals.demographics:.0f}")
            st.progress(min(1.0, s.signals.competition / 100),
                        text=f"Concorrência ({hint}) {s.signals.competition:.0f}")
            st.progress(min(1.0, s.signals.context_fit / 100), text=f"Contexto {s.signals.context_fit:.0f}")
    st.success(f"**Veredito:** {verdict}")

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

    # ── Property drill-down ────────────────────────────────────────────────────
    if ds.properties is not None:
        st.divider()
        st.markdown('<div id="pontocerto-properties"></div>', unsafe_allow_html=True)
        st.subheader("🏢 Explorar imóveis")
        area_names = [s.candidate.name for s in ranked]

        # Determine default: button click > map click > first area
        _override = st.session_state.pop("selected_prop_area", None)
        _default = _override or clicked_area
        default_idx = area_names.index(_default) if _default in area_names else 0
        if _default:
            st.caption(f"📍 Área selecionada: **{_default}**")

        selected_area_name = st.selectbox(
            "Ver imóveis disponíveis em:", area_names,
            index=default_idx,
            help="Selecione uma área ou clique num ponto do mapa acima")

        prop_ranked = _rank_props(selected_area_name, desc, config.llm_provider())
        selected_area = by_name[selected_area_name]

        if not prop_ranked:
            st.info("Nenhum imóvel sintético nesta área.")
        else:
            # Zoomed map with numbered pins — pre-round score for tooltip
            prop_rows = [{"rank": i + 1, "name": p.property.address,
                          "lat": p.property.lat, "lon": p.property.lon,
                          "score": round(p.composite),
                          "rank_str": str(i + 1)}
                         for i, p in enumerate(prop_ranked)]
            prop_scatter = pdk.Layer("ScatterplotLayer", prop_rows,
                                     get_position="[lon, lat]",
                                     get_radius=60,
                                     get_fill_color="[255, 140, 0, 220]",
                                     pickable=True)
            prop_labels = pdk.Layer("TextLayer", prop_rows,
                                    get_position="[lon, lat]",
                                    get_text="rank_str",
                                    get_size=14,
                                    get_color=[255, 255, 255, 255],
                                    get_alignment_baseline="'center'",
                                    get_text_anchor="'middle'")
            pview = pdk.ViewState(latitude=selected_area.lat, longitude=selected_area.lon,
                                  zoom=14)
            st.pydeck_chart(pdk.Deck(layers=[prop_scatter, prop_labels],
                                     initial_view_state=pview,
                                     tooltip={"text": "#{rank} {name}\nNota: {score}"}))

            # Score-led property cards (style A)
            for i, sp in enumerate(prop_ranked):
                p = sp.property
                score_color = "#34c759" if i == 0 else "inherit"

                col_rank, col_info = st.columns([0.15, 0.85])
                with col_rank:
                    st.markdown(
                        f'<div style="font-size:1.6rem;font-weight:700;'
                        f'color:{score_color};text-align:center;padding-top:.4rem">'
                        f'{sp.composite:.0f}</div>',
                        unsafe_allow_html=True)
                with col_info:
                    st.markdown(f"**{i+1} · {p.type.replace('_', ' ').title()}**")
                    st.caption(p.address)
                    if sp.zoning:
                        fv = sp.zoning.feasibility
                        col = {"permitido": "#2d7d2d", "restrito": "#b36a00",
                               "não permitido": "#b30000"}.get(fv, "#555")
                        st.markdown(
                            f'<span style="background:{col};color:white;padding:1px 8px;'
                            f'border-radius:8px;font-size:.75rem">'
                            f'🏙 {sp.zoning.zone_code} · {fv}</span>',
                            unsafe_allow_html=True)
                    st.markdown(
                        f"R\\$ **{p.rent_brl:,.0f}**/mês · "
                        f"{p.size_m2:.0f} m² · "
                        f"R\\$ {p.rent_per_m2}/m²")
                    # ── Why this property ranks here ──────────────────────────
                    with st.expander("📊 Por que esta nota?"):
                        st.progress(min(1.0, sp.signals.footfall / 100),
                                    text=f"Fluxo {sp.signals.footfall:.0f}")
                        st.progress(min(1.0, sp.signals.demographics / 100),
                                    text=f"Demografia {sp.signals.demographics:.0f}")
                        st.progress(min(1.0, sp.signals.competition / 100),
                                    text=f"Concorrência ({hint}) {sp.signals.competition:.0f}")
                        st.progress(min(1.0, sp.signals.context_fit / 100),
                                    text=f"Contexto {sp.signals.context_fit:.0f}")
                st.divider()

            st.caption(
                "⚠️ Imóveis sintéticos para demonstração — gerados a partir de "
                "pontos reais de POIs do OpenStreetMap com atributos estimados. "
                "Fonte real plugável via PropertyProvider.")

        # Scroll to properties section when triggered by map click or 🏢 button
        if st.session_state.pop("scroll_to_props", False):
            components.html("""
            <script>
            setTimeout(function() {
                try {
                    var el = window.parent.document.getElementById('pontocerto-properties');
                    if (el) { el.scrollIntoView({behavior: 'smooth', block: 'start'}); }
                } catch(e) {}
            }, 120);
            </script>
            """, height=0)

    # ── Export / Share ─────────────────────────────────────────────────────────
    st.divider()
    with st.expander("📤 Exportar / Compartilhar"):
        st.caption(
            "**Compartilhar:** copie a URL do seu navegador — ela já contém "
            "os parâmetros desta análise e abrirá os mesmos resultados.")

        _sel_area = st.session_state.get("selected_prop_area")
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
else:
    st.write("Descreva o negócio, escolha 2–4 candidatos e clique **Analisar**.")
