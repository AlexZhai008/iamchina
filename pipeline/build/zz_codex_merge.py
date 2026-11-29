"""Merge Codex-supplied data into the built web data (runs after stats_build and the POI builders).

* codex_city_stats → fills metrics that stats/cities.json lacks (never overwrites a value).
* codex_fx_gdp     → 澳门 / 台湾省 GDP converted to 亿元人民币 with the same-year average rate.
* codex_mct_5a     → the official 5A list decides which 5A points are shown in poi/scenic.geojson:
                     Wikidata 5A points that match an official name are kept (official name + year),
                     the rest are dropped; official sites without a matched point are counted in meta.
"""
from __future__ import annotations

import json
import re

from ..core.paths import WEB_DATA
from ..core.store import atomic_write_text, load_interim

ORDER = 40
REQUIRES = ["codex_city_stats", "codex_fx_gdp", "codex_mct_5a"]


def _rw(path, fn):
    p = WEB_DATA / path
    d = json.loads(p.read_text(encoding="utf-8"))
    fn(d)
    atomic_write_text(p, json.dumps(d, ensure_ascii=False, separators=(",", ":")))


def _stats():
    city = load_interim("codex_city_stats")["items"]
    fx = load_interim("codex_fx_gdp")

    def cities(d):
        n = 0
        for x in city:
            it = d["items"].get(str(x["adcode"]))
            if it is None:
                continue
            m = it.setdefault("m", {})
            if x["key"] not in m:
                v = x["value"]
                m[x["key"]] = {"v": v["v"], "y": v["year"], "s": "codex_city_stats"}
                n += 1
            # derived shares from the same source/year
            g, g2, g3 = (m.get(k) for k in ("gdp", "gdp_2nd", "gdp_3rd"))
            for share, part in (("share_2nd", g2), ("share_3rd", g3)):
                if share not in m and g and part and g["y"] == part["y"] and g["v"]:
                    m[share] = {"v": round(part["v"] / g["v"] * 100, 1), "y": g["y"], "s": part["s"], "note": "由同年数据计算"}
        print(f"    cities: +{n} values from Codex")
        _sar(d)

    # 澳门 / 台湾 GDP → 亿元人民币（同年年平均汇率）
    rate = {}
    for r in fx["fx"]:
        if r["v"] is None:
            continue
        if r["pair"] == "MOP_per_CNY":
            rate[("澳门", r["year"])] = r["v"]
        elif r["pair"] == "MOP_per_100CNY":
            rate[("澳门", r["year"])] = r["v"] / 100
        elif r["pair"] == "TWD_per_CNY":
            rate[("台湾", r["year"])] = r["v"]
    scale = {"Million MOP": 1 / 100, "新台币亿元": 1, "新臺幣百萬元": 1 / 100}  # → 亿（原币）
    best = {}
    for g in fx["gdp"]:
        if g["v"] is None or (g["region"], g["year"]) not in rate or g["unit"] not in scale:
            continue
        if g["region"] not in best or g["year"] > best[g["region"]]["year"]:
            best[g["region"]] = g
    gdp = {}
    for region, g in best.items():
        r = rate[(region, g["year"])]
        gdp[{"澳门": 820000, "台湾": 710000}[region]] = {
            "v": round(g["v"] * scale[g["unit"]] / r, 1), "y": g["year"], "s": "codex_fx_gdp",
            "note": f"原币 {g['v']:,} {g['unit']} ÷ {r} 原币/人民币（{g['year']} 年平均汇率）"}

    def _sar(d):
        for ad, v in gdp.items():
            it = d["items"].get(str(ad))
            if it is not None and "gdp" not in it.setdefault("m", {}):
                it["m"]["gdp"] = v

    def provinces(d):
        _sar(d)
        print(f"    provinces: GDP for {sorted(gdp)} → {[gdp[a]['v'] for a in sorted(gdp)]} 亿元")

    _rw("stats/provinces.json", provinces)
    _rw("stats/cities.json", cities)


def _norm(s):
    s = re.sub(r"[（(][^）)]*[）)]", "", s or "")
    return re.sub(r"(旅游|风景名胜|文化|生态|景区|景点|区|旅游区|风景区|名胜区|度假区)+$", "", s).replace("·", "").replace(" ", "")


def _scenic():
    off = load_interim("codex_mct_5a")["items"]

    def fn(d):
        keep, used, matched = [], set(), {}
        five = [f for f in d["features"] if f["properties"].get("grade") == "5A"]
        others = [f for f in d["features"] if f["properties"].get("grade") != "5A"]
        for i, o in enumerate(off):
            on, core = _norm(o["name"]), (o.get("core") or "").replace(" ", "")
            for f in five:
                p = f["properties"]
                if p["id"] in used or (o["province_adcode"] and p.get("province_adcode") and int(p["province_adcode"]) != int(o["province_adcode"])):
                    continue
                fn_ = _norm(p["name"])
                if fn_ and (fn_ == on or fn_ in on or on in fn_ or (core and len(core) >= 2 and core in p["name"])):
                    used.add(p["id"])
                    p.update({"name": o["name"], "y": o["year"], "s": "codex_mct_5a", "s_coord": p.get("s_coord") or p.get("s"),
                              "wd_name": p["name"] if p["name"] != o["name"] else None})
                    keep.append(f)
                    matched[i] = True
                    break
        d["features"] = others + keep
        d.setdefault("meta", {})["five_a"] = {"official": len(off), "located": len(keep),
                                              "unlocated": [o["name"] for i, o in enumerate(off) if i not in matched],
                                              "dropped_wikidata_not_in_official": len(five) - len(keep)}
        print(f"    scenic: official 5A {len(off)}, located {len(keep)}, dropped {len(five) - len(keep)} Wikidata-only")

    _rw("poi/scenic.geojson", fn)


def build():
    _stats()
    _scenic()
