"""Checks for web/data/geo and web/data/terrain (docs/DATA_CONTRACTS.md §1, §2)."""
from __future__ import annotations

import json

from ..core.paths import WEB_DATA

GEO = WEB_DATA / "geo"
TERRAIN = WEB_DATA / "terrain"

# file -> (budget bytes or None, min features, max features)
FILES = {
    "country.geojson": (600_000, 1, 5),
    "nanhai.geojson": (100_000, 1, 5),
    "country-line.geojson": (600_000, 2, 2),
    "provinces.geojson": (2_000_000, 34, 34),
    "provinces-line.geojson": (1_000_000, 1, 10_000),
    "cities.geojson": (5_000_000, 340, 400),
    "neighbors.geojson": (1_000_000, 15, 80),
    "rivers.geojson": (1_500_000, 50, 5_000),
    "lakes.geojson": (600_000, 20, 2_000),
    "ocean_labels.geojson": (50_000, 5, 200),
}
BOUNDS = {  # lng/lat window every coordinate must fall in
    "neighbors.geojson": (40.0, -15.0, 165.0, 65.0),
}
DEFAULT_BOUNDS = (60.0, -5.0, 150.0, 60.0)
CHINA_BOUNDS = (73.0, 3.0, 136.0, 54.0)
PROVINCE_KEYS = {"adcode", "name", "short", "center", "centroid"}
CITY_KEYS = {"adcode", "name", "province_adcode", "province", "level", "center", "centroid"}
CITY_LEVELS = {"city", "county", "municipality", "sar", "province"}


def _coords(c, out):
    if c and isinstance(c[0], (int, float)):
        out.append(c)
    else:
        for x in c:
            _coords(x, out)


def _bbox(fc):
    pts = []
    for f in fc["features"]:
        _coords(f["geometry"]["coordinates"], pts)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys), pts


def run(report):
    for name, (budget, lo, hi) in FILES.items():
        p = GEO / name
        if not p.exists():
            report("FAIL", f"geo/{name} missing (python -m pipeline build geo_admin geo_natural)")
            continue
        size = p.stat().st_size
        fc = json.loads(p.read_text(encoding="utf-8"))
        n = len(fc["features"])
        x0, y0, x1, y1, pts = _bbox(fc)
        b = BOUNDS.get(name, DEFAULT_BOUNDS)
        inside = b[0] <= x0 and x1 <= b[2] and b[1] <= y0 and y1 <= b[3]
        bad_round = sum(1 for q in pts[:: max(1, len(pts) // 2000)] if any(len(str(v).split(".")[-1]) > 5 for v in q[:2]))
        ok = (budget is None or size <= budget) and lo <= n <= hi and inside
        report("PASS" if ok else "FAIL",
               f"geo/{name}: {n} features, {size / 1e3:.0f} kB (budget {budget / 1e3:.0f} kB), "
               f"bbox [{x0:.2f},{y0:.2f},{x1:.2f},{y1:.2f}]" + ("" if inside else f" OUTSIDE {b}"))
        if bad_round and name != "nanhai.geojson":  # nanhai keeps DataV's exact coordinates
            report("WARN", f"geo/{name}: coordinates with more than 5 decimals")
        if name == "country.geojson":
            ok = CHINA_BOUNDS[0] <= x0 + 0.5 and x1 - 0.5 <= CHINA_BOUNDS[2] and y0 < 4.5 and y1 > 53
            report("PASS" if ok else "FAIL", f"geo/country: extent covers 曾母暗沙 (S {y0:.2f}) to 漠河 (N {y1:.2f})")
        if name == "provinces.geojson":
            props = [f["properties"] for f in fc["features"]]
            miss = [pp.get("name") for pp in props if not PROVINCE_KEYS <= set(pp)]
            codes = {pp["adcode"] for pp in props}
            need = {110000, 310000, 650000, 540000, 710000, 810000, 820000, 460000}
            report("FAIL" if miss or not need <= codes else "PASS",
                   f"geo/provinces: properties complete ({len(miss)} missing), incl. 台湾/香港/澳门/海南/西藏/新疆")
        if name == "cities.geojson":
            props = [f["properties"] for f in fc["features"]]
            miss = [pp.get("name") for pp in props if not CITY_KEYS <= set(pp)]
            bad_lv = {pp.get("level") for pp in props} - CITY_LEVELS
            dup = len(props) - len({pp["adcode"] for pp in props})
            report("FAIL" if miss or bad_lv or dup else "PASS",
                   f"geo/cities: properties complete ({len(miss)} missing), levels ok ({bad_lv or 'none bad'}), {dup} duplicate adcodes")
        if name == "nanhai.geojson":
            kinds = {f["properties"].get("kind") for f in fc["features"]}
            report("PASS" if "nanhai_dash" in kinds else "FAIL", f"geo/nanhai: kinds {sorted(kinds)}")
        if name == "neighbors.geojson":
            a3 = {f["properties"].get("a3") for f in fc["features"]}
            bad = a3 & {"CHN", "TWN", "HKG", "MAC", "SCR"}
            report("FAIL" if bad else "PASS", f"geo/neighbors: China not included as a neighbour ({bad or 'ok'})")

    tj = TERRAIN / "terrain.json"
    if not tj.exists():
        report("FAIL", "terrain/terrain.json missing (python -m pipeline build geo_terrain)")
        return
    meta = json.loads(tj.read_text(encoding="utf-8"))
    need = {"minzoom", "maxzoom", "bounds", "tileSize", "source", "note"}
    report("PASS" if need <= set(meta) else "FAIL", f"terrain.json keys {sorted(meta)}")
    total, n, missing_z = 0, 0, []
    for z in range(meta["minzoom"], meta["maxzoom"] + 1):
        files = list((TERRAIN / "tiles" / str(z)).glob("*/*.png"))
        if not files:
            missing_z.append(z)
        n += len(files)
        total += sum(f.stat().st_size for f in files)
    ok = not missing_z and total <= 60e6 and 3 <= meta["minzoom"] and meta["maxzoom"] <= 8
    report("PASS" if ok else "FAIL",
           f"terrain tiles z{meta['minzoom']}-{meta['maxzoom']}: {n} tiles, {total / 1e6:.1f} MB (budget ~60 MB)"
           + (f", missing zooms {missing_z}" if missing_z else ""))
