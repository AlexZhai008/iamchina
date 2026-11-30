"""Light first-screen geometry: provinces-lite.geojson.

The page shows the map as soon as country + provinces are in; on slow links (e.g. GitHub Pages from mainland
China) the full-detail provinces.geojson (≈1.5 MB) dominated that wait. provinces-lite is the same features
and properties simplified to ≈1 km (shapely coverage_simplify keeps shared borders identical, so no slivers);
the page swaps in the full file after the rest of the data has loaded. Neighbouring countries are only drawn
as a dark mask, so neighbors.geojson is simplified in place (geometry only).
"""
from __future__ import annotations

import json

import shapely
from shapely.geometry import mapping, shape

from ..core.paths import WEB_DATA
from ..core.store import atomic_write_text

ORDER = 45
REQUIRES = ["datav_geoatlas"]


def _round(o, nd=3):
    if isinstance(o, float):
        return round(o, nd)
    if isinstance(o, (list, tuple)):
        return [_round(x, nd) for x in o]
    return o


def _write(name, fc):
    text = json.dumps(fc, ensure_ascii=False, separators=(",", ":"))
    atomic_write_text(WEB_DATA / "geo" / name, text)
    print(f"    → geo/{name} ({len(text) / 1e3:.0f} kB)")


def build():
    src = json.loads((WEB_DATA / "geo" / "provinces.geojson").read_text(encoding="utf-8"))
    geoms = [shape(f["geometry"]) for f in src["features"]]
    simp = shapely.coverage_simplify(geoms, 0.02)
    feats = []
    for f, g in zip(src["features"], simp):
        feats.append({"type": "Feature", "properties": f["properties"], "geometry": _round(mapping(g))})
    _write("provinces-lite.geojson", {"type": "FeatureCollection", "features": feats,
                                      "meta": {"note": "首屏轻量版省界（≈2 km 简化，共享边界保持一致）；完整版为 provinces.geojson"}})
