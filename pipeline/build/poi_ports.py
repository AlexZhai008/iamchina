"""web/data/poi/ports.geojson – MOT main-port throughput, located via Wikidata port items (fallback: DataV city centre)."""
from __future__ import annotations

import re

from ..core.store import load_interim
from ..sources.poi_ports import port_labels
from .poi_util import AdminJoin, add_admin, feature, gcj, write_fc

ORDER = 36
REQUIRES = ["poi_mot_ports", "poi_wikidata_ports", "poi_datav_lookup"]
PORT_CLASSES = {"Q44782", "Q283202", "Q1248784", "Q2135465", "Q15310171"}  # port, harbour, (sea/river/inland) port


def _base(name: str) -> str:
    return re.sub(r"\((沿海|沿江)\)$|内河$", "", name)


def build():
    mot = load_interim("poi_mot_ports")
    wd = load_interim("poi_wikidata_ports")["by_label"]
    lk = load_interim("poi_datav_lookup")
    year = mot["year"]
    centers = {c["name"]: c["center"] for c in lk["cities"] if c.get("center")}
    centers.update({p["name"]: p["center"] for p in lk["provinces"] if p.get("center")})

    merged: dict[str, dict] = {}
    for p in mot["ports"]:
        b = _base(p["name"])
        m = merged.setdefault(b, {"name": b, "parts": [], "province": p["province"]})
        m["parts"].append(p)
    feats, approx, missing = [], [], []
    for b, m in merged.items():
        parts = m["parts"]
        def tot(k):
            vals = [x[k] for x in parts if x[k] is not None]
            return round(sum(vals), 1) if vals else None
        props = {"id": "port_" + b, "name": b + ("" if b.endswith("港") else "港"), "throughput": tot("throughput"),
                 "teu": tot("teu"), "foreign": tot("foreign"), "y": year, "zone": "/".join(sorted({x["zone"] for x in parts})),
                 "s": "poi_mot_ports"}
        if len(parts) == 1:
            props["throughput_yoy"], props["teu_yoy"] = parts[0]["throughput_yoy"], parts[0]["teu_yoy"]
        else:
            props["note"] = "由交通运输部表中" + "、".join(x["name"] + f"（{x['zone']}）" for x in parts) + "两项相加"
        coord = None
        for lab in port_labels(b):
            cands = wd.get(lab) or []
            cands = sorted(cands, key=lambda c: (not (set(c["classes"]) & PORT_CLASSES), c["qid"]))
            if cands and cands[0]["coord"]:
                coord = gcj(*cands[0]["coord"])
                props["s_coord"], props["wikidata"] = "poi_wikidata_ports", cands[0]["qid"]
                break
        if coord is None:
            c = centers.get(b + "市") or centers.get(b)
            if c:
                coord = [round(c[0], 5), round(c[1], 5)]  # DataV centres are already GCJ-02
                props["s_coord"] = "poi_datav_lookup"
                props["note"] = (props.get("note", "") + "；" if props.get("note") else "") + "坐标为港口所在城市中心近似位置"
                approx.append(b)
        if coord is None:
            missing.append(b)
            continue
        feats.append(feature("Point", coord, props))
    feats.sort(key=lambda f: -(f["properties"]["throughput"] or 0))
    for i, f in enumerate(feats, 1):
        f["properties"]["rank"] = i
    by_teu = sorted((f for f in feats if f["properties"]["teu"]), key=lambda f: -f["properties"]["teu"])
    for i, f in enumerate(by_teu, 1):
        f["properties"]["teu_rank"] = i
    join = AdminJoin()
    add_admin(feats, join)
    write_fc("ports.geojson", feats, {"year": year, "source": "poi_mot_ports", "approx_coords": approx,
                                      "dropped_no_coords": missing})
    print(f"    ports: {len(feats)} (approximate city-centre coords: {approx}; no coords: {missing}); {join.summary()}")
