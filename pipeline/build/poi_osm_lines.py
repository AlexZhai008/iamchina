"""OSM line layers: hsr_lines.geojson (+ rail_lines.geojson), hsr_stations.geojson, motorways(.geojson|-lod0).

Pipeline per layer: WGS-84 → GCJ-02; drop parallel duplicates (the second track / carriageway of a
dual line, detected by sampling within ~45 m of an already kept way of the same group); join ways
end-to-end into chains; Douglas-Peucker; group per (kind, ref/name, speed) into MultiLineStrings.
The tolerance is raised step by step until the file fits its budget.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict

from ..core.coords import wgs84_to_gcj02
from ..core.store import load_interim
from .poi_util import AdminJoin, add_admin, feature, line_len_deg, simplify, write_fc

ORDER = 32
REQUIRES = ["poi_osm_rail", "poi_osm_motorway", "poi_datav_lookup"]
OSM = "数据 © OpenStreetMap contributors，ODbL 1.0"

CELL = 0.0005  # sampling step / grid size (deg)
NEAR = 0.0004  # ~45 m
STATION_NEAR = 0.002  # a station node must lie within ~200 m of an HSR track


def _proj(g):
    return [list(wgs84_to_gcj02(x, y)) for x, y in g]


def _samples(pts, step=CELL):
    out = []
    for i in range(len(pts) - 1):
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) / step))
        for k in range(n):
            t = k / n
            out.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
    out.append(tuple(pts[-1]))
    return out


class _Grid:
    def __init__(self):
        self.cells = defaultdict(list)

    def add(self, pts):
        for x, y in _samples(pts):
            self.cells[(int(x / CELL), int(y / CELL))].append((x, y))

    def covered(self, pts, frac=0.8) -> bool:
        s = _samples(pts)
        hit = 0
        for x, y in s:
            cx, cy = int(x / CELL), int(y / CELL)
            found = False
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for px, py in self.cells.get((cx + dx, cy + dy), ()):
                        if (px - x) ** 2 + (py - y) ** 2 <= NEAR * NEAR:
                            found = True
                            break
                    if found:
                        break
                if found:
                    break
            hit += found
        return hit >= frac * len(s)


def _dedupe(ways, frac=0.8):
    """ways: list of pts (GCJ); longest first; drop those ≥frac within NEAR of kept ones."""
    grid, kept = _Grid(), []
    for pts in sorted(ways, key=line_len_deg, reverse=True):
        if kept and grid.covered(pts, frac):
            continue
        grid.add(pts)
        kept.append(pts)
    return kept


def _key(p):
    return (round(p[0], 6), round(p[1], 6))


def _chains_simple(ways):
    """Join polylines that meet at degree-2 endpoints into longer chains."""
    ends = defaultdict(list)
    for i, w in enumerate(ways):
        ends[_key(w[0])].append(i)
        ends[_key(w[-1])].append(i)
    used = [False] * len(ways)
    out = []
    for i in range(len(ways)):
        if used[i]:
            continue
        used[i] = True
        chain = list(ways[i])
        # extend at the end
        while True:
            tip = _key(chain[-1])
            cand = [j for j in ends[tip] if not used[j]]
            if len(ends[tip]) != 2 or not cand:
                break
            j = cand[0]
            used[j] = True
            w = ways[j] if _key(ways[j][0]) == tip else ways[j][::-1]
            chain.extend(w[1:])
        # extend at the start
        while True:
            tip = _key(chain[0])
            cand = [j for j in ends[tip] if not used[j]]
            if len(ends[tip]) != 2 or not cand:
                break
            j = cand[0]
            used[j] = True
            w = ways[j] if _key(ways[j][-1]) == tip else ways[j][::-1]
            chain = w[:-1] + chain
        out.append(chain)
    return out


_MASK = None


def _in_china(ways):
    """Boolean per way (GCJ coords): first, middle or last vertex inside the DataV country (buffered ~2 km).
    Uses shapely (vectorised point-in-polygon); the Overpass bbox tiles also cover neighbouring countries."""
    global _MASK
    import numpy as np
    import shapely
    from shapely.geometry import shape
    if _MASK is None:
        lk = load_interim("poi_datav_lookup")
        _MASK = shapely.union_all([shape(p["geometry"]).buffer(0) for p in lk["provinces"]]).buffer(0.02)
        shapely.prepare(_MASK)
    pts = [(w[0], w[len(w) // 2], w[-1]) for w in ways]
    xs = np.array([[p[0] for p in t] for t in pts]).reshape(-1)
    ys = np.array([[p[1] for p in t] for t in pts]).reshape(-1)
    inside = shapely.contains_xy(_MASK, xs, ys).reshape(-1, 3)
    return inside.any(axis=1)


def _speed(v):
    if not v:
        return None
    m = re.match(r"^\s*(\d{2,3})", str(v))
    return int(m.group(1)) if m else None


def _group_features(groups, tol, min_len, id_prefix, nd=5):
    feats = []
    for (kind, label, speed), chains in groups.items():
        lines = []
        for c in chains:
            if line_len_deg(c) < min_len:
                continue
            s = simplify(c, tol)
            s = [[round(x, nd), round(y, nd)] for x, y in s]
            s = [p for i, p in enumerate(s) if i == 0 or p != s[i - 1]]
            if len(s) >= 2:
                lines.append(s)
        if not lines:
            continue
        feats.append((kind, label, speed, lines))
    return feats


def _size(features) -> int:
    return len(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False,
                          separators=(",", ":")).encode("utf-8"))


def _fit(groups, make, budget, tols, min_len):
    for tol in tols:
        feats = make(_group_features(groups, tol, min_len, ""))
        size = _size(feats)
        if size <= budget:
            return feats, tol, size
    return feats, tol, size


def _rail():
    d = load_interim("poi_osm_rail")
    groups = defaultdict(list)
    names = {}
    for w in d["ways"]:
        sp = _speed(w.get("maxspeed"))
        hsr = w.get("highspeed") == "yes" or (sp or 0) >= 200
        if w.get("service"):
            continue
        if not hsr and w.get("usage") != "main" and not (sp or 0) >= 160:
            continue
        kind = "hsr" if hsr else "rail"
        label = (w.get("name") or "").strip() or None
        groups[(kind, label, sp if hsr else None)].append(_proj(w["g"]))
    for k in list(groups):
        ok = _in_china(groups[k])
        groups[k] = [w for w, o in zip(groups[k], ok) if o]
        if not groups[k]:
            del groups[k]
    raw_pts = sum(len(p) for g in groups.values() for p in g)
    for k in list(groups):
        groups[k] = _chains_simple(_dedupe(groups[k]))
    print(f"    rail: {len(d['ways'])} OSM ways, {raw_pts} vertices → {sum(len(v) for v in groups.values())} chains")

    def make(kind):
        def _m(items):
            fs = []
            for i, (knd, label, speed, lines) in enumerate(sorted((i for i in items if i[0] == kind), key=lambda t: (str(t[1]), t[2] or 0))):
                geom = ("LineString", lines[0]) if len(lines) == 1 else ("MultiLineString", lines)
                fs.append(feature(geom[0], geom[1], {"id": f"{kind}_{i}", "name": label, "speed": speed,
                                                     "kind": kind, "s": "poi_osm_rail"}))
            return fs
        return _m
    hsr_groups = {k: v for k, v in groups.items() if k[0] == "hsr"}
    rail_groups = {k: v for k, v in groups.items() if k[0] == "rail"}
    hsr, t1, s1 = _fit(hsr_groups, make("hsr"), 4_000_000, [0.0005, 0.001, 0.002, 0.003, 0.005], 0.003)
    rail, t2, s2 = _fit(rail_groups, make("rail"), 4_000_000, [0.002, 0.003, 0.005, 0.008], 0.01)
    lod0, t3, s3 = _fit(hsr_groups, make("hsr"), 800_000, [0.01, 0.02, 0.03], 0.05)
    meta = {"source": "poi_osm_rail", "attribution": OSM}
    write_fc("hsr_lines.geojson", hsr, {**meta, "tolerance_deg": t1})
    write_fc("hsr_lines-lod0.geojson", lod0, {**meta, "tolerance_deg": t3})
    write_fc("rail_lines.geojson", rail, {**meta, "tolerance_deg": t2, "note": "普速干线铁路（usage=main），kind=rail"})
    # stations: keep those within ~400 m of a kept HSR line (the Overpass "around" set also covers 160 km/h lines)
    near = defaultdict(list)
    for chains in hsr_groups.values():
        for c in chains:
            for x, y in _samples(c, 0.002):
                near[(int(x / 0.004), int(y / 0.004))].append((x, y))

    def on_hsr(x, y):
        cx, cy = int(x / 0.004), int(y / 0.004)
        return any((px - x) ** 2 + (py - y) ** 2 <= STATION_NEAR ** 2
                   for dx in (-1, 0, 1) for dy in (-1, 0, 1) for px, py in near.get((cx + dx, cy + dy), ()))
    seen = []
    feats = []
    for st in d["stations"]:
        n = (st.get("name") or "").strip()
        if not n or re.search(r"(货|线路所|编组|车辆段|动车所|乘降所|货场)", n):
            continue
        if st.get("railway") == "halt":
            continue
        x, y = wgs84_to_gcj02(st["lng"], st["lat"])
        if not on_hsr(x, y):
            continue
        base = re.sub(r"(站|火车站|高铁站)$", "", n)
        if any(b == base and abs(x - sx) < 0.03 and abs(y - sy) < 0.03 for b, sx, sy in seen):
            continue
        seen.append((base, x, y))
        feats.append(feature("Point", [round(x, 5), round(y, 5)], {
            "id": f"station_{st['id']}", "name": base + "站", "osm_name": n, "name_en": st.get("name_en"),
            "kind": "hsr", "s": "poi_osm_rail"}))
    join = AdminJoin()
    add_admin(feats, join)
    feats = [f for f in feats if f["properties"]["province_adcode"]]
    write_fc("hsr_stations.geojson", feats, {**meta, "note": "OSM railway=station（不含地铁/轻轨/有轨电车站），且距 kind=hsr 线路约 200 m 以内；含 200 km/h 提速干线上的车站"})
    print(f"    stations {len(feats)}; {join.summary()}")


def _motorway():
    d = load_interim("poi_osm_motorway")
    groups = defaultdict(list)
    names = defaultdict(Counter)
    for w in d["ways"]:
        ref = (w.get("ref") or "").split(";")[0].strip() or None
        label = ref or (w.get("name") or "").strip() or None
        groups[("motorway", label, None)].append(_proj(w["g"]))
        if w.get("name"):
            names[label][w["name"].strip()] += 1
    for k in list(groups):
        ok = _in_china(groups[k])
        groups[k] = [w for w, o in zip(groups[k], ok) if o]
        if not groups[k]:
            del groups[k]
    raw = sum(len(p) for g in groups.values() for p in g)
    # Keep one carriageway only where it is fully shadowed by the other one (≥98% of its samples
    # within ~45 m): the dropped way then lies under a kept line, so no hole can appear at map scales.
    n_ways = sum(len(v) for v in groups.values())
    merged = {}
    for k, ways in groups.items():
        kept = _dedupe(ways, frac=0.98)
        merged[k] = _line_merge(kept)
    print(f"    motorway: {len(d['ways'])} OSM ways in China {n_ways}, {raw} vertices → "
          f"{sum(len(v) for v in merged.values())} merged lines")

    def make(items):
        fs = []
        for i, (kind, label, _sp, lines) in enumerate(sorted(items, key=lambda t: str(t[1]))):
            ref = label if label and re.match(r"^[GS]\d", label) else None
            nm = names[label].most_common(1)[0][0] if names[label] else (None if ref else label)
            geom = ("LineString", lines[0]) if len(lines) == 1 else ("MultiLineString", lines)
            fs.append(feature(geom[0], geom[1], {"id": f"mw_{i}", "ref": ref, "name": nm, "kind": "motorway",
                                                 "s": "poi_osm_motorway"}))
        return fs
    meta = {"source": "poi_osm_motorway", "attribution": OSM,
            "note": "按 ref 分组，shapely line_merge 合并后 preserve_topology 简化；双向车道仅在一侧被另一侧完全覆盖时去重"}
    # ~125k merged lines: the vertex count is dominated by line ends, so the full file uses 4 decimals
    # (≈11 m, below one pixel up to z13) and lod0 3 decimals (≈110 m, for z ≤ 7).
    full, t1 = _fit_merged(merged, make, 6_000_000, [0.0005, 0.0008, 0.001, 0.0015, 0.002, 0.003], 0.0, nd=4)
    lod0, t2 = _fit_merged(merged, make, 800_000, [0.01, 0.015, 0.02, 0.03, 0.05], 0.05, nd=3)
    write_fc("motorways.geojson", full, {**meta, "tolerance_deg": t1, "decimals": 4})
    write_fc("motorways-lod0.geojson", lod0, {**meta, "tolerance_deg": t2, "decimals": 3,
                                              "min_line_deg": 0.05})


def _line_merge(ways):
    """shapely line_merge of a group's ways → list of shapely LineStrings (merged at degree-2 nodes)."""
    import shapely
    from shapely.geometry import LineString, MultiLineString
    m = shapely.line_merge(MultiLineString([LineString(w) for w in ways if len(w) >= 2]))
    return list(m.geoms) if hasattr(m, "geoms") else [m]


def _fit_merged(merged, make, budget, tols, min_len, nd=5):
    for tol in tols:
        items = []
        for (kind, label, speed), lines in merged.items():
            out = []
            for ln in lines:
                if min_len and ln.length < min_len:
                    continue
                sl = ln.simplify(tol, preserve_topology=True)
                pts = [[round(x, nd), round(y, nd)] for x, y in sl.coords]
                pts = [p for i, p in enumerate(pts) if i == 0 or p != pts[i - 1]]
                if len(pts) >= 2:
                    out.append(pts)
            if out:
                items.append((kind, label, speed, out))
        feats = make(items)
        if _size(feats) <= budget:
            return feats, tol
    return feats, tol


def build():
    _rail()
    _motorway()
