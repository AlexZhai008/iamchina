"""Shared helpers for the geo builders (GeoJSON writing, rounding, Douglas-Peucker via shapely)."""
from __future__ import annotations

import json

import shapely
from shapely.geometry import mapping

from ..core.paths import WEB_DATA
from ..core.store import atomic_write_text

GEO = WEB_DATA / "geo"


def _round(c, nd):
    if c and isinstance(c[0], (int, float)):
        return [round(c[0], nd), round(c[1], nd)]
    return [_round(x, nd) for x in c]


def _dedupe(c):
    """Drop consecutive duplicate positions produced by rounding (recursively)."""
    if c and c[0] and isinstance(c[0][0], (int, float)):
        out = [c[0]]
        for p in c[1:]:
            if p != out[-1]:
                out.append(p)
        return out
    return [_dedupe(x) for x in c]


def geom_json(g, nd: int = 5) -> dict:
    m = mapping(g)
    return {"type": m["type"], "coordinates": _dedupe(_round(json.loads(json.dumps(m["coordinates"])), nd))}


def feature(geom, props: dict, nd: int = 5) -> dict:
    gj = geom if isinstance(geom, dict) else geom_json(geom, nd)
    return {"type": "Feature", "properties": props, "geometry": gj}


def write_fc(name: str, features: list, meta: dict | None = None) -> int:
    fc = {"type": "FeatureCollection", "features": features}
    if meta:
        fc["meta"] = meta
    text = json.dumps(fc, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    atomic_write_text(GEO / name, text)
    print(f"    → web/data/geo/{name} ({len(text.encode('utf-8')) / 1e3:.0f} kB, {len(features)} features)")
    return len(text.encode("utf-8"))


def polygonal(g):
    """Keep only the (Multi)Polygon part of a geometry (drops stray lines/points from overlays)."""
    if g.is_empty:
        return g
    if g.geom_type in ("Polygon", "MultiPolygon"):
        return g
    parts = [p for p in shapely.get_parts(g) if p.geom_type in ("Polygon", "MultiPolygon")]
    return shapely.union_all(parts) if parts else shapely.Polygon()
