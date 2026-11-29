"""Natural Earth -> web/data/geo/{neighbors,rivers,lakes}.geojson; manual labels -> ocean_labels.geojson.

* neighbors: NE 1:10m admin_0 China-POV countries in a 40-165E / -15-65N window, WGS-84 -> GCJ-02,
  China (CHN/TWN/HKG/MAC, and the separately listed 黄岩岛 SCR) excluded because China comes from
  DataV. Each neighbour is cut against the DataV country polygon and the sliver gaps along the land
  border are given to the neighbour, so the two datasets meet without gaps or overlaps.
* rivers / lakes: NE 1:10m, Chinese names from NE name_zh (lakes) or from the RIVER_ZH table below.
* ocean_labels: fixed label points (source "geo_labels", see pipeline/sources/geo_labels.py).
"""
from __future__ import annotations

import json

import numpy as np
import shapely
from shapely.geometry import box, shape
from shapely.strtree import STRtree

from ..core.coords import wgs84_to_gcj02
from ..core.store import load_interim
from ._geo_util import GEO, feature, polygonal, write_fc

ORDER = 11
REQUIRES = ["natural_earth", "geo_labels", "datav_geoatlas"]
GRID = 1e-5
NEIGHBOR_BOX = (40.0, -15.0, 165.0, 65.0)
WATER_CLIP = (60.0, -5.0, 150.0, 60.0)  # rivers are cut to this window
EXCLUDE = {"SCR"}  # Scarborough Shoal (黄岩岛) is Chinese territory; it is not a neighbour

_A, _EE = 6378245.0, 0.00669342162296594323


def gcj_np(xy: np.ndarray) -> np.ndarray:
    """Vectorised copy of core.coords.wgs84_to_gcj02 (same constants, same out-of-China box)."""
    lng, lat = xy[:, 0], xy[:, 1]
    x, y = lng - 105.0, lat - 35.0
    pi = np.pi
    tlat = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * np.sqrt(np.abs(x))
    tlat += (20.0 * np.sin(6.0 * x * pi) + 20.0 * np.sin(2.0 * x * pi)) * 2.0 / 3.0
    tlat += (20.0 * np.sin(y * pi) + 40.0 * np.sin(y / 3.0 * pi)) * 2.0 / 3.0
    tlat += (160.0 * np.sin(y / 12.0 * pi) + 320 * np.sin(y * pi / 30.0)) * 2.0 / 3.0
    tlng = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * np.sqrt(np.abs(x))
    tlng += (20.0 * np.sin(6.0 * x * pi) + 20.0 * np.sin(2.0 * x * pi)) * 2.0 / 3.0
    tlng += (20.0 * np.sin(x * pi) + 40.0 * np.sin(x / 3.0 * pi)) * 2.0 / 3.0
    tlng += (150.0 * np.sin(x / 12.0 * pi) + 300.0 * np.sin(x / 30.0 * pi)) * 2.0 / 3.0
    radlat = lat / 180.0 * pi
    magic = 1 - _EE * np.sin(radlat) ** 2
    sq = np.sqrt(magic)
    dlat = (tlat * 180.0) / ((_A * (1 - _EE)) / (magic * sq) * pi)
    dlng = (tlng * 180.0) / (_A / sq * np.cos(radlat) * pi)
    inside = (lng >= 72.004) & (lng <= 137.8347) & (lat >= 0.8293) & (lat <= 55.8271)
    out = xy.copy()
    out[inside, 0] += dlng[inside]
    out[inside, 1] += dlat[inside]
    return out


def to_gcj(g):
    return shapely.transform(g, gcj_np)


