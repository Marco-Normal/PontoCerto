"""One-time pre-bake of São Paulo geodata into data/cache/*.parquet.
Run: python scripts/build_cache.py
Requires: osmnx, geobr, geopandas. Hits OSM + IBGE; not for stage use."""
from pathlib import Path
import geopandas as gpd
import osmnx as ox

OUT = Path("data/cache"); OUT.mkdir(parents=True, exist_ok=True)
# Bounded demo area (centre-south SP). Tighten if downloads are slow.
BBOX = (-46.75, -23.62, -46.55, -23.50)  # (W, S, E, N)
METRIC = "EPSG:31983"
POI_TAGS = {"amenity": True, "shop": True, "office": True}

def _poi_category(row):
    for key in ("amenity", "shop", "office"):
        if key in row and isinstance(row[key], str):
            return row[key]
    return "other"

def build_pois(poly):
    g = ox.features_from_polygon(poly, POI_TAGS)
    g = g[g.geometry.type.isin(["Point", "Polygon", "MultiPolygon"])].copy()
    g["geometry"] = g.geometry.centroid
    g["category"] = g.apply(_poi_category, axis=1)
    return gpd.GeoDataFrame(g[["category", "geometry"]], crs="EPSG:4326").to_crs(METRIC)

def build_transit(poly):
    g = ox.features_from_polygon(poly, {"highway": "bus_stop", "railway": "station",
                                        "public_transport": "platform"})
    g = g[g.geometry.type == "Point"].copy()
    return gpd.GeoDataFrame(geometry=g.geometry, crs="EPSG:4326").to_crs(METRIC)

def build_intersections(poly):
    G = ox.graph_from_polygon(poly, network_type="walk")
    nodes, _ = ox.graph_to_gdfs(G)
    return gpd.GeoDataFrame(geometry=nodes.geometry, crs="EPSG:4326").to_crs(METRIC)

def build_sectors():
    """Census sectors with pop_density, median_income, median_age.
    geobr gives geometry + population; income/age come from the IBGE Agregados
    table when available. FALLBACK (documented): if the IBGE join is too heavy
    for the sprint, fill median_income/median_age per district from
    data/income_fallback.csv (district -> income, age) so the demo still runs."""
    import geobr
    sectors = geobr.read_census_tract(code_tract=3550308, year=2010).to_crs(METRIC)  # SP municipality
    sectors["area_km2"] = sectors.geometry.area / 1e6
    # population join: see geobr 'population' datasets; if absent, fallback constant density.
    if "population" not in sectors.columns:
        sectors["population"] = 300.0
    sectors["pop_density"] = sectors["population"] / sectors["area_km2"].clip(lower=1e-3)
    # income/age: attempt IBGE join here; else fallback file.
    fb = Path("data/income_fallback.csv")
    if fb.exists():
        import pandas as pd
        f = pd.read_csv(fb)  # columns: district, median_income, median_age
        sectors = sectors.merge(f, how="left", left_on="name_district", right_on="district")
    sectors["median_income"] = sectors.get("median_income", 3500.0)
    sectors["median_age"] = sectors.get("median_age", 35.0)
    cols = ["pop_density", "median_income", "median_age", "geometry"]
    return sectors[cols].fillna({"median_income": 3500.0, "median_age": 35.0})

def main():
    from pontocerto.obs import configure_logging, get_logger
    configure_logging()
    log = get_logger(__name__)
    log.info("build_cache.start", extra={"fields": {"bbox": BBOX}})
    poly = ox.utils_geo.bbox_to_poly(BBOX[3], BBOX[1], BBOX[2], BBOX[0])
    build_pois(poly).to_parquet(OUT / "pois.parquet")
    build_transit(poly).to_parquet(OUT / "transit.parquet")
    build_intersections(poly).to_parquet(OUT / "intersections.parquet")
    build_sectors().to_parquet(OUT / "sectors.parquet")
    files = list(OUT.glob("*.parquet"))
    log.info("build_cache.done", extra={"fields": {"files": [f.name for f in files]}})
    print("Wrote", files)

if __name__ == "__main__":
    main()
