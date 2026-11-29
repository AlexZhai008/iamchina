"""OpenStreetMap railways (high-speed + main lines, stations) and motorways via the Overpass API.

China is covered by a grid of TILE°×TILE° bbox tiles that touch the DataV country polygon
(poi_datav_lookup); a tile whose query times out is split into four and retried. Each tile is one
cached file in data/raw/<id>/tiles/ with its exact Overpass URL in the manifest.

process() merges all tiles, de-duplicates ways by OSM id and returns WGS-84 geometry plus the tags
that matter; projection to GCJ-02, merging and simplification happen in pipeline/build/poi_osm_lines.py.
"""
from __future__ import annotations

import json
import time
import urllib.error

from ..core.paths import RAW
from ..core.source import Source, SourceInfo
from .poi_common import OVERPASS_ENDPOINTS, OVERPASS_HEADERS, overpass_url

OSM_LICENSE = "ODbL 1.0（开放数据库许可）· 署名：© OpenStreetMap contributors"
TILE = 4.0


def _china_tiles(size: float) -> list[tuple[float, float, float, float]]:
    """(s, w, n, e) tiles whose box overlaps a DataV province polygon (checked on the polygon vertices + tile centre)."""
    path = RAW / "poi_datav_lookup" / "100000_full.json"
    if not path.exists():
        from .poi_datav_lookup import DatavLookup
        DatavLookup().fetch()
    pts = []
    for f in json.loads(path.read_text(encoding="utf-8"))["features"]:
        g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]] if g["type"] == "Polygon" else []
        for poly in polys:
            pts.extend(poly[0])
    tiles = set()
    for x, y in pts:
        tiles.add((int((y - 0) // size), int((x - 70) // size)))
    # fill interior tiles: any tile between occupied tiles in the same row
    rows: dict[int, list[int]] = {}
    for r, c in tiles:
        rows.setdefault(r, []).append(c)
    full = set()
    for r, cs in rows.items():
        for c in range(min(cs), max(cs) + 1):
            full.add((r, c))
    return sorted((r * size, 70 + c * size, (r + 1) * size, 70 + (c + 1) * size) for r, c in full)


def _bad(path) -> str | None:
    """Overpass answers 200 with a 'remark' on timeouts/out-of-memory: such a file is not usable."""
    head = path.read_bytes()[-2000:].decode("utf-8", errors="replace")
    if '"remark"' in head and ("error" in head or "timed out" in head or "Timeout" in head):
        return head[head.find('"remark"'):][:200]
    try:
        json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return f"invalid JSON ({exc})"
    return None


class _OsmTiles(Source):
    QUERY = ""  # Overpass QL body with {bbox}
    TIMEOUT = 300
    ENDPOINTS = OVERPASS_ENDPOINTS  # order in which mirrors are tried

    def _query(self, bbox) -> str:
        s, w, n, e = bbox
        bb = f"{s:g},{w:g},{n:g},{e:g}"
        return f"[out:json][timeout:{self.TIMEOUT}];" + self.QUERY.replace("{bbox}", bb)

    def _fetch_tile(self, bbox, force, depth=0):
        s, w, n, e = bbox
        rel = f"tiles/{s:g}_{w:g}_{n:g}_{e:g}.json"
        if (self.raw_dir / rel).exists() and not force:
            if not _bad(self.raw_dir / rel):
                return [rel]
            self.discard(rel)
        last = None
        for attempt in range(2):
            for ep in self.ENDPOINTS:
                try:
                    path = self.download(overpass_url(ep, self._query(bbox)), rel, force=True, headers=OVERPASS_HEADERS)
                except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
                    last = exc
                    print(f"      {ep}: {exc}")
                    if isinstance(exc, urllib.error.HTTPError) and exc.code == 429:
                        time.sleep(30)
                    continue
                err = _bad(path)
                if not err:
                    return [rel]
                self.discard(rel)
                last = err
                print(f"      {ep}: {err}")
                if "timed out" in err or "memory" in err.lower() or "Timeout" in err:
                    break  # split instead of retrying the same query elsewhere
            else:
                time.sleep(10)
                continue
            break
        if depth < 3:
            ms, mw = (s + n) / 2, (w + e) / 2
            print(f"      splitting tile {bbox}")
            out = []
            for sub in ((s, w, ms, mw), (s, mw, ms, e), (ms, w, n, mw), (ms, mw, n, e)):
                out += self._fetch_tile(sub, force, depth + 1)
            return out
        raise RuntimeError(f"Overpass failed for {bbox}: {last}")

    def fetch(self, force=False):
        files = []
        tiles = _china_tiles(TILE)
        for i, bbox in enumerate(tiles):
            print(f"    tile {i + 1}/{len(tiles)} {bbox}")
            files += self._fetch_tile(bbox, force)
        (self.raw_dir / "tiles.json").write_text(json.dumps(sorted(files)), encoding="utf-8")

    def _elements(self):
        files = json.loads((self.raw_dir / "tiles.json").read_text(encoding="utf-8"))
        seen = set()
        for rel in files:
            for el in json.loads((self.raw_dir / rel).read_text(encoding="utf-8")).get("elements", []):
                key = (el["type"], el["id"])
                if key in seen:
                    continue
                seen.add(key)
                yield el
        self._files = files


def _geom(el):
    return [[round(p["lon"], 6), round(p["lat"], 6)] for p in el.get("geometry", []) if p]


class OsmRail(_OsmTiles):
    info = SourceInfo(
        id="poi_osm_rail",
        title="OpenStreetMap 铁路：高速铁路、干线铁路与车站（Overpass API）",
        publisher="OpenStreetMap 贡献者（经 Overpass API 获取）",
        homepage="https://www.openstreetmap.org/copyright",
        license=OSM_LICENSE,
        description="按经纬度瓦片从 Overpass API 下载中国范围内 railway=rail 的高速铁路（highspeed=yes 或 "
                    "maxspeed≥200）与干线铁路（usage=main，非 service 支线），以及高铁线路 400 m 范围内的 "
                    "railway=station 车站。坐标为 WGS-84，构建时转换为 GCJ-02 并简化。OSM 为众包数据，"
                    "完整性与设计时速标注因地区而异。",
        used_for=["高铁线路", "高铁车站", "普速干线铁路"],
    )
    QUERY = """
(
  way["railway"="rail"]["highspeed"="yes"]({bbox});
  way["railway"="rail"]["maxspeed"~"^(1[6-9][0-9]|[2-4][0-9][0-9])$"][!"service"]({bbox});
)->.h;
way["railway"="rail"]["usage"="main"][!"service"]({bbox})->.m;
node(around.h:400)["railway"~"^(station|halt)$"]->.st;
(.h; .m;);
out tags geom;
.st out body;
"""

    def process(self):
        ways, stations = [], []
        for el in self._elements():
            t = el.get("tags", {})
            if el["type"] == "way":
                if t.get("railway") != "rail" or t.get("usage") in ("tourism", "military", "test")                         or t.get("railway:traffic_mode") == "freight" or t.get("subway") == "yes":
                    continue  # metro is railway=subway/light_rail in OSM and is never queried; this is a safety net
                g = _geom(el)
                if len(g) >= 2:
                    ways.append({"id": el["id"], "g": g, "name": t.get("name:zh") or t.get("name"),
                                 "ref": t.get("ref"), "maxspeed": t.get("maxspeed"), "highspeed": t.get("highspeed"),
                                 "usage": t.get("usage"), "service": t.get("service"), "bridge": t.get("bridge"),
                                 "tunnel": t.get("tunnel"), "gauge": t.get("gauge")})
            elif el["type"] == "node":
                # metro/light-rail/tram stations are not railway stations (some share names with them)
                if t.get("station") in ("subway", "light_rail", "monorail", "tram", "funicular"):
                    continue
                if any(t.get(k) == "yes" for k in ("subway", "light_rail", "monorail", "tram")) and t.get("train") != "yes":
                    continue
                if t.get("usage") == "tourism" or t.get("railway:historic"):
                    continue
                stations.append({"id": el["id"], "lng": el["lon"], "lat": el["lat"],
                                 "name": t.get("name:zh") or t.get("name"), "name_en": t.get("name:en"),
                                 "railway": t.get("railway"), "operator": t.get("operator"),
                                 "train": t.get("train"), "usage": t.get("usage")})
        return {"vintage": "OpenStreetMap（Overpass 下载日快照）", "ways": ways, "stations": stations,
                "_files": self._files}


class OsmMotorway(_OsmTiles):
    info = SourceInfo(
        id="poi_osm_motorway",
        title="OpenStreetMap 高速公路（highway=motorway，Overpass API）",
        publisher="OpenStreetMap 贡献者（经 Overpass API 获取）",
        homepage="https://www.openstreetmap.org/copyright",
        license=OSM_LICENSE,
        description="按经纬度瓦片从 Overpass API 下载中国范围内 highway=motorway 道路（不含匝道 motorway_link），"
                    "保留 ref（国家/省级高速编号，如 G4、S20）与名称。坐标为 WGS-84，构建时转换为 GCJ-02、"
                    "合并双向车道并简化。",
        used_for=["高速公路网"],
    )
    ENDPOINTS = OVERPASS_ENDPOINTS
    QUERY = """
way["highway"="motorway"]({bbox});
out tags geom;
"""

    def process(self):
        ways = []
        for el in self._elements():
            if el["type"] != "way":
                continue
            t = el.get("tags", {})
            g = _geom(el)
            if len(g) >= 2:
                ways.append({"id": el["id"], "g": g, "ref": t.get("ref"), "name": t.get("name:zh") or t.get("name"),
                             "oneway": t.get("oneway")})
        return {"vintage": "OpenStreetMap（Overpass 下载日快照）", "ways": ways, "_files": self._files}


class OsmEducation(Source):
    info = SourceInfo(
        id="poi_osm_education",
        title="OpenStreetMap 高校位置（amenity=university/college，Overpass API）",
        publisher="OpenStreetMap 贡献者（经 Overpass API 获取）",
        homepage="https://www.openstreetmap.org/copyright",
        license=OSM_LICENSE,
        description="中国境内（OSM 国家边界区域）带名称的 amenity=university / college 要素的中心点（WGS-84），"
                    "用于在 Wikidata 无坐标时按学校全称精确匹配教育部名单中的高校位置。一所学校可能有多个校区，"
                    "取名称完全相同的要素中面积最大的（way/relation 优先）。",
        used_for=["高校坐标（补充 Wikidata）"],
    )
    QUERY = ('[out:json][timeout:900];area["ISO3166-1"="CN"][admin_level=2]->.a;'
             'nwr["amenity"~"^(university|college)$"]["name"](area.a);out center tags;')

    def fetch(self, force=False):
        last = None
        for ep in OVERPASS_ENDPOINTS[1:] + OVERPASS_ENDPOINTS[:1]:
            try:
                path = self.download(overpass_url(ep, self.QUERY), "education.json", force=force, headers=OVERPASS_HEADERS)
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
                last = exc
                print(f"      {ep}: {exc}")
                continue
            err = _bad(path)
            if not err:
                return
            self.discard("education.json")
            last = err
        raise RuntimeError(f"Overpass education query failed: {last}")

    def process(self):
        out = []
        for el in json.loads((self.raw_dir / "education.json").read_text(encoding="utf-8")).get("elements", []):
            t = el.get("tags", {})
            c = el.get("center") or ({"lat": el["lat"], "lon": el["lon"]} if "lat" in el else None)
            if not c:
                continue
            names = {t.get(k) for k in ("name", "name:zh", "name:zh-Hans", "official_name", "official_name:zh",
                                        "alt_name", "old_name") if t.get(k)}
            out.append({"id": f"{el['type'][0]}{el['id']}", "type": el["type"], "lng": c["lon"], "lat": c["lat"],
                        "names": sorted(n.strip() for name in names for n in name.split(";")), "amenity": t.get("amenity")})
        return {"vintage": "OpenStreetMap（Overpass 下载日快照）", "items": out, "_files": ["education.json"]}
