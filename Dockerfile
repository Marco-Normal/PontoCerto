# PontoCerto — Streamlit geospatial app
# Base image bundles uv + Python 3.12 on Debian Bookworm (stable geopandas/GDAL wheels)
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /app

# ── Dependencies (cached layer — rebuilt only when pyproject.toml/uv.lock change) ──
COPY pyproject.toml uv.lock ./
RUN uv sync --no-dev

# ── Application source ────────────────────────────────────────────────────────
COPY pontocerto/ pontocerto/
COPY app.py ./

# ── Pre-baked geodata (baked in for zero-config deployment; ~39 MB) ────────────
# If you want to provide your own data, mount a volume at /app/data instead.
COPY data/candidates.json data/
COPY data/cache/ data/cache/

# ── Runtime ───────────────────────────────────────────────────────────────────
EXPOSE 8501

# Simple health check via Streamlit's built-in health endpoint
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')" \
    || exit 1

CMD ["uv", "run", "streamlit", "run", "app.py", \
     "--server.port=8501", \
     "--server.address=0.0.0.0", \
     "--server.headless=true"]
