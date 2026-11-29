"""Line facts for motorways / railways: computed length, end cities, prefectures & provinces passed.

Everything here is *computed from the map geometry* (OSM lines as simplified for this map, joined to
the DataV boundaries), not taken from an official route table: lengths are the length of the drawn
line inside China (approximate; parallel carriageways / branches may add to it), "from/to" are the
prefectures containing the two line ends that are farthest apart, and "via" lists every prefecture a
sample point of the line falls in, ordered along the from→to direction.

Adds to each feature's properties: len_km, from, to, via (city names), provs (province names), via_n.
"""
from __future__ import annotations

import json
import math
import re

from shapely.geometry import MultiPoint, Point, shape
from shapely.strtree import STRtree

from ..core.paths import WEB_DATA
from ..core.store import atomic_write_text

ORDER = 41
REQUIRES = ["poi_osm_motorway", "poi_osm_rail", "datav_geoatlas"]
FILES = ["motorways", "hsr_lines", "rail_lines"]
LOD = {"motorways-lod0": "motorways", "hsr_lines-lod0": "hsr_lines"}
STEP_KM = 4.0


def _hav(a, b):
    r = math.pi / 180
    dlat, dlng = (b[1] - a[1]) * r, (b[0] - a[0]) * r
    h = math.sin(dlat / 2) ** 2 + math.cos(a[1] * r) * math.cos(b[1] * r) * math.sin(dlng / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def _parts(g):
    return [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]


class _Admin:
    def __init__(self):
        fc = json.loads((WEB_DATA / "geo" / "cities.geojson").read_text(encoding="utf-8"))
        self.props = [f["properties"] for f in fc["features"]]
        self.geoms = [shape(f["geometry"]) for f in fc["features"]]
        self.tree = STRtree(self.geoms)

    def at(self, lng, lat):
        p = Point(lng, lat)
        for i in self.tree.query(p):
            if self.geoms[i].contains(p):
                return self.props[i]
        return None


def _corridor_km(geom, half_w=0.3):
    """Length of the road corridor: buffer by half_w km in a local equirectangular projection, union, area / width.
    Parallel carriageways (tens of metres apart) fall inside one corridor, so they are not counted twice."""
    from shapely.ops import transform
    g = shape(geom)
    lat0 = g.centroid.y
    k = 111.32 * math.cos(math.radians(lat0))
    proj = transform(lambda x, y, z=None: (x * k, y * 110.57), g)
    return proj.buffer(half_w, cap_style=2).area / (2 * half_w)


def _info(geom, admin, corridor=False):
    parts = _parts(geom)
    length, samples = 0.0, []
    for part in parts:
        acc = STEP_KM  # sample the first vertex
        for a, b in zip(part, part[1:]):
            d = _hav(a, b)
            length += d
            while acc >= STEP_KM:
                samples.append(a)
                acc -= STEP_KM
            # interpolate along long segments
            t = (STEP_KM - acc) / d if d else 1
            while d and t < 1:
                samples.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
                t += STEP_KM / d
            acc = (acc + d) % STEP_KM if d else acc
        samples.append(part[-1])
    ends = [tuple(p[0]) for p in parts] + [tuple(p[-1]) for p in parts]
    hull = MultiPoint(ends).convex_hull  # the farthest pair of line ends lies on the hull
    cand = list(hull.exterior.coords) if hull.geom_type == "Polygon" else list(getattr(hull, "coords", ends))
    a, b, best = ends[0], ends[-1], -1
    for i in range(len(cand)):
        for j in range(i + 1, len(cand)):
            d = _hav(cand[i], cand[j])
            if d > best:
                a, b, best = cand[i], cand[j], d
    # order prefectures along a→b
    dx, dy = b[0] - a[0], b[1] - a[1]
    n2 = dx * dx + dy * dy or 1
    seen = {}
    for s in samples:
        p = admin.at(*s)
        if p is None:
            continue
        t = ((s[0] - a[0]) * dx + (s[1] - a[1]) * dy) / n2
        k = p["adcode"]
        if k not in seen or t < seen[k][0]:
            seen[k] = (t, p)
    via = [p for _, p in sorted(seen.values(), key=lambda x: x[0])]
    pa, pb = admin.at(*a), admin.at(*b)
    provs = []
    for p in via:
        if p["province"] not in provs:
            provs.append(p["province"])
    if corridor:
        length = min(length, _corridor_km(geom))
    return {"len_km": round(length), "from": pa["name"] if pa else None, "to": pb["name"] if pb else None,
            "via": [p["name"] for p in via], "via_n": len(via), "provs": provs}


def _split_provincial(fc, admin):
    """S-numbered (provincial) expressways reuse the same number in every province; split such features
    by the province of each part so that e.g. 广东 S31 and 甘肃 S31 are separate routes."""
    out = []
    for f in fc["features"]:
        ref = f["properties"].get("ref") or ""
        if not ref.startswith("S"):
            out.append(f)
            continue
        by_prov = {}
        for part in _parts(f["geometry"]):
            mid = part[len(part) // 2]
            c = admin.at(*mid)
            by_prov.setdefault(c["province_adcode"] if c else 0, []).append(part)
        for i, (pa, parts) in enumerate(sorted(by_prov.items())):
            props = {**f["properties"], "id": f"{f['properties']['id']}_{pa}", "prov_ad": pa}
            if len(by_prov) > 1:
                props["name"] = None  # 源数据按编号合并后只保留了一个名称，无法确定属于哪个省，宁缺毋错
            out.append({"type": "Feature", "properties": props,
                        "geometry": {"type": "MultiLineString", "coordinates": parts} if len(parts) > 1 else {"type": "LineString", "coordinates": parts[0]}})
    fc["features"] = out


def _key(p):
    ref = p.get("ref")
    if ref and ref.startswith("S"):
        return f"{ref}@{p.get('prov_ad')}"
    return ref or p.get("name") or p.get("id")


def _merged(features):
    parts = []
    for f in features:
        parts += _parts(f["geometry"])
    return {"type": "MultiLineString", "coordinates": parts}


def build():
    admin = _Admin()
    infos = {}
    for name in FILES:
        path = WEB_DATA / "poi" / f"{name}.geojson"
        fc = json.loads(path.read_text(encoding="utf-8"))
        if name == "motorways":
            _split_provincial(fc, admin)
        groups = {}
        for f in fc["features"]:
            groups.setdefault(_key(f["properties"]), []).append(f)
        by_key = {}
        for k, fs in groups.items():
            info = _info(_merged(fs), admin, corridor=name == "motorways")
            info["sections"] = len(fs)
            by_key[k] = info
            for f in fs:
                sec = _info(f["geometry"], admin, corridor=name == "motorways")["len_km"] if len(fs) > 1 else info["len_km"]
                f["properties"].update(info, sec_km=sec)
        fc.setdefault("meta", {})["line_info"] = ("同名（高速按编号）线路合并计算：len_km 为全线在图上的线条长度（约，非官方里程），"
                                                  "sec_km 为本路段长度；from/to 为相距最远的两端所在地级单元；via 为途经地级单元。")
        atomic_write_text(path, json.dumps(fc, ensure_ascii=False, separators=(",", ":")))
        infos[name] = by_key
        print(f"    {name}: {len(fc['features'])} lines annotated")
    for lod, full in LOD.items():
        path = WEB_DATA / "poi" / f"{lod}.geojson"
        fc = json.loads(path.read_text(encoding="utf-8"))
        if lod == "motorways-lod0":
            _split_provincial(fc, admin)
        hit = 0
        for f in fc["features"]:
            info = infos[full].get(_key(f["properties"]))
            if info is None:
                info = _info(f["geometry"], admin)
            else:
                hit += 1
            f["properties"].update(info)
        atomic_write_text(path, json.dumps(fc, ensure_ascii=False, separators=(",", ":")))
        print(f"    {lod}: {hit}/{len(fc['features'])} copied from full-resolution lines")
    _stations()
    _shared_stretches()


def _stations():
    """Grade HSR stations by how many distinct named HSR lines pass within ~800 m (computed from the map lines;
    depot / connecting tracks ignored). tier 1 = 枢纽站 (≥3 lines and named after a prefecture-level city),
    2 = 中心站 (≥2 lines), 3 = 一般站."""
    lines = json.loads((WEB_DATA / "poi" / "hsr_lines.geojson").read_text(encoding="utf-8"))["features"]
    geoms = [shape(f["geometry"]) for f in lines]
    tree = STRtree(geoms)
    path = WEB_DATA / "poi" / "hsr_stations.geojson"
    fc = json.loads(path.read_text(encoding="utf-8"))
    tiers = {1: 0, 2: 0, 3: 0}
    R = 0.008  # ≈ 800 m: big stations' tracks fan out widely
    SKIP = ("联络", "动车段", "动车所", "疏解", "走行", "存车", "检修")
    cities = json.loads((WEB_DATA / "geo" / "cities.geojson").read_text(encoding="utf-8"))["features"]
    city_short = {re.sub(r"(市|地区|盟|自治州|林区)$", "", c["properties"]["name"]) for c in cities if c["properties"]["level"] in ("city", "municipality")}
    capitals = {"北京", "天津", "上海", "重庆", "石家庄", "太原", "呼和浩特", "沈阳", "长春", "哈尔滨", "南京", "杭州", "合肥", "福州", "南昌", "济南",
                "郑州", "武汉", "长沙", "广州", "南宁", "海口", "成都", "贵阳", "昆明", "拉萨", "西安", "兰州", "西宁", "银川", "乌鲁木齐"}
    main_re = re.compile(r"^(%s)(东|南|西|北)?站$" % "|".join(capitals))
    for f in fc["features"]:
        pt = Point(f["geometry"]["coordinates"])
        names = []
        for i in tree.query(pt.buffer(R)):
            n = lines[i]["properties"].get("name")
            if n and geoms[i].distance(pt) < R and n not in names and not any(w in n for w in SKIP):
                names.append(n)
        nm = f["properties"]["name"]
        city_named = any(re.match(r"^%s.{0,2}站$" % re.escape(c), nm) for c in city_short)
        t = 1 if len(names) >= 3 and city_named else 2 if len(names) >= 2 or (names and main_re.match(nm)) else 3
        tiers[t] += 1
        f["properties"].update(lines=names, n_lines=len(names), tier=t)
    fc.setdefault("meta", {})["tier"] = "按 800 m 内经过的不同名高铁线路数分级（由地图线路数据计算，不计动车段/联络线/疏解线；非官方车站等级）：1 枢纽站 ≥3 条且站名为“地级市名(+东南西北)站”，2 中心站 ≥2 条或省会/直辖市主站，3 一般站。"
    atomic_write_text(path, json.dumps(fc, ensure_ascii=False, separators=(",", ":")))
    print(f"    hsr_stations tiers: {tiers}")


def _shared_stretches():
    """Expressways that share a road with another route (e.g. G3615 on G59 near 卢氏) are tagged in OSM with only
    one number, so the other route shows a hole there. For every route whose pieces don't connect, find the
    shortest path over the whole motorway network between the facing loose ends (≤ 80 km apart, path ≤ 1.6× the
    straight distance) and record that path as a shared stretch of the route. Written to
    poi/motorways_shared.geojson as {refs: ";G3615;"} so the map can light the whole route on hover."""
    import heapq
    from collections import defaultdict

    fc = json.loads((WEB_DATA / "poi" / "motorways.geojson").read_text(encoding="utf-8"))
    pts, owner, adj = [], [], defaultdict(list)
    def key_of(p):
        return _key(p)
    part_ends = set()
    for fi, f in enumerate(fc["features"]):
        for part in _parts(f["geometry"]):
            part_ends.add(len(pts)); part_ends.add(len(pts) + len(part) - 1)
            prev = None
            for c in part:
                i = len(pts); pts.append((c[0], c[1])); owner.append(fi)
                if prev is not None:
                    d = _hav(pts[prev], pts[i]); adj[prev].append((i, d)); adj[i].append((prev, d))
                prev = i
    # connectors between nearby vertices (≈150 m) so the network is connected across features/pieces
    cell, tol = 0.004, 0.003  # ≈300 m: other routes were simplified independently (vertices up to ~200 m apart)
    grid = defaultdict(list)
    for i, (x, y) in enumerate(pts):
        grid[(int(x / cell), int(y / cell))].append(i)
    for (gx, gy), ids in grid.items():
        near = [j for dx in (-1, 0, 1) for dy in (-1, 0, 1) for j in grid.get((gx + dx, gy + dy), ())]
        for i in ids:
            for j in near:
                if j > i and abs(pts[i][0] - pts[j][0]) < tol and abs(pts[i][1] - pts[j][1]) < tol:
                    d = _hav(pts[i], pts[j]); adj[i].append((j, d)); adj[j].append((i, d))
    # components of each route (own vertices + connectors among them)
    by_route = defaultdict(list)
    for i, fi in enumerate(owner):
        by_route[key_of(fc["features"][fi]["properties"])].append(i)
    out = []
    for rk, ids in by_route.items():
        if not rk or not str(rk).startswith("G"):
            continue
        idset = set(ids); comp = {}
        for s in ids:
            if s in comp:
                continue
            stack = [s]; comp[s] = s
            while stack:
                u = stack.pop()
                for v, _ in adj[u]:
                    if v in idset and v not in comp:
                        comp[v] = s; stack.append(v)
        groups = defaultdict(list)
        for i in ids:
            groups[comp[i]].append(i)
        if len(groups) < 2:
            continue
        # candidate loose ends: first/last vertex of every piece in the component
        ends = {g: [i for i in members if i in part_ends] or members[:1] for g, members in groups.items()}
        gl = list(groups)
        for a in range(len(gl)):
            for b in range(a + 1, len(gl)):
                best = min(((_hav(pts[i], pts[j]), i, j) for i in ends[gl[a]] for j in ends[gl[b]]), default=None)
                if not best or best[0] > 80 or best[0] < 0.3:
                    continue
                d0, s, t = best
                limit = d0 * 1.6 + 3
                # interchange ramps are not in the data: let the two loose ends jump ≤1.2 km onto another route
                def near(i, r=0.012):
                    gx, gy = int(pts[i][0] / cell), int(pts[i][1] / cell)
                    k = int(r / cell) + 1
                    for dx in range(-k, k + 1):
                        for dy in range(-k, k + 1):
                            for j in grid.get((gx + dx, gy + dy), ()):
                                dd = _hav(pts[i], pts[j])
                                if j != i and dd <= 1.2:
                                    yield j, dd
                extra = defaultdict(list)
                for j, dd in near(s):
                    extra[s].append((j, dd))
                for j, dd in near(t):
                    extra[j].append((t, dd))
                dist, prev, pq = {s: 0.0}, {}, [(0.0, s)]
                while pq:
                    du, u = heapq.heappop(pq)
                    if u == t or du > limit:
                        break
                    if du > dist.get(u, 1e18):
                        continue
                    for v, w in adj[u] + extra.get(u, []):
                        nd = du + w
                        if nd < dist.get(v, 1e18) and nd <= limit:
                            dist[v] = nd; prev[v] = u; heapq.heappush(pq, (nd, v))
                if t not in dist:
                    continue
                path = [t]
                while path[-1] != s:
                    path.append(prev[path[-1]])
                coords = [[round(pts[i][0], 4), round(pts[i][1], 4)] for i in reversed(path)]
                out.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": coords},
                            "properties": {"refs": f";{rk};", "km": round(dist[t], 1), "s": "poi_osm_motorway"}})
    atomic_write_text(WEB_DATA / "poi" / "motorways_shared.geojson",
                      json.dumps({"type": "FeatureCollection", "features": out,
                                  "meta": {"note": "同一路段多条高速共线时 OSM 只标一个编号：此文件记录各国家高速在自身断开处借用的共线路段（由路网最短路径推算）。"}},
                                 ensure_ascii=False, separators=(",", ":")))
    print(f"    motorways_shared: {len(out)} shared stretches")
