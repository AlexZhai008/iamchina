"""DataV.GeoAtlas administrative boundaries (Aliyun; derived from AutoNavi/高德). Already GCJ-02.

Files: 100000_full.json (34 provinces + the South China Sea dashed line "100000_JD"),
100000.json (country outline), <province>_full.json (prefecture-level children of each
province; Taiwan has none, so 710000.json) and <province>.json (province outline).
process() only parses and normalises; simplification happens in pipeline/build/geo_admin.py.
"""
from __future__ import annotations

import json

from ..core.source import Source, SourceInfo

BASE = "https://geo.datav.aliyun.com/areas_v3/bound"


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


class DataV(Source):
    info = SourceInfo(
        id="datav_geoatlas",
        title="DataV.GeoAtlas 行政区划边界（areas_v3）",
        publisher="阿里云 DataV（数据源自高德开放平台）",
        homepage="https://datav.aliyun.com/portal/school/atlas/area_selector",
        license="Free for use per DataV.GeoAtlas terms; boundaries derived from AutoNavi (高德) data. Not a 标准地图.",
        description="国界、省界、地级行政区边界及南海断续线（GCJ-02）。国界与省界由地级单元融合得到以保证拓扑一致；"
        "地图仅为数据可视化示意，非标准地图。",
        used_for=["国界", "省级行政区", "地级行政区", "南海断续线"],
    )

    def _province_codes(self) -> list[int]:
        d = _load(self.raw_dir / "100000_full.json")
        return [f["properties"]["adcode"] for f in d["features"] if isinstance(f["properties"].get("adcode"), int)]

    def fetch(self, force=False):
        self.download(f"{BASE}/100000_full.json", "100000_full.json", force=force)
        self.download(f"{BASE}/100000.json", "100000.json", force=force)
        for code in self._province_codes():
            self.download(f"{BASE}/{code}.json", f"{code}.json", force=force)
            if code != 710000:  # Taiwan: DataV publishes no children (…_full.json is 404)
                self.download(f"{BASE}/{code}_full.json", f"{code}_full.json", force=force)

    def process(self):
        full = _load(self.raw_dir / "100000_full.json")
        files = ["100000_full.json", "100000.json"]
        provinces, nanhai = [], None
        for f in full["features"]:
            p = f["properties"]
            if p.get("adchar") == "JD" or p.get("adcode") == "100000_JD":
                nanhai = f["geometry"]
                continue
            provinces.append({"adcode": p["adcode"], "name": p["name"], "center": p.get("center"),
                              "centroid": p.get("centroid"), "geometry": f["geometry"]})
        units = []
        for prov in provinces:
            code = prov["adcode"]
            outline = _load(self.raw_dir / f"{code}.json")["features"][0]["geometry"]
            files.append(f"{code}.json")
            prov["outline"] = outline
            children = []
            fp = self.raw_dir / f"{code}_full.json"
            if fp.exists():
                files.append(f"{code}_full.json")
                for c in _load(fp)["features"]:
                    cp = c["properties"]
                    children.append({"adcode": cp["adcode"], "name": cp["name"], "level": cp.get("level"),
                                     "center": cp.get("center"), "centroid": cp.get("centroid"),
                                     "geometry": c["geometry"]})
            prov["children"] = children
        country = _load(self.raw_dir / "100000.json")["features"][0]["geometry"]
        return {
            "vintage": "DataV.GeoAtlas areas_v3 (retrieved " + _retrieved(self) + ")",
            "_files": files,
            "country": country,
            "nanhai": nanhai,
            "provinces": provinces,
        }


def _retrieved(src) -> str:
    from ..core.fetch import read_manifest
    m = read_manifest(src.id).get("100000_full.json")
    return m["retrieved"][:10] if m else "?"