# NE river names (English, as in ne_10m_rivers_lake_centerlines) -> standard Chinese geographic names.
RIVER_ZH = {
    "Chang Jiang": "长江", "Yangtze": "长江", "Jinsha": "金沙江", "Tongtian": "通天河", "Tuotuo": "沱沱河",
    "Huang": "黄河", "Huang He": "黄河", "Yellow": "黄河", "Heilong Jiang": "黑龙江", "Amur": "黑龙江（阿穆尔河）",
    "Lancang": "澜沧江", "Mekong": "湄公河", "Nu": "怒江", "Salween": "萨尔温江", "Yarlung": "雅鲁藏布江",
    "Yarlung Zangbo": "雅鲁藏布江", "Brahmaputra": "布拉马普特拉河", "Dihang": "迪杭河", "Ertix": "额尔齐斯河",
    "Ertis": "额尔齐斯河", "Irtysh": "额尔齐斯河", "Xi": "西江", "Zhu": "珠江", "Pearl": "珠江",
    "Hongshui": "红水河", "Nanpan": "南盘江", "Beipan": "北盘江", "Xun": "浔江", "Qian": "黔江", "Yu": "郁江",
    "You": "右江", "Zuo": "左江", "Liu": "柳江", "Gui": "桂江", "Bei": "北江", "Dong": "东江", "Huai": "淮河",
    "Huai He": "淮河", "Han": "汉江", "Han Shui": "汉江", "Songhua": "松花江", "Songhua Jiang": "松花江",
    "Liao": "辽河", "Liao He": "辽河", "Yalu": "鸭绿江", "Tarim": "塔里木河", "Ili": "伊犁河", "Yili": "伊犁河",
    "Wei": "渭河", "Wei He": "渭河", "Fen": "汾河", "Jialing": "嘉陵江", "Min": "岷江", "Wu": "乌江",
    "Xiang": "湘江", "Gan": "赣江", "Yuan": "沅江", "Nen": "嫩江", "Nen Jiang": "嫩江", "Ussuri": "乌苏里江",
    "Wusuli": "乌苏里江", "Hailar": "海拉尔河", "Argun’": "额尔古纳河", "Argun": "额尔古纳河", "Ergun": "额尔古纳河",
    "Indus": "印度河", "Shiquan": "狮泉河", "Ganges": "恒河", "Ayeyarwady": "伊洛瓦底江", "Irrawaddy": "伊洛瓦底江",
    "Irrawaddy Delta": "伊洛瓦底江", "Nmai": "恩梅开江", "Ob": "鄂毕河", "Lena": "勒拿河", "Selenga": "色楞格河",
    "Dadu": "大渡河", "Yalong": "雅砻江", "Lhasa": "拉萨河", "Tumen": "图们江", "Qiantang": "钱塘江",
    "Yong": "邕江", "Maquan": "马泉河", "Za": "扎曲", "Hotan": "和田河", "Yarkant": "叶尔羌河", "Aksu": "阿克苏河",
    "Kaidu": "开都河", "Shule": "疏勒河", "Hei": "黑河", "Ruo": "弱水", "Datong": "大通河", "Huangshui": "湟水",
    "Tao": "洮河", "Luo": "洛河", "Yi": "伊河", "Sha": "沙河", "Ying": "颍河", "Si": "泗河", "Yuan Jiang": "元江",
    "Red": "红河", "Song Hong": "红河", "Da": "沱江（黑水河）", "Kherlen": "克鲁伦河", "Herlen": "克鲁伦河",
    "Kerulen": "克鲁伦河", "Hulan": "呼兰河", "Mudan": "牡丹江", "Hun": "浑河", "Daling": "大凌河",
    "Luan": "滦河", "Yongding": "永定河", "Hai": "海河", "Chao": "潮河", "Zhang": "漳河", "Ziya": "子牙河",
    "Hutuo": "滹沱河", "Sanggan": "桑干河", "Xiliao": "西辽河", "Xar Moron": "西拉木伦河", "Lao Ha": "老哈河",
    "Qing": "清江", "Li": "澧水", "Zi": "资水", "Fu": "抚河", "Xin": "信江", "Rao": "饶河", "Min Jiang": "闽江",
    "Jiulong": "九龙江", "Han Jiang": "韩江", "Ou": "瓯江", "Fuchun": "富春江", "Xinan": "新安江",
    "Tuo": "沱江", "Fu Jiang": "涪江", "Qu": "渠江", "Bailong": "白龙江", "Chishui": "赤水河",
    "Yuan (Red)": "元江", "Panj": "喷赤河", "Amu  Darya": "阿姆河", "Syr  Darya": "锡尔河", "Naryn": "纳伦河",
    "Kyzyl-Khem": "小叶尼塞河", "Malyy Yenisey": "小叶尼塞河", "Verkhniy Yenisey": "上叶尼塞河",
    "Shishhid Gol": "锡什希德河", "Ideriyn": "伊德尔河", "Tobol": "托博尔河", "Godävari": "戈达瓦里河",
    "Pamir": "帕米尔河", "Quan": "泉河",
    "Bogcang": "波仓藏布", "Buh": "布哈河", "Chaor": "绰尔河", "Dali": "大理河", "Dam": "当曲", "Dan": "丹江",
    "Di’er Songhua": "第二松花江", "Duliu": "独流减河", "Erdao": "二道江", "Ghäghara": "格尔纳利河",
    "Hong": "洪河", "Huan": "环江", "Ile": "伊犁河", "Jing": "泾河", "Konqi": "孔雀河", "Künes": "巩乃斯河",
    "Luhit": "察隅河", "Mamas": "玛纳斯河", "Manas": "玛纳斯河", "Mei": "梅江", "Muling": "穆棱河",
    "Nanweng": "南瓮河", "Nemor": "讷谟尔河", "Qarqan": "车尔臣河", "Qin": "沁河", "Qumar": "楚玛尔河",
    "Rong": "融江", "Sapt": "科西河", "Shandian": "闪电河", "Shilka": "石勒喀河", "Song’acha": "松阿察河",
    "Sutlej": "象泉河", "Tao’er": "洮儿河", "Toxkan": "托什干河", "Wuding": "无定河", "Wujia": "乌加河",
    "Yurungkax": "玉龙喀什河", "Zayü": "察隅河", "Za’gya": "扎加藏布", "Zeya": "结雅河",
    "Angara": "安加拉河", "Chao Phraya": "湄南河", "Chindwin": "钦敦江", "Bikin": "比金河",
}
# a few NE lake labels are in traditional characters
T2S = str.maketrans("烏庫駱倫蘇爾達幹滯東龍雲門魯蘭納錯灣島蘭湯", "乌库骆伦苏尔达干滞东龙云门鲁兰纳错湾岛兰汤")
TRUNK_1 = {"长江", "金沙江", "通天河", "沱沱河", "黄河"}

