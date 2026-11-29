"""Painted GTA-style terrain tiles -> web/data/terrain/tiles/{z}/{x}/{y}.png (z3..z7) + terrain.json.

Input: AWS terrarium elevation at z7 (pipeline/sources/terrain_aws.py) and the land polygons of
web/data/geo/{country,neighbors}.geojson (built first, ORDER 10/11) as the land/sea mask.

Look (GTA V pause-map inspired): muted sage/olive lowlands, warm tan/ochre deserts and dry plateaus
(an aridity field built from hand-placed soft ellipses over the known deserts/steppes — a heuristic,
see ARID), grey-brown high mountains, near-white snow above a latitude-dependent snow line,
soft multi-directional hillshade baked in. Sea is transparent (alpha 0), with an anti-aliased coast.

Every zoom is rendered from one elevation mosaic (block-averaged from z7), so there are no seams.
The raster is WGS-84 based; the GCJ-02 offset (~500 m, < 1 px at z7) is ignored, except that the
land mask is rasterised from the GCJ-02 vectors so that the coast matches the vector layers.
"""
from __future__ import annotations

import io
import json
import math
import shutil

import numpy as np
from PIL import Image, ImageDraw

from ..core.paths import ROOT, WEB_DATA
from ..core.store import atomic_write_text
from ..sources.terrain_aws import TerrainTiles

ORDER = 12
REQUIRES = ["terrain_aws"]
ZMAX = 7
ZMIN = 3
OUT = WEB_DATA / "terrain"
PREVIEW = ROOT / "docs" / "images" / "terrain_preview.png"
PREVIEW_Z = 5
OCEAN_PREVIEW = (24, 40, 56)

# Aridity heuristic: (lon, lat, radius_lon, radius_lat, weight) soft ellipses over deserts and steppes.
ARID = [
    (83.5, 39.3, 9.5, 3.0, 1.00),   # Taklamakan / whole Tarim basin (mountain rims turn rocky, not sandy)
    (92.0, 40.3, 4.0, 2.0, 1.00),   # Lop Nur / Kumtag
    (91.0, 42.8, 4.5, 1.5, 0.90),   # Turpan-Hami
    (86.5, 45.0, 4.5, 2.0, 0.85),   # Junggar / Gurbantunggut
    (94.5, 37.3, 5.0, 2.0, 0.90),   # Qaidam
    (101.5, 40.3, 6.5, 2.6, 1.00),  # Hexi corridor / Badain Jaran / Tengger / Alxa
    (106.0, 43.5, 9.0, 3.0, 0.90),  # Gobi (Inner & Outer Mongolia)
    (108.8, 39.3, 2.8, 1.5, 0.65),  # Ordos / Mu Us
    (115.5, 43.0, 3.5, 1.3, 0.45),  # Hunshandake / Xilin Gol steppe
    (81.0, 33.5, 5.0, 2.8, 0.65),   # Ngari / west Tibet (dry plateau)
    (88.5, 34.8, 6.0, 2.3, 0.50),   # Changtang
    (71.5, 27.0, 3.5, 2.6, 0.70),   # Thar
    (64.0, 31.0, 6.0, 5.0, 0.90),   # Afghanistan / Balochistan / east Iran
    (62.0, 41.5, 6.5, 3.5, 1.00),   # Karakum / Kyzylkum
    (70.0, 46.5, 10.0, 3.8, 0.40),  # Kazakh steppe
    (108.5, 37.0, 3.2, 2.0, 0.30),  # Loess plateau (yellowish, semi-arid)
]

# colour ramps: (elevation m, RGB)
HUMID = [(0, (124, 140, 98)), (400, (112, 132, 90)), (1200, (98, 120, 84)), (2200, (104, 116, 88)),
         (3200, (124, 120, 98)), (4000, (138, 126, 104)), (4800, (144, 132, 112)), (5600, (162, 156, 143))]
ARIDC = [(0, (205, 184, 140)), (800, (198, 174, 128)), (1600, (186, 160, 118)), (2800, (172, 148, 114)),
         (4000, (160, 142, 118)), (5000, (160, 148, 130)), (5400, (172, 166, 154))]
ROCK = [(0, (170, 156, 128)), (1500, (160, 146, 122)), (3000, (152, 140, 120)), (4500, (150, 142, 128)),
        (5400, (170, 166, 156))]
