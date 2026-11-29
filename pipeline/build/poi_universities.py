"""web/data/poi/universities.geojson – MOE list + 985/211/双一流, located via Wikidata (then OSM) exact-name match."""
from __future__ import annotations

from ..core.paths import INTERIM
from ..core.store import atomic_write_text, load_interim
from .poi_util import AdminJoin, feature, gcj, write_fc

ORDER = 35
REQUIRES = ["poi_moe_universities", "poi_wikidata_universities", "poi_osm_education", "poi_datav_lookup"]
# Official renames since the 211/985/双一流 lists were published (the MOE list uses the new name)
RENAMED = {"上海体育学院": "上海体育大学", "第二军医大学": "海军军医大学", "第四军医大学": "空军军医大学",
           "国防科学技术大学": "国防科技大学"}


def _expand(project: list[str], names: set[str]) -> set[str]:
    """Project-list name → MOE names: exact, renamed, or the campus-split forms "X（北京）"/"X（华东）"."""
    out = set()
    for n in project:
        n = RENAMED.get(n, n)
        if n in names:
            out.add(n)
        out |= {m for m in names if m.startswith(n + "（")}
    return out


def build():
    moe = load_interim("poi_moe_universities")
    wd = load_interim("poi_wikidata_universities")["items"]
    osm = load_interim("poi_osm_education")["items"]
    lk = load_interim("poi_datav_lookup")
    prov_name = {p["adcode"]: p["name"] for p in lk["provinces"]}
    join = AdminJoin()

    by_label, by_alias = {}, {}
    for it in wd:
        for lab in it["labels"]:
            by_label.setdefault(lab, []).append(it)
        for lab in it["aliases"]:
            by_alias.setdefault(lab, []).append(it)
    by_osm = {}
    for o in osm:
        for n in o["names"]:
            by_osm.setdefault(n, []).append(o)

    names = {u["name"] for u in moe["universities"]}
    s985, s211, ssyl = (_expand(moe[k], names) for k in ("p985", "p211", "syl"))
    feats, stats = [], {"wikidata": 0, "osm": 0, "province_mismatch": 0, "unmatched": 0}
    unmatched = []
    # 范围：只收本科院校（含职业本科）；高职专科按项目决定不上图（2026-11-29）
    moe = {**moe, "universities": [u for u in moe["universities"] if u["level"] != "专科"]}
    for u in moe["universities"]:
        wd_items =by_label.get(u["name"]) or by_alias.get(u["name"]) or []
        founded = next((it["inc"] for it in wd_items if it.get("inc")), None)
        cands = [(gcj(*it["coord"]), "poi_wikidata_universities", it["qid"]) for it in wd_items if it.get("coord")]
        # OSM: the way/relation (campus area) first, then nodes
        cands += [(gcj(o["lng"], o["lat"]), "poi_osm_education", o["id"])
                  for o in sorted(by_osm.get(u["name"], []), key=lambda o: o["type"] == "node")]
        chosen = None
        for c, src, ref in cands:
            pa, ca = join.lookup(*c)
            if pa and prov_name.get(pa) == u["province"]:
                chosen = (c, src, ref, pa, ca)
                break
        if not chosen:
            if cands:
                stats["province_mismatch"] += 1
                unmatched.append(f"{u['name']}（坐标不在{u['province']}）")
            else:
                stats["unmatched"] += 1
                unmatched.append(u["name"])
            continue
        c, src, ref, pa, ca = chosen
        stats["wikidata" if src.startswith("poi_wikidata") else "osm"] += 1
        n = u["name"]
        level = "985" if n in s985 else "211" if n in s211 else "双一流" if n in ssyl else u["level"]
        props = {"id": f"uni_{u['code']}", "name": n, "level": level, "edu_level": u["level"],
                 "is985": n in s985, "is211": n in s211, "syl": n in ssyl, "city": u["city"],
                 "province": u["province"], "authority": u["authority"], "remark": u["remark"],
                 "code": u["code"], "founded": founded, "s": "poi_moe_universities", "s_coord": src,
                 "ref": ref, "province_adcode": pa, "city_adcode": ca}
        feats.append(feature("Point", c, props))
    total = len(moe["universities"])
    order = {"985": 0, "211": 1, "双一流": 2, "本科": 3, "专科": 4}
    feats.sort(key=lambda f: (order.get(f["properties"]["level"], 9), f["properties"]["code"]))
    meta = {"as_of": moe["as_of"], "moe_total": total, "located": len(feats), **stats,
            "n985": len(s985), "n211": len(s211), "nsyl": len(ssyl),
            "located_985": sum(f["properties"]["is985"] for f in feats),
            "located_211": sum(f["properties"]["is211"] for f in feats),
            "located_syl": sum(f["properties"]["syl"] for f in feats)}
    write_fc("universities.geojson", feats, meta)
    atomic_write_text(INTERIM / "poi_build_universities_unmatched.txt", "\n".join(unmatched))
    print(f"    universities located {len(feats)}/{total} ({len(feats) / total:.1%}): {stats}; "
          f"985 {meta['located_985']}/{len(s985)}, 211 {meta['located_211']}/{len(s211)}, 双一流 {meta['located_syl']}/{len(ssyl)}")
