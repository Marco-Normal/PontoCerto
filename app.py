import streamlit as st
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

configure_logging()
st.set_page_config(page_title="PontoCerto", layout="wide")

@st.cache_resource
def _data():
    return load_dataset("data/cache"), load_candidates("data/candidates.json")

@st.cache_data(show_spinner="Analisando com IA…")
def _build_model(description: str, provider_name: str) -> ScoringModel:
    """Cache AI model per description + provider. Slider re-runs skip LLM."""
    return build_model_safe(get_provider(), description)

ds, candidates = _data()
by_name = {c.name: c for c in candidates}

st.sidebar.title("PontoCerto")
desc = st.sidebar.text_area("Descreva seu negócio",
                            "cafeteria artesanal onde profissionais possam trabalhar")
picked = st.sidebar.multiselect("Candidatos", list(by_name), default=list(by_name)[:3])
radius = st.sidebar.slider("Raio de captação (m)", 150, 1500, 500, step=50)
go = st.sidebar.button("Analisar", type="primary")

if go:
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
        rows = [{"name": s.candidate.name, "lat": s.candidate.lat, "lon": s.candidate.lon,
                 "score": s.composite, "rank": i + 1} for i, s in enumerate(ranked)]
        layer = pdk.Layer("ScatterplotLayer", rows, get_position="[lon, lat]",
                          get_radius="200 + score*4", get_fill_color="[20, 120+score, 80]",
                          pickable=True)
        view = pdk.ViewState(latitude=rows[0]["lat"], longitude=rows[0]["lon"], zoom=11)
        st.pydeck_chart(pdk.Deck(layers=[layer], initial_view_state=view,
                                 tooltip={"text": "#{rank} {name}\n{score}"}))
    with right:
        for i, s in enumerate(ranked):
            st.markdown(f"**{i + 1} · {s.candidate.name}** — {s.composite:.0f}/100")

            # Zoning badge (only shown when zoning data is loaded)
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
else:
    st.write("Descreva o negócio, escolha 2–4 candidatos e clique **Analisar**.")