SATURATION = 0.88
SNOW = np.array([236, 237, 234], np.float32)


def _ramp(e, stops):
    xs = np.array([s[0] for s in stops], np.float32)
    out = np.empty(e.shape + (3,), np.float32)
    for c in range(3):
        out[..., c] = np.interp(e, xs, np.array([s[1][c] for s in stops], np.float32))
    return out


def _blur(a, r):
    """Separable box blur repeated 3x (~Gaussian) with radius r px, edge-clamped."""
    if r <= 0:
        return a
    a = a.astype(np.float32)
    for axis in (0, 1):
        for _ in range(3):
            pad = [(0, 0), (0, 0)]
            pad[axis] = (r + 1, r)
            p = np.pad(a, pad, mode="edge")
            c = np.cumsum(p, axis=axis, dtype=np.float64)
            n = a.shape[axis]
            hi = np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=axis)
            lo = np.take(c, np.arange(0, n), axis=axis)
            a = ((hi - lo) / (2 * r + 1)).astype(np.float32)
    return a


def _lat_of_rows(y_px, z):
    n = math.pi * (1 - 2 * y_px / (256.0 * 2**z))
    return np.degrees(np.arctan(np.sinh(n)))


def _lon_of_cols(x_px, z):
    return x_px / (256.0 * 2**z) * 360.0 - 180.0


def _value_noise(lon, lat, scale, seed):
    """Smooth deterministic lattice noise in [0,1] defined in lon/lat (identical at every zoom)."""
    rng = np.random.default_rng(seed)
    table = rng.random((256, 256)).astype(np.float32)
    u, v = np.broadcast_arrays(np.asarray(lon, np.float32) / scale, np.asarray(lat, np.float32) / scale)
    i, j = np.floor(u).astype(np.int64), np.floor(v).astype(np.int64)
    fu, fv = u - i, v - j
    fu, fv = fu * fu * (3 - 2 * fu), fv * fv * (3 - 2 * fv)

    def t(ii, jj):
        return table[ii % 256, jj % 256]

    return (t(i, j) * (1 - fu) * (1 - fv) + t(i + 1, j) * fu * (1 - fv)
            + t(i, j + 1) * (1 - fu) * fv + t(i + 1, j + 1) * fu * fv)


def aridity(lon, lat):
    """Heuristic dryness 0..1: soft ellipses over known deserts/steppes, edges broken up by
    low-frequency noise (1.5 deg and 0.5 deg octaves) so they do not read as blobs."""
    lon, lat = np.broadcast_arrays(lon, lat)
    keep = np.ones(lon.shape, np.float32)
    for lo, la, rx, ry, w in ARID:
        d2 = ((lon - lo) / rx) ** 2 + ((lat - la) / ry) ** 2
        keep *= 1 - w * np.exp(-d2 * 1.2)
    a = 1 - keep
    n = 0.65 * _value_noise(lon, lat, 1.5, 7) + 0.35 * _value_noise(lon, lat, 0.5, 11)
    a = a + (n - 0.5) * 0.9 * a * (1 - a) * 2
    a = np.clip((a - 0.12) / 0.7, 0, 1)
    return (a * a * (3 - 2 * a)).astype(np.float32)


EXAGGERATION = {7: 2.0, 6: 2.2, 5: 2.5, 4: 2.9, 3: 3.4}


