"""DataV.GeoAtlas boundaries used only for the POI spatial join (point → province / city adcode).

The geo layers the map draws come from the geo agent's own source; this private copy keeps the POI
build independent of it. If web/data/geo/cities.geojson exists, the POI builder prefers it (so POI
adcodes agree exactly with the polygons on screen) and uses this copy only as a fallback.
"""
from __future__ import annotations

import json

from ..core.source import Source, SourceInfo

BASE = "https://geo.datav.aliyun.com/areas_v3/bound/"


class DatavLookup(Source):
    info = SourceInfo(
        id="poi_datav_lookup",
        title="DataV.GeoAtlas 行政区划边界（POI 空间关联用）",
        publisher="阿里云 DataV（数据源自高德开放平台）",
        homepage="https://datav.aliyun.com/portal/school/atlas/area_selector",
        license="DataV.GeoAtlas 公开数据，注明来源使用",
        description="全国省级与地级行政区边界（GCJ-02）及其行政中心点（center）。用于把机场、车站、高校、景区、港口等点要素空间关联到"
                    "所在省份与地级行政区的 adcode（直辖市以区县为单元）；Wikidata 无港口坐标时以港口所在城市的 DataV 中心点作近似位置。",
        used_for=["POI 所属省份/地级市（province_adcode / city_adcode）", "港口近似位置（兜底）"],
    )

    def fetch(self, force=False):
        country = self.download(BASE + "100000_full.json", "100000_full.json", force=force)
        for f in json.loads(country.read_text(encoding="utf-8"))["features"]:
            code = f["properties"].get("adcode")
            if not isinstance(code, int) or code % 10000:
                continue  # skip the 南海 dash-line feature (adcode "100000_JD")
            if code == 710000:  # Taiwan has no sub-level file on DataV
                continue
            self.download(BASE + f"{code}_full.json", f"{code}_full.json", force=force)

    def process(self):
        units = []
        files = ["100000_full.json"]
        country = json.loads((self.raw_dir / "100000_full.json").read_text(encoding="utf-8"))
        provinces = []
        for f in country["features"]:
            p = f["properties"]
            if not isinstance(p.get("adcode"), int) or p["adcode"] % 10000:
                continue
            provinces.append({"adcode": p["adcode"], "name": p["name"], "center": p.get("center"),
                              "geometry": f["geometry"]})
            path = self.raw_dir / f"{p['adcode']}_full.json"
            if not path.exists():
                units.append({"adcode": p["adcode"], "name": p["name"], "province_adcode": p["adcode"],
                              "center": p.get("center"), "geometry": f["geometry"]})
                continue
            files.append(path.name)
            for g in json.loads(path.read_text(encoding="utf-8"))["features"]:
                q = g["properties"]
                if not isinstance(q.get("adcode"), int) or not g.get("geometry"):
                    continue
                units.append({"adcode": q["adcode"], "name": q["name"], "province_adcode": p["adcode"],
                              "center": q.get("center"), "geometry": g["geometry"]})
        return {"vintage": "DataV.GeoAtlas areas_v3（下载日快照）", "provinces": provinces, "cities": units,
                "_files": files}
