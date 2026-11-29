"""web/data/poi/scenic.geojson – UNESCO World Heritage sites in China + 5A scenic areas (Wikidata)."""
from __future__ import annotations

import re

from ..core.store import load_interim
from .poi_util import AdminJoin, add_admin, feature, gcj, write_fc

ORDER = 34
REQUIRES = ["poi_unesco_whc", "poi_wikidata_scenic", "poi_datav_lookup"]
CATEGORY = {"Cultural": "文化", "Natural": "自然", "Mixed": "混合"}


def build():
    whc = load_interim("poi_unesco_whc")["sites"]
    wd = load_interim("poi_wikidata_scenic")
    join = AdminJoin()
    feats = []
    # Wikidata items per WHS id: the item whose P757 is the bare id is the site itself (others are components)
    main, comp = {}, {}
    for it in wd["whs"]:
        w = (it.get("whs") or "").strip()
        m = re.match(r"^(\d+)", w)
        if not m:
            continue
        (main if w == m.group(1) else comp).setdefault(int(m.group(1)), []).append(it)
    n_wd_name = 0
    for s in whc:
        items = main.get(s["id"]) or []  # component items carry a part's name, not the site's
        it = next((x for x in items if x["label"]), None)
        name = it["label"] if it else None
        n_wd_name += bool(name)
        site_item = (main.get(s["id"]) or [None])[0]
        if site_item and site_item.get("coord"):
            lng, lat = site_item["coord"]
            s_coord = "poi_wikidata_scenic"
        elif s["pois"]:
            lng, lat = s["pois"][0]
            s_coord = "poi_unesco_whc"
        else:
            continue
        props = {"id": f"whs_{s['id']}", "name": name or s["name_en"], "name_en": s["name_en"], "grade": "世界遗产",
                 "category": CATEGORY.get(s["category"]), "y": s["year"], "whc_id": s["id"],
                 "parts": len(s["pois"]) or None, "transnational": s["transnational"] or None,
                 "url": s["url"], "s": "poi_unesco_whc", "s_coord": s_coord}
        if s["danger"]:
            props["danger"] = True
        if len(s["pois"]) > 1:
            props["note"] = f"系列遗产，含 {len(s['pois'])} 个组成部分，图上仅标一处代表位置"
        feats.append(feature("Point", gcj(lng, lat), props))
    n_whs = len(feats)
    no_coord = 0
    outside = 0
    for it in wd["five_a"]:
        if not it["coord"] or not it["label"]:
            no_coord += 1
            continue
        lng, lat = it["coord"]
        c = gcj(lng, lat)
        if not join.in_china(*c):
            outside += 1
            continue
        props = {"id": f"5a_{it['qid'].lower()}", "name": it["label"], "grade": "5A", "category": None,
                 "y": it.get("year"), "wikidata": it["qid"], "s": "poi_wikidata_scenic"}
        feats.append(feature("Point", c, props))
    add_admin(feats, join)
    meta = {"whs": n_whs, "five_a": len(feats) - n_whs, "five_a_without_coords": no_coord,
            "five_a_outside_china": outside, "note": "5A 名录取自 Wikidata（Q6838244），非文化和旅游部官方名录原件"}
    write_fc("scenic.geojson", feats, meta)
    print(f"    WHS {n_whs} ({n_wd_name} with Wikidata Chinese name); 5A {len(feats) - n_whs} "
          f"(dropped: {no_coord} without coords, {outside} outside China); {join.summary()}")