# NE lake name_zh fixes (traditional characters / a mismatched Wikidata label)
LAKE_ZH_FIX = {
    "Nam Ngum Reservoir": "南俄水库", "Hulun Nuur": "呼伦湖", "Uvs Nuur": "乌布苏湖", "Khyargas Nuur": "吉尔吉斯湖",
    "Ozero Kulundinskoye": "库伦达湖", "Po Hu": "鄱阳湖",
}


def _river_rank(name_zh, sr):
    if name_zh in TRUNK_1:
        return 1
    if sr is None:
        return 5
    return 2 if sr <= 3 else 3 if sr <= 5 else 4 if sr <= 7 else 5


def build_neighbors(data, china):
    clip = box(*NEIGHBOR_BOX)
    items = []
    for c in data["countries"]:
        if c["a3"] in EXCLUDE:
            continue
        g = polygonal(shapely.make_valid(shape(c["geometry"])))
        g = polygonal(shapely.intersection(g, clip))
        if g.is_empty:
            continue
        g = to_gcj(g)
        g = shapely.simplify(g, 0.01, preserve_topology=True)  # ~1 km; NE 1:10m detail is ~ that
        g = polygonal(shapely.difference(shapely.make_valid(g), china, grid_size=GRID))
        if g.is_empty:
            continue
        items.append({"c": c, "g": g})
    # sliver gaps between NE borders and the DataV border: give each to the touching neighbour
    land = shapely.union_all([china] + [i["g"] for i in items], grid_size=GRID)
    holes = [shapely.Polygon(r) for p in shapely.get_parts(land) for r in p.interiors]
    # only slivers along the China border (inland seas such as the Caspian / Aral stay open)
    shapely.prepare(china)
    holes = [h for h in holes if h.area < 0.5 and shapely.dwithin(china, h, 1e-4)]
    tree = STRtree([i["g"] for i in items])
    add: dict[int, list] = {}
    for h in holes:
        cand = tree.query(h.buffer(1e-4), predicate="intersects")
        if len(cand) == 0:
            continue
        best = max(cand, key=lambda j: shapely.intersection(h.buffer(1e-4), items[j]["g"]).area)
        add.setdefault(int(best), []).append(h)
    for j, hs in add.items():
        items[j]["g"] = polygonal(shapely.union_all([items[j]["g"], *hs], grid_size=GRID))
    print(f"    neighbours: {len(items)}, {len(holes)} border slivers merged")
    # no simplification after the cut: the border with China keeps DataV's exact vertices
    # (5 decimals for countries bordering China so the shared border matches exactly, 4 for the rest)
    feats = [feature(i["g"], {"name_zh": i["c"]["name_zh"], "name_en": i["c"]["name_en"], "a3": i["c"]["a3"]},
                     nd=5 if shapely.dwithin(china, i["g"], 1e-3) else 4)
             for i in items]
    return feats, [i["g"] for i in items]


