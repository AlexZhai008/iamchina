"""Admin boundaries -> web/data/geo/{country,nanhai,provinces,provinces-line,cities}.geojson.

All from DataV.GeoAtlas (GCJ-02, no conversion). The DataV per-province files do not share
vertices across province borders (median mismatch ~100 m, ~10k sliver gaps), so a clean planar
coverage is rebuilt first:

1. Prefecture-level units ("cities") are taken from <province>_full.json; municipalities
   (北京/天津/上海/重庆) and the SARs (香港/澳门) become ONE unit each (union of their districts),
   Taiwan (no children published) is one unit from 710000.json.
2. Geometries are snapped to a 1e-5 deg grid, overlaps are removed (earlier unit wins) and every
   interior gap of the union is given to the neighbour sharing the longest edge with it.
3. Provinces = dissolve of their units; country = dissolve of provinces. Hence city, province
   and country lines coincide exactly. Province lines = internal shared edges only.
4. If a file exceeds its budget, the whole coverage is simplified with GEOS coverage_simplify
   (topology-preserving), so neighbours stay gap-free.

The South China Sea dashed line (feature 100000_JD of 100000_full.json) is copied exactly.
"""
from __future__ import annotations

import numpy as np
import shapely
from shapely.geometry import LineString, MultiLineString, shape
from shapely.strtree import STRtree

from ..core.store import load_interim
from ._geo_util import feature, polygonal, write_fc

ORDER = 10
REQUIRES = ["datav_geoatlas"]
GRID = 1e-5
MUNICIPALITIES = {110000, 120000, 310000, 500000}
SARS = {810000, 820000}
TAIWAN = 710000
SHORT = {
    "内蒙古自治区": "内蒙古", "广西壮族自治区": "广西", "西藏自治区": "西藏", "宁夏回族自治区": "宁夏",
    "新疆维吾尔自治区": "新疆", "香港特别行政区": "香港", "澳门特别行政区": "澳门",
}
# byte budgets (docs/DATA_CONTRACTS.md: cities <= 5 MB, provinces <= 2 MB); aim a bit under
CITY_BUDGET = 4_600_000
MIN_TOL = 0.0004  # deg (~40 m), invisible below z12
BYTES_PER_VERTEX = 19  # "[123.45678,12.34567]," plus structure, measured on the output


def short_name(name: str) -> str:
    if name in SHORT:
        return SHORT[name]
    for suf in ("省", "市"):
        if name.endswith(suf):
            return name[: -len(suf)]
    return name


def _clean(g):
    g = polygonal(shapely.make_valid(g))
    return shapely.set_precision(g, GRID)


def _pt(c):
    return [round(c[0], 5), round(c[1], 5)]


def _rpoint(g, given):
    """[lng, lat] from DataV if given, else centroid (or a point surely inside, for odd shapes)."""
    if given:
        return _pt(given)
    c = g.centroid
    if not g.contains(c):
        c = g.point_on_surface()
    return [round(c.x, 5), round(c.y, 5)]


def build_units(data):
    units = []
    for p in data["provinces"]:
        code, name = p["adcode"], p["name"]
        base = {"province_adcode": code, "province": name}
        if code in MUNICIPALITIES or code in SARS or code == TAIWAN or not p["children"]:
            if p["children"]:
                g = shapely.union_all([_clean(shape(c["geometry"])) for c in p["children"]], grid_size=GRID)
            else:
                g = _clean(shape(p["outline"]))
            level = "municipality" if code in MUNICIPALITIES else "sar" if code in SARS else "province"
            units.append({**base, "adcode": code, "name": name, "level": level,
                          "center": p["center"], "centroid": p.get("centroid"), "g": polygonal(g)})
            continue
        for c in p["children"]:
            ac = c["adcode"]
            level = "county" if str(ac)[2:4] == "90" else "city"  # xx90xx = 省直辖县级行政单位
            units.append({**base, "adcode": ac, "name": c["name"], "level": level,
                          "center": c["center"], "centroid": c.get("centroid"), "g": _clean(shape(c["geometry"]))})
    return units


def make_coverage(units):
    """Rebuild the units as an exact planar coverage.

    All unit boundaries are noded together (coincident segments merge) and polygonized into faces;
    every face goes to the unit containing it (first unit wins on overlaps), faces covered by no unit
    (sliver gaps between DataV files) go to the nearest unit. Faces share edges by construction,
    so the dissolved units form a valid coverage (identical vertices on both sides of each border).
    """
    geoms = [u["g"] for u in units]
    lines = shapely.union_all([g.boundary for g in geoms], grid_size=GRID)
    faces = list(shapely.get_parts(shapely.polygonize(list(shapely.get_parts(lines)))))
    tree = STRtree(geoms)
    owner: dict[int, list] = {}
    gaps = 0
    for f in faces:
        rp = f.point_on_surface()
        hit = sorted(int(j) for j in tree.query(rp, predicate="intersects"))
        if hit:
            j = hit[0]
        else:
            gaps += 1
            j = int(tree.query_nearest(rp)[0])
        owner.setdefault(j, []).append(f)
    out = [polygonal(shapely.coverage_union_all(owner.get(i, []))) for i in range(len(geoms))]
    out = [shapely.normalize(g) for g in out]
    print(f"    coverage: {len(faces)} faces, {gaps} sliver gaps filled, valid={shapely.coverage_is_valid(out)}")
    return out


