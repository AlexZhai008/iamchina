"""Statistics -> web/data/stats/{metrics,provinces,cities,timeseries}.json (see DATA_CONTRACTS §3).

Rules: every value is {"v","y","s"} (+ "note" when derived/converted). For each metric the most
recent year that the source has is used. Derived values (shares, rates, density, migration
balance, currency conversion) cite every source they were computed from ("s":"a,b").
Nothing is imputed: a metric a source does not have is simply absent for that unit.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone

from ..core.paths import WEB_DATA
from ..core.store import atomic_write_text, load_interim

ORDER = 20
REQUIRES = ["nbs_fsnd", "nbs_gat", "census7_yearbook", "nbs_main_cities", "prov_city_stats", "datav_geoatlas"]

MUNICIPALITIES = {110000, 120000, 310000, 500000}
SARS = {810000, 820000}
TAIWAN = 710000
PROV_NAMES = {710000: "台湾省"}

METRICS = [
    # id, label, unit, group, levels, format, higher_is, desc, caveat
    ("pop", "常住人口", "万人", "人口", ["province", "city"], "0,0.0", "neutral",
     "年末常住人口（地级市为各省统计局公布的年末常住人口）。",
     "香港、澳门为年中人口；台湾省为户籍登记人口（国家统计局数据库口径）。"),
    ("area", "面积", "km²", "综合", ["province", "city"], "0,0", "neutral",
     "行政区域面积。", "内地省份与地级市为由 DataV.GeoAtlas 边界在球面上计算的面积（非官方公布面积，误差约 1%）；"
     "香港、澳门为官方陆地面积，台湾省为国家统计局数据库公布的土地面积（3.6 万 km²，精度较低）。"),
    ("density", "人口密度", "人/km²", "人口", ["province", "city"], "0,0", "neutral",
     "常住人口 ÷ 面积。", "面积多为由边界计算的近似值；台湾省为国家统计局数据库直接公布值。"),
    ("gdp", "地区生产总值", "亿元", "经济", ["province", "city"], "0,0", "good",
     "地区生产总值（GDP），当年价格。", "当年价，不同年份不可直接比较实际增长；"
     "已按第五次全国经济普查修订。香港按国家统计局人民币对港元年平均汇率折算；澳门、台湾省按同年年平均汇率由原币折算（汇率与原币 GDP 经 Codex 查询提取）。"),
    ("gdp_pc", "人均地区生产总值", "元", "经济", ["province", "city"], "0,0", "good",
     "人均 GDP，当年价格。", "省级为国家统计局公布值；地级市为 GDP ÷ 年末常住人口 计算值（官方按年平均人口计算，略有差异）。"),
    ("gdp_growth", "GDP 实际增速", "%", "经济", ["province"], "0.0", "good",
     "地区生产总值指数（上年=100）− 100，按不变价计算的实际增长率。", "港澳台为按环比物量/不变价计算的实际增长率。"),
    ("gdp_1st", "第一产业增加值", "亿元", "经济", ["province", "city"], "0,0", "neutral", "农林牧渔业等。", "当年价。"),
    ("gdp_2nd", "第二产业增加值", "亿元", "经济", ["province", "city"], "0,0", "neutral", "工业和建筑业。", "当年价。"),
    ("gdp_3rd", "第三产业增加值", "亿元", "经济", ["province", "city"], "0,0", "neutral", "服务业。", "当年价。"),
    ("share_2nd", "第二产业占比", "%", "经济", ["province", "city"], "0.0", "neutral",
     "第二产业增加值 ÷ 地区生产总值。", "由同年、同来源数据计算。"),
    ("share_3rd", "第三产业占比", "%", "经济", ["province", "city"], "0.0", "neutral",
     "第三产业增加值 ÷ 地区生产总值。", "由同年、同来源数据计算。"),
    ("birth_rate", "人口出生率", "‰", "人口", ["province"], "0.00", "neutral", "年出生人数 ÷ 年平均人口。", "基于人口变动抽样调查。"),
    ("death_rate", "人口死亡率", "‰", "人口", ["province"], "0.00", "neutral", "年死亡人数 ÷ 年平均人口。", "基于人口变动抽样调查。"),
    ("natural_growth", "人口自然增长率", "‰", "人口", ["province"], "0.00", "neutral", "出生率 − 死亡率。",
     "香港、澳门为粗出生率 − 粗死亡率 计算值。"),
    ("urbanization", "城镇化率", "%", "人口", ["province"], "0.0", "neutral", "城镇常住人口 ÷ 常住人口。", ""),
    ("income_pc", "居民人均可支配收入", "元", "民生", ["province"], "0,0", "good", "全体居民人均可支配收入（住户调查）。", "当年价。"),
    ("retail", "社会消费品零售总额", "亿元", "经济", ["province", "city"], "0,0", "good", "", "地级市仅覆盖国家统计局 36 个主要城市。"),
    ("fiscal_rev", "一般公共预算收入", "亿元", "经济", ["province", "city"], "0,0", "good", "地方一般公共预算收入。",
     "地级市仅覆盖国家统计局 36 个主要城市。"),
    ("aged65", "65 岁及以上人口占比", "%", "人口", ["province"], "0.0", "neutral",
     "65 岁及以上人口 ÷ 总人口。", "由国家统计局公布的人口变动抽样调查样本数计算（与年鉴“人口年龄构成”表口径一致）。"),
    ("edu_college", "每 10 万人大学文化程度人数", "人", "人口", ["province"], "0,0", "good",
     "大专及以上受教育程度人口 ÷ 总人口 × 100000。", "由人口变动抽样调查样本数计算（分母为样本总人口）。"),
    ("pop_inflow", "省外流入人口", "万人", "人口流动", ["province"], "0,0.0", "neutral",
     "现住本省、户口登记地在外省的人口（第七次全国人口普查）。", "2020 年 11 月 1 日普查时点。"),
    ("pop_outflow", "流出到省外人口", "万人", "人口流动", ["province"], "0,0.0", "neutral",
     "户口登记地在本省、现住外省的人口（第七次全国人口普查）。", "2020 年普查时点；不含港澳台和国外。"),
    ("net_migration", "人口净流入", "万人", "人口流动", ["province"], "0,0.0", "neutral",
     "省外流入 − 流出到省外。", "2020 年普查时点；按户口登记地口径。"),
    ("net_migration_rate", "净流入占常住人口比", "%", "人口流动", ["province"], "0.0", "neutral",
     "人口净流入 ÷ 普查常住人口。", "2020 年普查时点。"),
]


def V(v, y, s, note=None, nd=2):
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return None
    out = {"v": round(float(v), nd), "y": int(y), "s": s}
    if note:
        out["note"] = note
    return out


def latest(series: dict | None):
    """{year(str|int): value} -> (year, value) of the most recent year, or (None, None)."""
    if not series:
        return None, None
    y = max(series, key=int)
    return int(y), series[y]


def latest_pair(a: dict | None, b: dict | None):
    """Most recent year present in both series -> (year, a, b)."""
    if not a or not b:
        return None, None, None
    common = set(map(str, a)) & set(map(str, b))
    if not common:
        return None, None, None
    y = max(common, key=int)
    return int(y), a[y], b[y]


# ---------- geometry area (sphere, authalic radius) ----------
R = 6371007.2


def _ring_area(ring) -> float:
    s = 0.0
    n = len(ring)
    for i in range(n - 1):
        lon1, lat1 = map(math.radians, ring[i][:2])
        lon2, lat2 = map(math.radians, ring[i + 1][:2])
        s += (lon2 - lon1) * (2 + math.sin(lat1) + math.sin(lat2))
    return abs(s) * R * R / 2.0


def geom_area_km2(g) -> float:
    polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"] if g["type"] == "MultiPolygon" else []
    tot = 0.0
    for poly in polys:
        if not poly:
            continue
        tot += _ring_area(poly[0]) - sum(_ring_area(h) for h in poly[1:])
    return tot / 1e6


AREA_NOTE = "由 DataV.GeoAtlas 边界计算（球面面积），非官方公布面积"


# ---------- name matching ----------
def _core(name: str) -> str:
    for suf in ("自治州", "市", "地区", "盟", "州", "林区"):
        if name.endswith(suf) and len(name) - len(suf) >= 2:
            return name[: -len(suf)]
    return name


def match_city(label: str, children: list[dict]):
    """Table label (e.g. '恩施州', '广州', '南京市') -> DataV child within the province, or None."""
    if not label or label.startswith(("全省", "全区", "合计", "总计", "全市")):
        return None
    exact = [c for c in children if c["name"] == label]
    if exact:
        return exact[0]
    core = _core(label)
    hits = [c for c in children if c["name"].startswith(core)]
    return hits[0] if len(hits) == 1 else None


def build():
    fs = load_interim("nbs_fsnd")
    gat = load_interim("nbs_gat")["regions"]
    c7 = load_interim("census7_yearbook")
    mc = load_interim("nbs_main_cities")["cities"]
    pcs = load_interim("prov_city_stats")["provinces"]
    geo = load_interim("datav_geoatlas")["provinces"]
    fx = fs["national"].get("cny_per_100hkd", {})

    provinces: dict[str, dict] = {}
    for p in geo:
        code = p["adcode"]
        name = PROV_NAMES.get(code, p["name"])
        provinces[str(code)] = {"name": name, "m": {}}

    # ----- mainland provinces -----
    S = "nbs_fsnd"
    for code, d in fs["provinces"].items():
        m = provinces[code]["m"]
        for k, nd in (("pop", 2), ("gdp", 2), ("gdp_1st", 2), ("gdp_2nd", 2), ("gdp_3rd", 2), ("gdp_pc", 0),
                      ("birth_rate", 2), ("death_rate", 2), ("natural_growth", 2), ("income_pc", 0),
                      ("retail", 2), ("fiscal_rev", 2)):
            y, v = latest(d.get(k))
            if y:
                m[k] = V(v, y, S, nd=nd)
        y, v = latest(d.get("gdp_index"))
        if y:
            m["gdp_growth"] = V(v - 100, y, S, "地区生产总值指数(上年=100)−100", nd=1)
        for k, part in (("share_2nd", "gdp_2nd"), ("share_3rd", "gdp_3rd")):
            y, a, b = latest_pair(d.get(part), d.get("gdp"))
            if y:
                m[k] = V(a / b * 100, y, S, "由三次产业增加值与地区生产总值计算", nd=1)
        y, u, t = latest_pair(d.get("pop_urban"), d.get("pop"))
        if y:
            m["urbanization"] = V(u / t * 100, y, S, "城镇人口 ÷ 年末常住人口", nd=2)
        y, a, b = latest_pair(d.get("sample_65"), d.get("sample_pop"))
        if y:
            m["aged65"] = V(a / b * 100, y, S, "人口变动抽样调查样本：65岁及以上人口数 ÷ 人口数", nd=2)
        y, a, b = latest_pair(d.get("sample_college"), d.get("sample_pop"))
        if y:
            m["edu_college"] = V(a / b * 1e5, y, S, "人口变动抽样调查样本：大专及以上人口数 ÷ 人口数 × 10万", nd=0)
        # census 2020 migration
        inf, out, cpop = c7["inflow"][code], c7["outflow"][code], c7["pop"][code]
        CS = "census7_yearbook"
        m["pop_inflow"] = V(inf / 1e4, 2020, CS, nd=2)
        m["pop_outflow"] = V(out / 1e4, 2020, CS, nd=2)
        m["net_migration"] = V((inf - out) / 1e4, 2020, CS, "省外流入 − 流出到省外", nd=2)
        m["net_migration_rate"] = V((inf - out) / cpop * 100, 2020, CS, "净流入 ÷ 七普常住人口", nd=2)

    # ----- 港澳台 -----
    G = "nbs_gat"
    hk = gat.get("810000", {})
    m = provinces["810000"]["m"]
    for k, nd in (("area", 0), ("pop", 2), ("birth_rate", 1), ("death_rate", 1), ("gdp_growth", 1)):
        y, v = latest(hk.get(k))
        if y:
            m[k] = V(v, y, G, "年中人口" if k == "pop" else "陆地面积" if k == "area" else None, nd=nd)
    y, b, dr = latest_pair(hk.get("birth_rate"), hk.get("death_rate"))
    if y:
        m["natural_growth"] = V(b - dr, y, G, "粗出生率 − 粗死亡率", nd=1)
    y, g, r = latest_pair(hk.get("gdp_hkd"), fx)
    if y:
        m["gdp"] = V(g * r / 100, y, f"{G},{S}", f"{g:g} 亿港元 × 人民币对港元年平均汇率 {r}/100", nd=0)
    y, g, r = latest_pair(hk.get("gdp_pc_hkd"), fx)
    if y:
        m["gdp_pc"] = V(g * r / 100, y, f"{G},{S}", f"{g:g} 港元 × 人民币对港元年平均汇率 {r}/100", nd=0)
    mo = gat.get("820000", {})
    m = provinces["820000"]["m"]
    for k, nd in (("area", 1), ("pop", 2), ("birth_rate", 1), ("death_rate", 1), ("gdp_growth", 1)):
        y, v = latest(mo.get(k))
        if y:
            m[k] = V(v, y, G, "年中人口" if k == "pop" else "陆地总面积" if k == "area" else None, nd=nd)
    y, b, dr = latest_pair(mo.get("birth_rate"), mo.get("death_rate"))
    if y:
        m["natural_growth"] = V(b - dr, y, G, "粗出生率 − 粗死亡率", nd=1)
    tw = gat.get("710000", {})
    m = provinces["710000"]["m"]
    y, v = latest(tw.get("pop"))
    if y:
        m["pop"] = V(v, y, G, "户籍登记人口数", nd=2)
    y, v = latest(tw.get("area_10k"))
    if y:
        m["area"] = V(v * 1e4, y, G, "土地面积 3.6 万 km²（数据库仅保留一位小数）", nd=0)
    for k, nd in (("density", 1), ("natural_growth", 2), ("gdp_growth", 1)):
        y, v = latest(tw.get(k))
        if y:
            m[k] = V(v, y, G, nd=nd)

    # ----- area & density for mainland provinces (computed) -----
    for p in geo:
        code = str(p["adcode"])
        m = provinces[code]["m"]
        if "area" not in m:
            m["area"] = V(geom_area_km2(p["outline"]), 2025, "datav_geoatlas", AREA_NOTE, nd=0)
        if "density" not in m and m.get("pop") and m.get("area"):
            m["density"] = V(m["pop"]["v"] * 1e4 / m["area"]["v"], m["pop"]["y"],
                             ",".join(dict.fromkeys([m["pop"]["s"], m["area"]["s"]])), "人口 ÷ 面积", nd=1)

    # ----- cities -----
    cities: dict[str, dict] = {}
    for p in geo:
        pc = p["adcode"]
        pname = PROV_NAMES.get(pc, p["name"])
        if pc in MUNICIPALITIES or pc in SARS or pc == TAIWAN or not p["children"]:
            level = "municipality" if pc in MUNICIPALITIES else "sar" if pc in SARS else "province"
            # same unit as the province: reuse the province-level values that are defined for cities
            pm = provinces[str(pc)]["m"]
            cities[str(pc)] = {"name": pname, "province_adcode": pc, "level": level,
                               "m": {k: v for k, v in pm.items() if k in CITY_METRICS}}
            continue
        for c in p["children"]:
            level = "county" if str(c["adcode"])[2:4] == "90" else "city"
            cities[str(c["adcode"])] = {"name": c["name"], "province_adcode": pc, "level": level,
                                        "m": {"area": V(geom_area_km2(c["geometry"]), 2025, "datav_geoatlas", AREA_NOTE, nd=0)}}

    unmatched = []
    # provincial yearbooks / bulletins
    for pc, entries in pcs.items():
        prov = next(p for p in geo if str(p["adcode"]) == pc)
        for e in entries:
            best: dict[int, tuple] = {}  # city adcode -> (score, label, value); several labels may hit one city
            for label, v in e["values"].items():
                if label.endswith(("县", "旗")) or (label.endswith("区") and not label.endswith("林区")):
                    continue
                c = match_city(label, prov["children"])
                if c is None:
                    continue
                score = 3 if label == c["name"] else 2 if label.endswith(("州", "盟", "地区", "林区")) else 1
                if c["adcode"] not in best or score > best[c["adcode"]][0]:
                    best[c["adcode"]] = (score, label, v)
            for ac, (_, label, v) in best.items():
                m = cities[str(ac)]["m"]
                old = m.get(e["metric"])
                if old is None or old["y"] < e["year"]:
                    m[e["metric"]] = V(v, e["year"], "prov_city_stats", nd=0 if e["metric"] == "gdp_pc" else 2, note=
                                       f"{e['publisher']}《{e['title']}》{e['table']}" + (f"；{e['note']}" if e.get("note") else ""))  # noqa
        for metric in ("pop", "gdp"):
            if any(e["metric"] == metric for e in entries):
                missing = [c["name"] for c in prov["children"] if metric not in cities[str(c["adcode"])]["m"]]
                if missing:
                    unmatched.append(f"{prov['name']} {metric}: no value for {missing}")
    # NBS 36 main cities (newer year wins; NBS wins ties)
    for code, d in mc.items():
        if code not in cities:
            continue
        m = cities[code]["m"]
        for k in ("gdp", "gdp_1st", "gdp_2nd", "gdp_3rd", "fiscal_rev", "retail"):
            y, v = latest(d.get(k))
            if y and (m.get(k) is None or m[k]["y"] <= y):
                m[k] = V(v, y, "nbs_main_cities")
    # derived city metrics
    for code, it in cities.items():
        m = it["m"]
        if it["level"] in ("city", "county"):
            for k, part in (("share_2nd", "gdp_2nd"), ("share_3rd", "gdp_3rd")):
                if m.get(part) and m.get("gdp") and m[part]["y"] == m["gdp"]["y"] and m[part]["s"] == m["gdp"]["s"]:
                    m[k] = V(m[part]["v"] / m["gdp"]["v"] * 100, m["gdp"]["y"], m["gdp"]["s"], "由三次产业增加值与地区生产总值计算", nd=1)
            if not m.get("gdp_pc") and m.get("gdp") and m.get("pop") and m["gdp"]["y"] == m["pop"]["y"]:
                srcs = ",".join(dict.fromkeys([m["gdp"]["s"], m["pop"]["s"]]))
                m["gdp_pc"] = V(m["gdp"]["v"] * 1e4 / m["pop"]["v"], m["gdp"]["y"], srcs, "GDP ÷ 年末常住人口 计算", nd=0)
            if m.get("pop") and m.get("area"):
                m["density"] = V(m["pop"]["v"] * 1e4 / m["area"]["v"], m["pop"]["y"], f"{m['pop']['s']},datav_geoatlas",
                                 "常住人口 ÷ 由边界计算的面积", nd=1)
        it["m"] = {k: v for k, v in m.items() if v is not None}
    for it in provinces.values():
        it["m"] = {k: v for k, v in it["m"].items() if v is not None}

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    _write("stats/metrics.json", [
        {"id": i, "label": lb, "unit": u, "group": g, "level": lv, "format": f, "higher_is": h, "desc": d, "caveat": c}
        for i, lb, u, g, lv, f, h, d, c in METRICS])
    _write("stats/provinces.json", {"meta": {"generated": now, "note": "省级统计。内地 31 省来自国家统计局国家数据（分省年度数据），"
                                             "港澳台来自国家统计局国家数据港澳台年度数据；人口流动来自第七次全国人口普查。值对象 {v,y,s,note?}。"},
                                    "items": provinces})
    _write("stats/cities.json", {"meta": {"generated": now, "note": "地级统计。直辖市、港澳、台湾省作为单一单元（与 geo/cities.geojson 一致），"
                                          "取省级数值；其余地级单元的常住人口/GDP 来自各省统计局年鉴或公报及国家统计局 36 个主要城市数据，覆盖见 docs/data_sources/stats.md。"
                                          "面积为由边界计算值。", "unmatched": unmatched},
                                 "items": cities})
    ts = {"province": {}, "national": {}}
    for code, d in fs["provinces"].items():
        ts["province"][code] = {k: {"s": S, "series": sorted([int(y), v] for y, v in d[k].items())}
                                for k in ("gdp", "pop") if d.get(k)}
    for k in ("gdp", "pop"):
        if fs["national"].get(k):
            ts["national"][k] = {"s": S, "series": sorted([int(y), v] for y, v in fs["national"][k].items())}
    _write("stats/timeseries.json", ts)
    for u in unmatched:
        print("    unmatched:", u)


CITY_METRICS = {mid for mid, _, _, _, lv, *_ in METRICS if "city" in lv}


def _write(name, data):
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    atomic_write_text(WEB_DATA / name, text)
    print(f"    → web/data/{name} ({len(text.encode('utf-8')) / 1e3:.0f} kB)")