def build_country_line(china, neighbors):
    """China's outline split into land borders (shared with a neighbour) and coastline."""
    nb = shapely.union_all(neighbors, grid_size=GRID).buffer(2e-4)
    outline = china.boundary
    land = shapely.line_merge(shapely.intersection(outline, nb))
    coast = shapely.line_merge(shapely.difference(outline, nb))

    def lines(g):
        return shapely.MultiLineString([ln for ln in shapely.get_parts(g) if ln.geom_type == "LineString" and ln.length > 1e-4])

    return [feature(lines(land), {"kind": "land"}), feature(lines(coast), {"kind": "coast"})]


def build_rivers(data):
    feats, missing = [], set()
    for r in data["rivers"]:
        en = (r["name_en"] or "").strip()
        zh = r["name_zh"] or RIVER_ZH.get(en)
        if en and not zh:
            missing.add(en)
        g = to_gcj(shapely.line_merge(shape(r["geometry"])) if r["geometry"]["type"] == "MultiLineString" else shape(r["geometry"]))
        g = shapely.simplify(shapely.intersection(g, box(*WATER_CLIP)), 0.003)
        if g.is_empty:
            continue
        feats.append(feature(g, {"name": zh or (en or None), "name_en": en or None,
                                 "rank": _river_rank(zh, r["scalerank"]),
                                 "lake_centerline": r["featurecla"] == "Lake Centerline" or None}, nd=4))
    feats.sort(key=lambda f: f["properties"]["rank"])
    if missing:
        print(f"    rivers without Chinese name ({len(missing)}): {', '.join(sorted(missing)[:40])}")
    return feats


def build_lakes(data):
    feats = []
    for lk in data["lakes"]:
        g = polygonal(shapely.make_valid(shape(lk["geometry"])))
        g = to_gcj(g)
        g = polygonal(shapely.make_valid(shapely.simplify(g, 0.002, preserve_topology=True)))
        if g.is_empty or g.area < 2e-4:
            continue
        en = lk["name_en"]
        zh = LAKE_ZH_FIX.get(en) or (lk["name_zh"] or "").translate(T2S) or None
        feats.append(feature(g, {"name": zh or en, "name_en": en, "kind": (lk["featurecla"] or "Lake").lower(),
                                 "rank": lk["scalerank"]}, nd=4))
    return feats


def build():
    ne = load_interim("natural_earth")
    country = json.loads((GEO / "country.geojson").read_text(encoding="utf-8"))["features"][0]["geometry"]
    china = shapely.make_valid(shape(country))
    nfeats, ngeoms = build_neighbors(ne, china)
    write_fc("country-line.geojson", build_country_line(china, ngeoms),
             {"source": "datav_geoatlas", "crs": "GCJ-02", "note": "国界线（DataV）：kind=land 陆地边界（与周边国家相邻），"
              "kind=coast 海岸线（含岛屿）。陆地/海岸的划分依据 Natural Earth 周边国家面。"})
    write_fc("neighbors.geojson", nfeats,
             {"source": "natural_earth", "crs": "GCJ-02", "note": "Natural Earth 1:10m admin_0 中国视角(POV CHN)；"
              "与 DataV 国界相接处已按 DataV 国界裁剪/补缝。"})
    write_fc("rivers.geojson", build_rivers(ne),
             {"source": "natural_earth", "crs": "GCJ-02", "note": "rank 1=长江/黄河干流, 2..5 由 NE scalerank 分级"})
    write_fc("lakes.geojson", build_lakes(ne), {"source": "natural_earth", "crs": "GCJ-02"})

    labels = load_interim("geo_labels")
    feats = [{"type": "Feature", "properties": {"name": lb["name"], "kind": lb["kind"], "rank": lb["rank"], "s": "geo_labels"},
              "geometry": {"type": "Point", "coordinates": [round(v, 4) for v in wgs84_to_gcj02(*lb["lnglat"])]}}
             for lb in labels["labels"]]
    write_fc("ocean_labels.geojson", feats, {"source": "geo_labels", "crs": "GCJ-02"})
