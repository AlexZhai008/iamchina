"""Natural Earth 1:10m: neighbouring countries (China point-of-view), rivers and lakes.

GeoJSON files pinned to the natural-earth-vector release tag, so content (and sha256) cannot change
under the same URL. Coordinates stay WGS-84 here; the builder (pipeline/build/geo_natural.py)
converts to GCJ-02, clips and simplifies.
"""
from __future__ import annotations

import json

from ..core.source import Source, SourceInfo

TAG = "v5.1.2"
BASE = f"https://raw.githubusercontent.com/nvkelso/natural-earth-vector/{TAG}/geojson"
BBOX = (40.0, -15.0, 165.0, 65.0)  # window around China kept for neighbours
WATER_BBOX = (68.0, 0.0, 142.0, 56.0)  # rivers / lakes window
CHINA_A3 = {"CHN", "TWN", "HKG", "MAC"}  # China (incl. Taiwan, HK, Macau) comes from DataV


def _bbox(coords):
    xs, ys = [], []

    def walk(c):
        if c and isinstance(c[0], (int, float)):
            xs.append(c[0]); ys.append(c[1])
        else:
            for x in c:
                walk(x)

    walk(coords)
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def _hits(geom, box):
    b = _bbox(geom["coordinates"])
    if b is None:
        return False
    x0, y0, x1, y1 = b
    return not (x1 < box[0] or x0 > box[2] or y1 < box[1] or y0 > box[3])


class NaturalEarth(Source):
    info = SourceInfo(
        id="natural_earth",
        title="Natural Earth 1:10m（中国视角国界、河流、湖泊）",
        publisher="Natural Earth (NACIS)",
        homepage="https://www.naturalearthdata.com/",
        license="Public domain",
        description="周边国家/地区面使用 Natural Earth 1:10m admin_0 的中国视角（POV/worldview=CHN）版本；"
        f"主要河流（rivers_lake_centerlines）与湖泊（lakes）。文件固定为 natural-earth-vector {TAG}。"
        "WGS-84 坐标已转换为 GCJ-02。",
        used_for=["周边国家/地区", "主要河流", "主要湖泊"],
    )

    FILES = ["ne_10m_admin_0_countries_chn", "ne_10m_rivers_lake_centerlines", "ne_10m_lakes"]

    def _path(self, name):
        return f"{TAG}/{name}.geojson"

    def fetch(self, force=False):
        for name in self.FILES:
            self.download(f"{BASE}/{name}.geojson", self._path(name), force=force)

    def _features(self, name):
        return json.loads((self.raw_dir / self._path(name)).read_text(encoding="utf-8"))["features"]

    def process(self):
        countries = []
        for f in self._features("ne_10m_admin_0_countries_chn"):
            p = f["properties"]
            a3 = p.get("ADM0_A3")
            if a3 in CHINA_A3 or not f["geometry"] or not _hits(f["geometry"], BBOX):
                continue
            countries.append({"a3": a3, "name_en": p.get("NAME") or p.get("ADMIN"), "name_zh": p.get("NAME_ZH"),
                              "geometry": f["geometry"]})
        rivers = []
        for f in self._features("ne_10m_rivers_lake_centerlines"):
            p = f["properties"]
            if not f["geometry"] or not _hits(f["geometry"], WATER_BBOX):
                continue
            rivers.append({"name_en": p.get("name"), "name_zh": p.get("name_zh"), "scalerank": p.get("scalerank"),
                           "featurecla": p.get("featurecla"), "geometry": f["geometry"]})
        lakes = []
        for f in self._features("ne_10m_lakes"):
            p = f["properties"]
            if not f["geometry"] or not _hits(f["geometry"], WATER_BBOX):
                continue
            lakes.append({"name_en": p.get("name"), "name_zh": p.get("name_zh"), "scalerank": p.get("scalerank"),
                          "featurecla": p.get("featurecla"), "geometry": f["geometry"]})
        print(f"    {len(countries)} neighbours, {len(rivers)} rivers, {len(lakes)} lakes in window")
        return {
            "vintage": f"Natural Earth {TAG} (1:10m)",
            "_files": [self._path(n) for n in self.FILES],
            "countries": countries,
            "rivers": rivers,
            "lakes": lakes,
        }
