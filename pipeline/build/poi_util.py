"""Helpers for the POI builders (no build() here, so the CLI does not run this module).

* AdminJoin – point (GCJ-02) → (province_adcode, city_adcode) by point-in-polygon
* simplify() – Douglas-Peucker for coordinate lists
* write_fc() – compact GeoJSON FeatureCollection to web/data/poi/
"""
from __future__ import annotations

import json
import math

from ..core.coords import wgs84_to_gcj02
from ..core.paths import WEB_DATA
from ..core.store import atomic_write_text, load_interim

POI = WEB_DATA / "poi"
# Rough envelope of China incl. Taiwan, South China Sea islands (used by checks and tile filters)
CHINA_BBOX = (73.0, 3.0, 136.0, 54.0)


def gcj(lng: float, lat: float) -> list[float]:
    x, y = wgs84_to_gcj02(lng, lat)
    return [round(x, 5), round(y, 5)]


def _rings(geom):
    if geom["type"] == "Polygon":
        return [geom["coordinates"]]
    if geom["type"] == "MultiPolygon":
        return geom["coordinates"]
    return []


def _in_ring(x, y, ring) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


class _Poly:
    def __init__(self, props: dict, geom: dict):
        self.props = props
        self.polys = _rings(geom)
        xs = [p[0] for poly in self.polys for p in poly[0]]
        ys = [p[1] for poly in self.polys for p in poly[0]]
        self.bbox = (min(xs), min(ys), max(xs), max(ys)) if xs else (0, 0, 0, 0)

    def contains(self, x, y) -> bool:
        b = self.bbox
        if not (b[0] <= x <= b[2] and b[1] <= y <= b[3]):
            return False
        for poly in self.polys:
            if _in_ring(x, y, poly[0]) and not any(_in_ring(x, y, h) for h in poly[1:]):
                return True
        return False

    def dist2(self, x, y) -> float:
        """Squared distance (deg²) to the nearest vertex – for points just off the coastline."""
        return min((p[0] - x) ** 2 + (p[1] - y) ** 2 for poly in self.polys for p in poly[0])


class AdminJoin:
    """Point-in-polygon against city polygons (geo agent's cities.geojson if present, else poi_datav_lookup)."""

    def __init__(self):
        geo = WEB_DATA / "geo" / "cities.geojson"
        self.cities: list[_Poly] = []
        self.provinces: list[_Poly] = []
        self.origin = None
        if geo.exists():
            try:
                for f in json.loads(geo.read_text(encoding="utf-8"))["features"]:
                    p = f["properties"]
                    if p.get("adcode") and f.get("geometry"):
                        self.cities.append(_Poly({"adcode": int(p["adcode"]),
                                                  "province_adcode": int(p.get("province_adcode") or int(p["adcode"]) // 10000 * 10000)},
                                                 f["geometry"]))
                self.origin = "web/data/geo/cities.geojson"
            except Exception as exc:  # malformed/in-progress file from the geo agent → fall back
                print(f"    ! cannot use web/data/geo/cities.geojson ({exc}); falling back to poi_datav_lookup")
                self.cities = []
        lk = load_interim("poi_datav_lookup")
        if not self.cities:
            self.cities = [_Poly({"adcode": c["adcode"], "province_adcode": c["province_adcode"]}, c["geometry"])
                           for c in lk["cities"]]
            self.origin = "poi_datav_lookup"
        self.provinces = [_Poly({"adcode": p["adcode"]}, p["geometry"]) for p in lk["provinces"]]
        self.hits = self.near = self.miss = 0

    def lookup(self, lng: float, lat: float, snap_deg: float = 0.25) -> tuple[int | None, int | None]:
        for c in self.cities:
            if c.contains(lng, lat):
                self.hits += 1
                return c.props["province_adcode"], c.props["adcode"]
        # offshore/coastal points (ports, island airports): nearest unit within snap_deg
        cand = [c for c in self.cities if c.bbox[0] - snap_deg <= lng <= c.bbox[2] + snap_deg
                and c.bbox[1] - snap_deg <= lat <= c.bbox[3] + snap_deg]
        best = min(cand, key=lambda c: c.dist2(lng, lat), default=None)
        if best is not None and best.dist2(lng, lat) <= snap_deg ** 2:
            self.near += 1
            return best.props["province_adcode"], best.props["adcode"]
        for p in self.provinces:  # e.g. Taiwan (no city level on DataV)
            if p.contains(lng, lat):
                self.hits += 1
                return p.props["adcode"], None
        self.miss += 1
        return None, None

    def in_china(self, lng, lat) -> bool:
        return any(p.contains(lng, lat) for p in self.provinces)

    def summary(self) -> str:
        return f"adcode join ({self.origin}): {self.hits} inside, {self.near} snapped to nearest, {self.miss} outside"


def add_admin(features: list[dict], join: AdminJoin) -> None:
    for f in features:
        if f["geometry"]["type"] != "Point":
            continue
        pa, ca = join.lookup(*f["geometry"]["coordinates"])
        f["properties"]["province_adcode"] = pa
        f["properties"]["city_adcode"] = ca


def _perp2(p, a, b):
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    if dx == 0 and dy == 0:
        return (p[0] - ax) ** 2 + (p[1] - ay) ** 2
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy)))
    return (p[0] - ax - t * dx) ** 2 + (p[1] - ay - t * dy) ** 2


def simplify(pts: list, tol: float) -> list:
    """Iterative Douglas-Peucker (tolerance in degrees)."""
    n = len(pts)
    if n <= 2:
        return list(pts)
    keep = [False] * n
    keep[0] = keep[-1] = True
    tol2 = tol * tol
    stack = [(0, n - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        a, b = pts[i], pts[j]
        dmax, idx = -1.0, -1
        for k in range(i + 1, j):
            d = _perp2(pts[k], a, b)
            if d > dmax:
                dmax, idx = d, k
        if dmax > tol2:
            keep[idx] = True
            stack.append((i, idx))
            stack.append((idx, j))
    return [p for p, k in zip(pts, keep) if k]


def line_len_deg(pts) -> float:
    return sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1))


def feature(geom_type: str, coords, props: dict) -> dict:
    return {"type": "Feature", "geometry": {"type": geom_type, "coordinates": coords}, "properties": props}


def write_fc(name: str, features: list[dict], meta: dict | None = None) -> int:
    fc = {"type": "FeatureCollection", "features": features}
    if meta:
        fc["meta"] = meta
    text = json.dumps(fc, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    atomic_write_text(POI / name, text)
    size = len(text.encode("utf-8"))
    print(f"    → web/data/poi/{name} ({len(features)} features, {size / 1e3:.0f} kB)")
    return size