def render(elev, land, z, X0, Y0):
    """elev: float32 (H,W) metres; land: float32 alpha 0..1; X0/Y0: global pixel offset at zoom z."""
    H, W = elev.shape
    lat = _lat_of_rows(Y0 + np.arange(H) + 0.5, z)[:, None]
    lon = _lon_of_cols(X0 + np.arange(W) + 0.5, z)[None, :]
    e = np.where(land > 0.02, np.maximum(elev, 0), 0).astype(np.float32)
    e_s = _blur(e, 1)

    # --- multi-directional hillshade (soft) ---
    mpp = 156543.034 * np.cos(np.radians(lat)) / 2**z
    gy, gx = np.gradient(e_s)
    ex = EXAGGERATION.get(z, 2.0)
    gx = gx / mpp * ex
    gy = gy / mpp * ex
    slope = np.arctan(np.hypot(gx, gy))
    # unit surface normal; image rows run south, so d/dnorth = -gy
    norm = np.sqrt(gx * gx + gy * gy + 1)
    nx, ny, nz = -gx / norm, gy / norm, 1 / norm
    alt = math.radians(45)
    shade = np.zeros_like(e)
    for az, w in ((315, 0.45), (270, 0.2), (0, 0.2), (225, 0.15)):  # light from NW mostly (cartographic)
        a = math.radians(az)
        shade += w * (nx * math.sin(a) * math.cos(alt) + ny * math.cos(a) * math.cos(alt) + nz * math.sin(alt))
    shade = shade / math.sin(alt)  # 1.0 on flat ground
    shade = _blur(shade, 1 if z >= 6 else 2)

    # --- base colour ---
    a = aridity(lon, lat)
    a = np.broadcast_to(a, e.shape)
    humid = _ramp(e_s, HUMID)
    # cooler, deeper greens in the north (taiga) and richer greens in the tropics
    north = np.clip((lat - 46) / 8, 0, 1)[..., None]
    humid = humid * (1 - 0.25 * north) + np.array([92, 116, 92], np.float32) * 0.25 * north
    south = np.clip((24 - lat) / 8, 0, 1)[..., None]
    humid = humid * (1 - 0.2 * south) + np.array([96, 132, 84], np.float32) * 0.2 * south
    # local relief (std-like) over ~20 km: sand/gravel colours only on flat ground, arid mountains turn rocky
    r_px = max(1, int(round(16 / 2 ** (ZMAX - z))))
    relief = np.sqrt(np.maximum(_blur(e_s * e_s, r_px) - _blur(e_s, r_px) ** 2, 0))
    flat = np.clip(1 - relief / 220.0, 0, 1)[..., None]
    dry = _ramp(e_s, ARIDC) * flat + _ramp(e_s, ROCK) * (1 - flat)
    col = humid * (1 - a[..., None]) + dry * a[..., None]

    # snow above a latitude-dependent snow line, less on steep faces
    snowline = 5700 - np.clip(lat - 30, 0, None) * 100.0  # ~5500 m in the Himalaya, ~4200 m in the Tianshan
    # only on summits/ridges above their surroundings, so the 4500-5000 m plateau surface stays bare
    local = _blur(e_s, max(2, int(round(24 / 2 ** (ZMAX - z)))))
    peak = np.clip((e_s - local + 50) / 400.0, 0, 1)
    snow = np.clip((e_s - snowline) / 450.0, 0, 1) * peak * (1 - 0.3 * np.clip(slope / 0.9, 0, 1))
    snow = _blur(snow * (1 - 0.35 * a), 1)  # dry plateaus hold less snow; soft edges
    col = col * (1 - snow[..., None]) + SNOW * snow[..., None]

    # apply shade: darken shadows, gently lift sun-facing slopes
    sh = np.clip(shade, 0.25, 1.35)[..., None]
    k = np.where(sh < 1, 0.9 * (sh - 1) + 1, 0.5 * (sh - 1) + 1)
    col = col * k + (sh > 1) * (sh - 1) * 25
    # soft "ambient occlusion": valleys a touch darker, ridges a touch lighter (depth without noise)
    ao = np.clip((e_s - local) / 1500.0, -0.06, 0.04)[..., None]
    col = col * (1 + ao)
    # gentle desaturation towards the GTA "paper map" look
    grey = col.mean(axis=-1, keepdims=True)
    col = grey + (col - grey) * SATURATION

    rgba = np.empty((H, W, 4), np.uint8)
    rgba[..., :3] = np.clip(col, 0, 255).astype(np.uint8)
    rgba[..., 3] = np.clip(land * 255 + 0.5, 0, 255).astype(np.uint8)
    return rgba


def _land_mask(shape_hw, X0, Y0, z, ss=2):
    """Anti-aliased land alpha (0..1) from the GCJ-02 country + neighbour polygons."""
    H, W = shape_hw
    img = Image.new("L", (W * ss, H * ss), 0)
    d = ImageDraw.Draw(img)
    scale = 256.0 * 2**z

    def proj(ring):
        a = np.asarray(ring, np.float64)
        x = (a[:, 0] + 180.0) / 360.0 * scale - X0
        r = np.radians(np.clip(a[:, 1], -85, 85))
        y = (1 - np.log(np.tan(r) + 1 / np.cos(r)) / math.pi) / 2 * scale - Y0
        return list(zip((x * ss).tolist(), (y * ss).tolist()))

    for name in ("neighbors.geojson", "country.geojson"):
        fc = json.loads((WEB_DATA / "geo" / name).read_text(encoding="utf-8"))
        for f in fc["features"]:
            g = f["geometry"]
            polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
            for p in polys:
                if len(p[0]) >= 3:
                    d.polygon(proj(p[0]), fill=255)
                for hole in p[1:]:
                    if len(hole) >= 3:
                        d.polygon(proj(hole), fill=0)
    if ss > 1:
        img = img.resize((W, H), Image.Resampling.BOX)
    return np.asarray(img, np.float32) / 255.0


