"""IPVS (Índice Paulista de Vulnerabilidade Social) → income mapping.

Used by build_cache.py to convert per-sector vulnerability group codes from
densidade_demografica.shp (Geosampa/SMUL 2022) into estimated median monthly
household income (BRL). Group names sourced from ipvs_msp.csv (SEADE 2022).
Income estimates are approximate SEADE/IBGE SP reference brackets, suitable
for relative location scoring — not precise household income measurements.
"""
from __future__ import annotations
import math

# IPVS group code → estimated median household income (BRL/month)
# Key: cd_indice_ integer (1 = lowest vulnerability / highest income)
IPVS_TO_INCOME_BRL: dict[int, float] = {
    1: 7000.0,   # Baixíssima Vulnerabilidade
    2: 4500.0,   # Muito Baixa Vulnerabilidade
    3: 2500.0,   # Baixa Vulnerabilidade
    4: 1700.0,   # Média Vulnerabilidade
    5: 1100.0,   # Alta Vulnerabilidade
    6:  700.0,   # Muito Alta Vulnerabilidade
}

_FALLBACK_INCOME = 2500.0  # IPVS group 3 (Baixa Vulnerabilidade) — SP median


def ipvs_income(code: float | int | None) -> float:
    """Map a cd_indice_ code to median income BRL/month.

    Handles float codes (shapefile stores as float), NaN, None, and unknown
    values by returning the fallback (SP median income for IPVS group 3).
    """
    if code is None:
        return _FALLBACK_INCOME
    try:
        if math.isnan(float(code)):
            return _FALLBACK_INCOME
        return IPVS_TO_INCOME_BRL.get(int(code), _FALLBACK_INCOME)
    except (TypeError, ValueError):
        return _FALLBACK_INCOME
