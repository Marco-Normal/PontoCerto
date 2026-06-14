"""One-time pre-bake of São Paulo geodata into data/cache/*.parquet.
Run from the project root: uv run python scripts/build_cache.py
  OR: python scripts/build_cache.py  (adds project root to path automatically)
Requires: osmnx, geobr, geopandas. Hits OSM + IBGE; not for stage use.

Data sources used:
  - OpenStreetMap (via osmnx): POIs, transit, street network
  - IBGE Census 2010 (via geobr): census sectors with demographics

Noted future free sources (not yet integrated):
  - Geosampa (prefeitura.sp.gov.br): zoning + commercial estab. data (shapefile downloads)
  - CNPJ Register (dados.rfb.gov.br/CNPJ): all formal businesses geocoded by zip (heavy ETL)
  - RAIS (Ministry of Labor): formal employment density by sector/area (heavy ETL)
  - SPTrans GTFS (sptrans.com.br/desenvolvedores): complete bus network
"""
import sys
from pathlib import Path

# Allow running as `python scripts/build_cache.py` from the project root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import geopandas as gpd
import osmnx as ox

OUT = Path("data/cache"); OUT.mkdir(parents=True, exist_ok=True)

# Expanded bbox covering the full São Paulo municipality:
# Butantã (W) · Penha/Tatuapé (E) · Santana (N) · Santo Amaro (S)
BBOX = (-46.80, -23.68, -46.49, -23.46)  # (W, S, E, N)

METRIC = "EPSG:31983"

GEOSAMPA_RAW = Path("data/geosampa_raw")
ZONING_SHP = GEOSAMPA_RAW / "perimetro_zona_lei_18177_24.shp"

# POI tags — amenity + shop + office (original) plus tourism and leisure
# for richer context_fit scoring (restaurants near tourist zones, gyms
# near leisure clusters, etc.).
POI_TAGS = {
    "amenity": True,
    "shop": True,
    "office": True,
    "tourism": True,
    "leisure": True,
}


def _poi_category(row):
    for key in ("amenity", "shop", "office", "tourism", "leisure"):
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
    """All transit infrastructure: bus stops, metro/CPTM stations and
    entrances, tram stops, and public-transport platforms.

    São Paulo's metro stations are tagged in OSM as railway=station with
    station=subway; individual entrances as railway=subway_entrance.
    CPTM commuter rail: railway=station, operator=CPTM.
    Bus rapid transit (BRT) corridors: public_transport=station.
    """
    tags = {
        "highway": "bus_stop",
        "railway": ["station", "tram_stop", "subway_entrance"],
        "public_transport": ["station", "platform"],
    }
    g = ox.features_from_polygon(poly, tags)
    # Keep only point geometries; convert polygons (station buildings) to centroid
    mask_poly = g.geometry.type.isin(["Polygon", "MultiPolygon"])
    g = g.copy()
    g.loc[mask_poly, "geometry"] = g.loc[mask_poly, "geometry"].centroid
    g = g[g.geometry.type == "Point"]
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
    sectors = geobr.read_census_tract(code_tract=3550308, year=2010).to_crs(METRIC)
    sectors["area_km2"] = sectors.geometry.area / 1e6
    if "population" not in sectors.columns:
        sectors["population"] = 300.0
    sectors["pop_density"] = sectors["population"] / sectors["area_km2"].clip(lower=1e-3)
    fb = Path("data/income_fallback.csv")
    if fb.exists():
        import pandas as pd
        f = pd.read_csv(fb)
        sectors = sectors.merge(f, how="left", left_on="name_district", right_on="district")
    sectors["median_income"] = sectors.get("median_income", 3500.0)
    sectors["median_age"] = sectors.get("median_age", 35.0)
    cols = ["pop_density", "median_income", "median_age", "geometry"]
    return sectors[cols].fillna({"median_income": 3500.0, "median_age": 35.0})


def build_zoning(poly):
    """Read SP official LPUOS zoning shapefile (Lei 18.177/2024), clip to bbox.
    Returns None if shapefile not found (so the rest of build_cache still works).
    """
    from pyogrio import read_dataframe
    if not ZONING_SHP.exists():
        print(f"Zoning shapefile not found at {ZONING_SHP}, skipping.")
        return None
    # bbox filter: pyogrio accepts (minx, miny, maxx, maxy) in the file's own CRS
    # File CRS is EPSG:31983 but poly is in WGS84; convert bounds
    import pyproj
    transformer = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:31983", always_xy=True)
    minx, miny = transformer.transform(poly.bounds[0], poly.bounds[1])
    maxx, maxy = transformer.transform(poly.bounds[2], poly.bounds[3])
    gdf = read_dataframe(
        str(ZONING_SHP),
        columns=["cd_zoneame", "tx_zoneame"],
        bbox=(minx, miny, maxx, maxy),
    )
    gdf = gdf.rename(columns={"cd_zoneame": "zone_code", "tx_zoneame": "zone_name"})
    return gdf[["zone_code", "zone_name", "geometry"]].copy()


def main():
    from pontocerto.obs import configure_logging, get_logger
    configure_logging()
    log = get_logger(__name__)
    log.info("build_cache.start", extra={"fields": {"bbox": BBOX}})

    poly = ox.utils_geo.bbox_to_poly(BBOX[3], BBOX[1], BBOX[2], BBOX[0])

    log.info("build_cache.building_pois")
    build_pois(poly).to_parquet(OUT / "pois.parquet")

    log.info("build_cache.building_transit")
    build_transit(poly).to_parquet(OUT / "transit.parquet")

    log.info("build_cache.building_intersections")
    build_intersections(poly).to_parquet(OUT / "intersections.parquet")

    log.info("build_cache.building_sectors")
    build_sectors().to_parquet(OUT / "sectors.parquet")

    log.info("build_cache.building_zoning")
    zoning = build_zoning(poly)
    if zoning is not None:
        zoning.to_parquet(OUT / "zoning.parquet")
        log.info("build_cache.zoning_done", extra={"fields": {"n_polygons": len(zoning)}})
    else:
        log.warning("build_cache.zoning_skipped")

    files = list(OUT.glob("*.parquet"))
    log.info("build_cache.done", extra={"fields": {"files": [f.name for f in files]}})
    print("Wrote", files)


if __name__ == "__main__":
    main()