def _down2(a):
    H, W = a.shape
    return a[: H // 2 * 2, : W // 2 * 2].reshape(H // 2, 2, W // 2, 2).mean(axis=(1, 3))


def _png(rgba):
    buf = io.BytesIO()
    Image.fromarray(rgba, "RGBA").save(buf, "PNG", compress_level=9)
    return buf.getvalue()


def build():
    src = TerrainTiles()
    elev, (tx0, ty0, tx1, ty1) = src.mosaic()
    print(f"    elevation mosaic {elev.shape[1]}x{elev.shape[0]} px (z{ZMAX} tiles x{tx0}-{tx1} y{ty0}-{ty1})")
    land = _land_mask(elev.shape, tx0 * 256, ty0 * 256, ZMAX)
    tiles_dir = OUT / "tiles"
    if tiles_dir.exists():
        shutil.rmtree(tiles_dir)
    total, count = 0, 0
    empty_png = _png(np.zeros((256, 256, 4), np.uint8))
    for z in range(ZMAX, ZMIN - 1, -1):
        s = ZMAX - z
        X0, Y0 = tx0 * 256 >> s, ty0 * 256 >> s
        if z < ZMAX:
            elev, land = _down2(elev), _down2(land)
        rgba = render(elev, land, z, X0, Y0)
        H, W = elev.shape
        if z == PREVIEW_Z:
            bg = Image.new("RGBA", (W, H), OCEAN_PREVIEW + (255,))
            bg.alpha_composite(Image.fromarray(rgba, "RGBA"))
            PREVIEW.parent.mkdir(parents=True, exist_ok=True)
            bg.convert("RGB").save(PREVIEW, optimize=True)
        zbytes = 0
        for ty in range(Y0 // 256, (Y0 + H - 1) // 256 + 1):
            for tx in range(X0 // 256, (X0 + W - 1) // 256 + 1):
                tile = np.zeros((256, 256, 4), np.uint8)
                gx0, gy0 = tx * 256, ty * 256
                sx0, sy0 = max(gx0, X0), max(gy0, Y0)
                sx1, sy1 = min(gx0 + 256, X0 + W), min(gy0 + 256, Y0 + H)
                tile[sy0 - gy0:sy1 - gy0, sx0 - gx0:sx1 - gx0] = rgba[sy0 - Y0:sy1 - Y0, sx0 - X0:sx1 - X0]
                data = _png(tile) if tile[..., 3].any() else empty_png
                p = tiles_dir / str(z) / str(tx) / f"{ty}.png"
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)
                zbytes += len(data)
                count += 1
        total += zbytes
        print(f"    z{z}: {zbytes / 1e6:.1f} MB")
    meta = {
        "minzoom": ZMIN, "maxzoom": ZMAX, "bounds": [70.0, 0.0, 140.0, 56.0], "tileSize": 256,
        "scheme": "xyz", "source": "terrain_aws",
        "note": "GTA 风格着色地形 + 多方向山体阴影（自制）。高程：AWS Terrain Tiles (terrarium, z7)。海洋透明。"
                "栅格基于 WGS-84，GCJ-02 偏移（约 500 m，z7 下 <1 像素）忽略；海岸线 alpha 由 GCJ-02 矢量国界/周边国家栅格化，"
                "与矢量图层吻合。z>7 由前端放大（raster source maxzoom=7）。荒漠/干旱色调为基于已知荒漠位置的启发式。",
        "attribution": "Terrain: Mapzen/Tilezen Terrain Tiles on AWS (SRTM, GMTED2010, ETOPO1 et al.)",
    }
    atomic_write_text(OUT / "terrain.json", json.dumps(meta, ensure_ascii=False, separators=(",", ":")))
    print(f"    → web/data/terrain/tiles: {count} tiles, {total / 1e6:.1f} MB; preview → docs/images/terrain_preview.png")
