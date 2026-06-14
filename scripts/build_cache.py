"""One-time pre-bake of São Paulo geodata into data/cache/*.parquet.
Run from the project root: uv run python scripts/build_cache.py
  OR: python scripts/build_cache.py  (adds project root to path automatically)
Requires: osmnx, geobr, geopandas. Hits OSM + IBGE; not for stage use.

Data sources used:
  - OpenStreetMap (via osmnx): POIs, transit, street network
  - Geosampa densidade_demografica.shp (PMSP/SMUL, 2022): census sectors
    with real population density (qt_habitan) and IPVS vulnerability index
    (cd_indice_) used as income proxy via pontocerto.demographics
  - IBGE Census 2010 via geobr: fallback if Geosampa shapefile is absent

Noted future free sources (not yet integrated):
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
DENSITY_SHP = GEOSAMPA_RAW / "densidade_demografica.shp"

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


def build_sectors(poly=None):
    """Census sectors with pop_density, median_income, median_age.

    Primary source: Geosampa densidade_demografica.shp (SMUL/PMSP, 2022).
      - pop_density  = qt_habitan × 100  (hab/ha → hab/km²)
      - median_income = IPVS cd_indice_ mapped via pontocerto.demographics
      - median_age   = 35.0 (no age data in source; kept as constant)

    Fallback: geobr census 2010 + constant income/age (original behaviour),
    used when the shapefile is absent so build_cache still works without it.
    """
    from pontocerto.demographics import ipvs_income
    if not DENSITY_SHP.exists():
        print(f"Density shapefile not found at {DENSITY_SHP}, falling back to geobr.")
        return _build_sectors_geobr()

    from pyogrio import read_dataframe
    import pyproj
    # Convert WGS84 bbox to EPSG:31983 for pyogrio bbox filter
    transformer = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:31983", always_xy=True)
    if poly is not None:
        minx, miny = transformer.transform(poly.bounds[0], poly.bounds[1])
        maxx, maxy = transformer.transform(poly.bounds[2], poly.bounds[3])
        bbox = (minx, miny, maxx, maxy)
    else:
        bbox = None

    gdf = read_dataframe(
        str(DENSITY_SHP),
        columns=["qt_habitan", "cd_indice_"],
        bbox=bbox,
    )
    gdf["pop_density"] = gdf["qt_habitan"].fillna(0.0) * 100.0  # hab/ha → hab/km²
    gdf["median_income"] = gdf["cd_indice_"].apply(ipvs_income)
    gdf["median_age"] = 35.0
    return gdf[["pop_density", "median_income", "median_age", "geometry"]].copy()


def _build_sectors_geobr():
    """Fallback: geobr 2010 census sectors with constant income/age."""
    import geobr
    sectors = geobr.read_census_tract(code_tract=3550308, year=2010).to_crs(METRIC)
    sectors["area_km2"] = sectors.geometry.area / 1e6
    if "population" not in sectors.columns:
        sectors["population"] = 300.0
    sectors["pop_density"] = sectors["population"] / sectors["area_km2"].clip(lower=1e-3)
    from pathlib import Path as _Path
    fb = _Path("data/income_fallback.csv")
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


def build_properties(_poly, pois_gdf, sectors_gdf, candidates_path, seed=42):
    # _poly is reserved for future bbox-filtered reads; not yet used
    """Generate synthetic commercial property listings anchored to real OSM POI points.

    For each candidate area: sample commercial POIs within its catchment,
    anchor one synthetic listing per POI (6-12 per area), derive rent from
    the area's real median income. Deterministic via fixed seed.

    Returns a GeoDataFrame ready for to_parquet(), or None if inputs are missing.
    """
    import random
    import json
    import pandas as pd
    from pontocerto.geo import make_point_metric, sector_weighted_attrs
    from pontocerto.models import Candidate

    if pois_gdf is None or sectors_gdf is None:
        print("build_properties: missing pois or sectors, skipping.")
        return None

    candidates = [Candidate(**c) for c in json.loads(
        Path(candidates_path).read_text(encoding="utf-8"))]

    COMMERCIAL_CATS = {
        "shop", "office", "cafe", "restaurant", "bar", "supermarket",
        "convenience", "clothes", "bank", "pharmacy", "bakery",
    }
    TYPE_WEIGHTS = [("loja", 0.55), ("sala_comercial", 0.35), ("galpao", 0.10)]
    SIZE_RANGES = {"loja": (30, 150), "sala_comercial": (25, 120), "galpao": (200, 1200)}

    import pyproj
    _to_wgs84 = pyproj.Transformer.from_crs("EPSG:31983", "EPSG:4326", always_xy=True)

    rng = random.Random(seed)
    rows = []

    for cand in candidates:
        centre = make_point_metric(cand.lat, cand.lon)

        # Real median income at this area centre
        attrs = sector_weighted_attrs(sectors_gdf, centre, 600, ["median_income"])
        base_income = attrs["median_income"] if attrs else 3500.0
        base_per_m2 = 60.0 + base_income / 100.0   # R$130/m2 richest, ~R$95/m2 median

        # Commercial POIs within catchment
        comm = pois_gdf[pois_gdf["category"].isin(COMMERCIAL_CATS)].copy()
        comm["_dist"] = comm.geometry.distance(centre)
        nearby = comm[comm["_dist"] <= 800].sort_values("_dist")

        if len(nearby) < 3:
            nearby = comm.sort_values("_dist").head(40)  # fallback: any nearby POIs
        n = min(len(nearby), rng.randint(6, 12))
        # Randomly sample across the full catchment so properties spread out.
        # Previously used head(n) which always picked the n closest — causing
        # all listings to cluster within metres of the candidate centre point.
        idx = rng.sample(range(len(nearby)), n)
        sample = nearby.iloc[sorted(idx)]

        # Base street from candidates.json address (before first comma)
        base_street = cand.address.split(",")[0].strip()

        for i, (_, poi_row) in enumerate(sample.iterrows()):
            prop_id = f"{cand.name.lower().replace(' ', '-').replace('/', '-')}-{i+1:02d}"
            prop_type = rng.choices(
                [t for t, _ in TYPE_WEIGHTS],
                weights=[w for _, w in TYPE_WEIGHTS])[0]
            lo, hi = SIZE_RANGES[prop_type]
            size = round(rng.uniform(lo, hi), 1)
            noise = rng.uniform(0.85, 1.15)
            rent = round(base_per_m2 * size * noise, -1)  # round to nearest 10

            lon_wgs, lat_wgs = _to_wgs84.transform(
                poi_row.geometry.x, poi_row.geometry.y)
            number = rng.randint(50, 3000)

            rows.append({
                "id": prop_id,
                "area": cand.name,
                "type": prop_type,
                "address": f"{base_street}, {number}",
                "lat": round(lat_wgs, 6),
                "lon": round(lon_wgs, 6),
                "size_m2": size,
                "rent_brl": rent,
                "rent_per_m2": int(rent / size),
                "is_synthetic": True,
                "geometry": poi_row.geometry,
            })

    if not rows:
        return None
    gdf = gpd.GeoDataFrame(rows, crs=METRIC)
    print(f"build_properties: generated {len(gdf)} listings across {len(candidates)} areas")
    return gdf


def main():
    from pontocerto.obs import configure_logging, get_logger
    configure_logging()
    log = get_logger(__name__)
    log.info("build_cache.start", extra={"fields": {"bbox": BBOX}})

    poly = ox.utils_geo.bbox_to_poly(BBOX[3], BBOX[1], BBOX[2], BBOX[0])

    log.info("build_cache.building_pois")
    pois_gdf = build_pois(poly)
    pois_gdf.to_parquet(OUT / "pois.parquet")

    log.info("build_cache.building_transit")
    build_transit(poly).to_parquet(OUT / "transit.parquet")

    log.info("build_cache.building_intersections")
    build_intersections(poly).to_parquet(OUT / "intersections.parquet")

    log.info("build_cache.building_sectors")
    sectors_gdf = build_sectors(poly)
    sectors_gdf.to_parquet(OUT / "sectors.parquet")

    log.info("build_cache.building_zoning")
    zoning = build_zoning(poly)
    if zoning is not None:
        zoning.to_parquet(OUT / "zoning.parquet")
        log.info("build_cache.zoning_done", extra={"fields": {"n_polygons": len(zoning)}})
    else:
        log.warning("build_cache.zoning_skipped")

    log.info("build_cache.building_properties")
    props = build_properties(poly, pois_gdf=pois_gdf, sectors_gdf=sectors_gdf,
                             candidates_path="data/candidates.json")
    if props is not None:
        props.to_parquet(OUT / "properties.parquet")
        log.info("build_cache.properties_done", extra={"fields": {"n_listings": len(props)}})
    else:
        log.warning("build_cache.properties_skipped")

    files = list(OUT.glob("*.parquet"))
    log.info("build_cache.done", extra={"fields": {"files": [f.name for f in files]}})
    print("Wrote", files)


if __name__ == "__main__":
    main()
