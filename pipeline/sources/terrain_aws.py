"""Elevation: AWS Open Data "Terrain Tiles" (Mapzen/Tilezen terrarium encoding), zoom 7.

Terrarium PNG: elevation_m = R*256 + G + B/256 - 32768, Web-Mercator XYZ, 256 px, WGS-84 based.
Zoom 7 (~1.2 km/px at the equator, ~0.7 km at 55N) over the map bounds [70,0,140,56]: 26 x 25 = 650 tiles.
The builder pipeline/build/geo_terrain.py turns them into painted GTA-style tiles.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from ..core.source import Source, SourceInfo

URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
Z = 7
BOUNDS = (70.0, 0.0, 140.0, 56.0)


def lng2x(lng, z):
    return (lng + 180.0) / 360.0 * 2**z


def lat2y(lat, z):
    r = math.radians(lat)
    return (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * 2**z


def tile_range(z=Z, bounds=BOUNDS):
    w, s, e, n = bounds
    x0, x1 = int(lng2x(w, z)), int(math.ceil(lng2x(e, z))) - 1
    y0, y1 = int(lat2y(n, z)), int(math.ceil(lat2y(s, z))) - 1
    return x0, y0, x1, y1


def decode(path: Path) -> np.ndarray:
    from PIL import Image

    a = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)
    return a[..., 0] * 256.0 + a[..., 1] + a[..., 2] / 256.0 - 32768.0


class TerrainTiles(Source):
    info = SourceInfo(
        id="terrain_aws",
        title="Terrain Tiles（AWS Open Data，terrarium 编码高程瓦片）",
        publisher="Mapzen / Linux Foundation Tilezen，托管于 AWS Open Data Registry",
        homepage="https://registry.opendata.aws/terrain-tiles/",
        license="Open data; attribution required. Sources incl. SRTM, GMTED2010, ETOPO1 (public domain), "
        "and others — see https://github.com/tilezen/joerd/blob/master/docs/attribution.md",
        description="缩放级 7 的地形高程瓦片（约 0.7–1.2 km/像素），用于生成 GTA 风格的着色地形底图（含多方向山体阴影）。",
        used_for=["地形底图（着色+山体阴影）"],
    )

    def tiles(self):
        x0, y0, x1, y1 = tile_range()
        return [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]

    def rel(self, x, y):
        return f"{Z}/{x}/{y}.png"

    def fetch(self, force=False, workers: int = 8):
        """Download the tiles with a small thread pool (S3 latency dominates; sequential is ~4 tiles/s).

        Same provenance as core.fetch.download: cached files are kept, each file gets a manifest entry
        (url, sha256, bytes, retrieved); the manifest is written under a lock in batches.
        """
        import hashlib
        import json as _json
        import threading
        import urllib.request
        from concurrent.futures import ThreadPoolExecutor
        from datetime import datetime, timezone

        from ..core import fetch as F
        from ..core.store import atomic_write_text

        tiles = self.tiles()
        manifest = F.read_manifest(self.id)
        todo = [t for t in tiles if force or not (self.raw_dir / self.rel(*t)).exists() or self.rel(*t) not in manifest]
        print(f"    {len(tiles)} terrarium tiles at z{Z}, {len(todo)} to download")
        if todo and F.OFFLINE:
            raise F.OfflineError(f"--offline: {len(todo)} terrain tiles not cached")
        lock = threading.Lock()

        def save():
            atomic_write_text(F.manifest_path(self.id), _json.dumps(manifest, indent=2, sort_keys=True))

        def one(t):
            url, rel = URL.format(z=Z, x=t[0], y=t[1]), self.rel(*t)
            dest = self.raw_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            for attempt in range(F.RETRIES):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": F.USER_AGENT})
                    with urllib.request.urlopen(req, timeout=120) as r:
                        data = r.read()
                    if not data.startswith(b"\x89PNG"):
                        raise F.UnexpectedContentError(f"{url}: not a PNG")
                    break
                except Exception:
                    if attempt == F.RETRIES - 1:
                        raise
            tmp = dest.with_name(dest.name + ".part")
            tmp.write_bytes(data)
            tmp.replace(dest)
            with lock:
                manifest[rel] = {"url": url, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
                                 "retrieved": datetime.now(timezone.utc).isoformat(timespec="seconds")}
                if len(manifest) % 50 == 0:
                    save()

        try:
            with ThreadPoolExecutor(workers) as ex:
                for i, _ in enumerate(ex.map(one, todo), 1):
                    if i % 100 == 0:
                        print(f"      {i}/{len(todo)}")
        finally:
            with lock:
                save()

    def mosaic(self) -> tuple[np.ndarray, tuple[int, int, int, int]]:
        """Float32 elevation mosaic over tile_range() and that range (x0, y0, x1, y1)."""
        x0, y0, x1, y1 = tile_range()
        out = np.zeros(((y1 - y0 + 1) * 256, (x1 - x0 + 1) * 256), dtype=np.float32)
        for x, y in self.tiles():
            out[(y - y0) * 256:(y - y0 + 1) * 256, (x - x0) * 256:(x - x0 + 1) * 256] = decode(self.raw_dir / self.rel(x, y))
        return out, (x0, y0, x1, y1)

    def process(self):
        missing = [t for t in self.tiles() if not (self.raw_dir / self.rel(*t)).exists()]
        if missing:
            raise FileNotFoundError(f"{len(missing)} terrarium tiles missing; run fetch terrain_aws")
        return {"vintage": "AWS Terrain Tiles (terrarium), z7", "_files": [self.rel(*t) for t in self.tiles()],
                "z": Z, "tile_range": list(tile_range()), "bounds": list(BOUNDS)}
