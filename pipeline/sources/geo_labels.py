"""Hand-placed geographic name labels (seas, straits, islands) for ocean_labels.geojson.

These are standard Chinese geographic names (国家地名 / 中国地图常用标注) placed at fixed,
approximate label positions chosen by the project (WGS-84 here; the builder converts to GCJ-02).
Positions are cartographic label anchors, not survey coordinates. Nothing is downloaded; the table
below is the source and is written to data/raw/geo_labels/labels.json for provenance.
"""
from __future__ import annotations

import json

from ..core.source import Source, SourceInfo
from ..core.store import atomic_write_text

# name, kind (sea|strait|island), rank (1 = show first), [lng, lat] WGS-84 label anchor
LABELS = [
    ("渤海", "sea", 1, [120.0, 39.0]),
    ("黄海", "sea", 1, [123.3, 35.5]),
    ("东海", "sea", 1, [125.0, 29.0]),
    ("南海", "sea", 1, [115.0, 16.5]),
    ("日本海", "sea", 2, [134.5, 40.5]),
    ("菲律宾海", "sea", 2, [131.0, 20.0]),
    ("太平洋", "sea", 1, [140.0, 27.0]),
    ("孟加拉湾", "sea", 2, [89.0, 15.5]),
    ("北部湾", "sea", 2, [108.0, 20.6]),
    ("台湾海峡", "strait", 2, [119.7, 24.3]),
    ("琼州海峡", "strait", 3, [110.2, 20.15]),
    ("渤海海峡", "strait", 3, [121.0, 38.35]),
    ("巴士海峡", "strait", 3, [121.0, 21.2]),
    ("朝鲜海峡", "strait", 3, [129.2, 34.6]),
    ("马六甲海峡", "strait", 3, [100.5, 3.0]),
    ("南海诸岛", "island", 1, [116.5, 12.0]),
    ("东沙群岛", "island", 2, [116.8, 20.7]),
    ("西沙群岛", "island", 2, [112.0, 16.5]),
    ("中沙群岛", "island", 2, [114.3, 15.7]),
    ("南沙群岛", "island", 2, [114.0, 9.5]),
    ("黄岩岛", "island", 3, [117.75, 15.15]),
    ("曾母暗沙", "island", 3, [112.28, 3.97]),
    ("钓鱼岛", "island", 3, [123.47, 25.74]),
    ("赤尾屿", "island", 3, [124.56, 25.92]),
    ("澎湖列岛", "island", 3, [119.58, 23.55]),
    ("舟山群岛", "island", 3, [122.25, 30.05]),
    ("海南岛", "island", 2, [109.8, 19.0]),
    ("台湾岛", "island", 2, [121.0, 23.6]),
    ("崇明岛", "island", 3, [121.55, 31.62]),
]


class GeoLabels(Source):
    info = SourceInfo(
        id="geo_labels",
        title="海域、海峡、岛屿名称标注（手工定位）",
        publisher="ChinaMap 项目（地名依据国家标准地名用法）",
        homepage="https://dmfw.mca.gov.cn/",
        license="项目自有（地名为公共知识；坐标为示意性标注锚点）",
        description="渤海、黄海、东海、南海、台湾海峡、南海诸岛等地理名称的标注点。名称为标准中文地名，"
        "位置为制图用的大致标注锚点（非测量坐标），WGS-84 定义后转换为 GCJ-02。",
        used_for=["海域/海峡/岛屿名称标注"],
    )

    def fetch(self, force=False):
        rows = [{"name": n, "kind": k, "rank": r, "lnglat": ll} for n, k, r, ll in LABELS]
        atomic_write_text(self.raw_dir / "labels.json", json.dumps(rows, ensure_ascii=False, indent=1))

    def process(self):
        p = self.raw_dir / "labels.json"
        if not p.exists():
            self.fetch()
        return {"vintage": "manual label table", "_files": ["labels.json"],
                "labels": json.loads(p.read_text(encoding="utf-8"))}
