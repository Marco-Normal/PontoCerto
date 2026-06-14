import math
from pontocerto.demographics import IPVS_TO_INCOME_BRL, ipvs_income

def test_mapping_covers_all_six_groups():
    assert set(IPVS_TO_INCOME_BRL.keys()) == {1, 2, 3, 4, 5, 6}

def test_values_are_positive():
    assert all(v > 0 for v in IPVS_TO_INCOME_BRL.values())

def test_values_decrease_as_vulnerability_increases():
    # IPVS 1 = lowest vulnerability = highest income
    incomes = [IPVS_TO_INCOME_BRL[k] for k in sorted(IPVS_TO_INCOME_BRL)]
    assert incomes == sorted(incomes, reverse=True)

def test_ipvs_income_maps_known_code():
    assert ipvs_income(1) == 7000.0
    assert ipvs_income(6) == 700.0

def test_ipvs_income_float_code():
    # shapefile stores cd_indice_ as float
    assert ipvs_income(3.0) == 2500.0

def test_ipvs_income_nan_returns_fallback():
    assert ipvs_income(float("nan")) == 2500.0

def test_ipvs_income_none_returns_fallback():
    assert ipvs_income(None) == 2500.0

def test_ipvs_income_unknown_code_returns_fallback():
    assert ipvs_income(99) == 2500.0


def test_ipvs_income_code_2():
    assert ipvs_income(2) == 4500.0

def test_ipvs_income_code_4():
    assert ipvs_income(4) == 1700.0

def test_ipvs_income_code_5():
    assert ipvs_income(5) == 1100.0

def test_ipvs_income_zero_returns_fallback():
    assert ipvs_income(0) == 2500.0

def test_ipvs_income_negative_returns_fallback():
    assert ipvs_income(-1) == 2500.0

def test_ipvs_income_string_numeric():
    # Shapefiles sometimes return values as strings
    assert ipvs_income("3") == 2500.0

def test_ipvs_income_non_numeric_string_returns_fallback():
    assert ipvs_income("N/A") == 2500.0
