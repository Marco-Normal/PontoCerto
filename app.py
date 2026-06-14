import streamlit as st
import pydeck as pdk
from dotenv import load_dotenv
from pontocerto.data_loader import load_dataset, load_candidates
from pontocerto.providers.factory import get_provider
from pontocerto.pipeline import analyze

load_dotenv()
st.set_page_config(page_title="PontoCerto", layout="wide")

@st.cache_resource
def _data():
    return load_dataset("data/cache"), load_candidates("data/candidates.json")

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
    model, ranked, verdict = analyze(desc, chosen, ds, provider=get_provider(), radius_override=radius)

    p = model.target_persona
    st.info(f"🧠 **Como a IA leu seu negócio** — {p.summary}  ·  raio {model.catchment_radius_m} m  "
            f"·  concorrência = {model.competition_stance}")
    st.caption("Pesos: " + " · ".join(f"{k} {int(v*100)}%" for k, v in model.weights.items()))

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
            st.markdown(f"**{i+1} · {s.candidate.name}** — {s.composite:.0f}/100")
            st.progress(min(1.0, s.signals.footfall / 100), text=f"Fluxo {s.signals.footfall:.0f}")
            st.progress(min(1.0, s.signals.demographics / 100), text=f"Demografia {s.signals.demographics:.0f}")
            st.progress(min(1.0, s.signals.competition / 100), text=f"Concorrência {s.signals.competition:.0f}")
            st.progress(min(1.0, s.signals.context_fit / 100), text=f"Contexto {s.signals.context_fit:.0f}")
    st.success(f"**Veredito:** {verdict}")
else:
    st.write("Descreva o negócio, escolha 2–4 candidatos e clique **Analisar**.")