def _nverts(geoms):
    return sum(shapely.get_num_coordinates(g) for g in geoms)


def simplify_to_budget(geoms, budget, label):
    """Topology-preserving simplification of the whole coverage: at least MIN_TOL (keeps provinces and
    province lines within budget), more if the cities file would exceed its budget."""
    tol = MIN_TOL / 1.3
    while True:
        tol *= 1.3
        cur = [polygonal(shapely.set_precision(g, GRID)) for g in shapely.coverage_simplify(geoms, tol)]
        if _nverts(cur) * BYTES_PER_VERTEX <= budget:
            break
    print(f"    coverage valid after simplification: {shapely.coverage_is_valid(cur)}")
    print(f"    {label}: coverage_simplify tolerance {tol:g} deg -> {_nverts(cur)} vertices (from {_nverts(geoms)})")
    return cur, tol


def nanhai_centerlines(geom):
    """Derived centre line of each dash polygon (the exact polygons are kept as well)."""
    lines = []
    for poly in geom["coordinates"]:
        ring = np.array(poly[0][:-1] if poly[0][0] == poly[0][-1] else poly[0])
        d = np.linalg.norm(ring[:, None, :] - ring[None, :, :], axis=2)
        i, j = np.unravel_index(np.argmax(d), d.shape)
        i, j = int(min(i, j)), int(max(i, j))
        a = LineString(ring[i : j + 1])
        b = LineString(np.concatenate([ring[j:], ring[: i + 1]])[::-1])
        pts = []
        for t in np.linspace(0, 1, 12):
            pa, pb = a.interpolate(t, normalized=True), b.interpolate(t, normalized=True)
            pts.append(((pa.x + pb.x) / 2, (pa.y + pb.y) / 2))
        lines.append(LineString(pts))
    return MultiLineString(lines)


def build():
    data = load_interim("datav_geoatlas")
    units = build_units(data)
    geoms = make_coverage(units)
    geoms, tol = simplify_to_budget(geoms, CITY_BUDGET, "cities")
    for u, g in zip(units, geoms):
        u["g"] = g

    provs = []
    for p in data["provinces"]:
        gs = [u["g"] for u in units if u["province_adcode"] == p["adcode"]]
        provs.append(polygonal(shapely.union_all(gs, grid_size=GRID)))
    country = polygonal(shapely.union_all(provs, grid_size=GRID))
    # drop interior holes left in the dissolved country (China has no real enclaves)
    country = shapely.MultiPolygon([shapely.Polygon(p.exterior) for p in shapely.get_parts(country)])

    meta = {"source": "datav_geoatlas", "crs": "GCJ-02",
            "note": f"DataV.GeoAtlas（源自高德）；拓扑清理后整体 coverage 简化，tolerance={tol:g}°。"
                    "数据可视化示意图，非标准地图。"}
    feats = []
    for u in units:
        feats.append(feature(u["g"], {
            "adcode": u["adcode"], "name": u["name"], "province_adcode": u["province_adcode"],
            "province": u["province"], "level": u["level"],
            "center": _pt(u["center"]) if u["center"] else _rpoint(u["g"], None),
            "centroid": _rpoint(u["g"], u["centroid"]),
        }))
    write_fc("cities.geojson", feats, meta)

    pfeats = []
    for p, g in zip(data["provinces"], provs):
        pfeats.append(feature(g, {
            "adcode": p["adcode"], "name": p["name"], "short": short_name(p["name"]),
            "center": _pt(p["center"]), "centroid": _rpoint(g, p.get("centroid")),
        }))
    write_fc("provinces.geojson", pfeats, meta)

    # internal province borders: noded union of all province boundaries minus the country outline
    lines = shapely.union_all([g.boundary for g in provs], grid_size=GRID)
    inner = shapely.difference(lines, country.boundary.buffer(GRID * 3))
    inner = shapely.line_merge(shapely.union_all(
        [ln for ln in shapely.get_parts(inner) if ln.geom_type == "LineString"]))
    parts = [ln for ln in shapely.get_parts(inner) if ln.length > 0.002]
    write_fc("provinces-line.geojson", [feature(MultiLineString(parts), {"kind": "province"})], meta)

    write_fc("country.geojson", [feature(country, {"name": "中华人民共和国", "adcode": 100000})], meta)

    nh = data["nanhai"]
    write_fc("nanhai.geojson", [
        {"type": "Feature", "properties": {"kind": "nanhai_dash", "exact": True},
         "geometry": {"type": nh["type"], "coordinates": nh["coordinates"]}},
        feature(nanhai_centerlines(nh), {"kind": "nanhai_dash_line", "exact": False}),
    ], {"source": "datav_geoatlas", "crs": "GCJ-02",
        "note": "kind=nanhai_dash：DataV 100000_JD 断续线原始几何（细长多边形，原样保留，坐标未改动）；"
                "kind=nanhai_dash_line：由每段多边形推导的中心线，仅供需要线几何的样式使用。"})
