"""web/data/poi/airports.geojson – CAAC figures matched to Wikidata names/codes and OurAirports coordinates."""
from __future__ import annotations

import math
import re

from ..core.store import atomic_write_text, load_interim
from ..core.paths import INTERIM
from .poi_util import AdminJoin, add_admin, feature, gcj, write_fc

ORDER = 31
REQUIRES = ["poi_caac_airports", "poi_ourairports", "poi_wikidata_airports", "poi_datav_lookup"]

DISAGREE: list[str] = []
_STRIP = re.compile(r"(国际|國際|民用|军民合用|支线|機場|机场|航空港|空港|站)")


def _norm(s: str) -> str:
    return _STRIP.sub("", s or "").replace(" ", "")


def _cands(wd, oa):
    """One candidate per airport code: {key, iata, icao, labels, coord(WGS84), name, country, scheduled}."""
    by_icao = {a["icao"]: a for a in oa if a["icao"]}
    by_iata = {a["iata"]: a for a in oa if a["iata"]}
    out = []
    for it in wd:
        o = by_icao.get(it["icao"]) or by_iata.get(it["iata"])
        kw = [k.strip() for k in (o["keywords"] if o else "").split(",") if re.search(r"[一-鿿]", k)]
        out.append({"iata": it["iata"] or (o or {}).get("iata", ""), "icao": it["icao"] or (o or {}).get("icao", ""),
                    "labels": it["labels"] + kw, "label": it["label"], "oa": o, "closed": it["closed"],
                    "coord": (o["lng"], o["lat"]) if o else it["coord"], "wd_coord": it["coord"]})
        c = out[-1]
        if o and it["coord"] and math.hypot(o["lng"] - it["coord"][0], o["lat"] - it["coord"][1]) > 0.05:
            if it["closed"]:
                # code re-assigned to a successor airport in OurAirports (e.g. ZBHH 白塔 → 盛乐):
                # the bulletin still reports the old airport, so keep Wikidata's position for it
                c["coord"], c["oa"] = it["coord"], None
            DISAGREE.append(f"{it['label']} {it['icao'] or it['iata']}: OurAirports vs Wikidata "
                            f"{math.hypot(o['lng'] - it['coord'][0], o['lat'] - it['coord'][1]):.2f}°")
    return out


def _match(rec, cands):
    city, short = rec["city"], rec["short"]
    best, best_score, n_best = None, 0, 0
    for c in cands:
        if not c["coord"]:
            continue
        score = 0
        for lab in c["labels"]:
            n = _norm(lab)
            s = 0
            if short:
                if short in n:
                    s = 2 + (city in n) + (n.startswith(city)) + (n.replace("/", "") in (city + short, short))
                elif _norm(short) and _norm(short) in n and city in n:
                    s = 2
            elif city in n:
                s = 2 + n.startswith(city) + (n == city)
            score = max(score, s)
        if not short and score == 0 and any(city in _norm(lab) for lab in c["labels"]):
            score = 1  # weak: city only (used when nothing better exists)
        if short and score == 0 and any(_norm(lab).startswith(city) or _norm(lab) == city for lab in c["labels"]):
            score = 1.5  # bulletin short name not among the labels, but the city name is
        if c["oa"] and c["oa"]["scheduled"]:
            score += 0.1
        if c["closed"]:
            score -= 0.5  # Wikidata closure/dissolution date: prefer an operating airport with the same name
        if not c["oa"]:
            score -= 0.05
        if c["oa"] and c["oa"]["country"] != "CN":
            score -= 5  # CAAC bulletin covers mainland only
        if score > best_score:
            best, best_score, n_best = c, score, 1
        elif score == best_score and score > 0:
            n_best += 1
    if best_score >= 1.9 or (best_score >= 1 and n_best == 1):
        return best
    return None


_TRAD = set("機場國際陽賓糧遵義荊臨喬魯呂車強雲鳳門灣臺區縣華龍東陽達遼廣蘭貴")


def _display(c, rec):
    lab = c["label"] or ""
    if not lab or any(ch in _TRAD for ch in lab):
        # Wikidata has no simplified label: use the bulletin's own name (城市+机场名)
        return rec["city"] + (rec["short"] if rec["short"] and rec["short"] not in rec["city"] else "") + "机场"
    return lab


def build():
    caac = load_interim("poi_caac_airports")
    oa = load_interim("poi_ourairports")["airports"]
    wd = load_interim("poi_wikidata_airports")["items"]
    year = caac["year"]
    cands = _cands(wd, oa)
    feats, used, unmatched = [], set(), []
    for rec in caac["airports"]:
        c = _match(rec, cands)
        if not c:
            unmatched.append(rec["caac_name"])
            continue
        key = c["icao"] or c["iata"]
        if key in used:
            unmatched.append(rec["caac_name"] + "（重复匹配）")
            continue
        used.add(key)
        lng, lat = c["coord"]
        props = {
            "id": f"airport_{(c['iata'] or c['icao']).lower()}",
            "name": _display(c, rec), "caac_name": rec["caac_name"],
            "iata": c["iata"] or None, "icao": c["icao"] or None,
            "pax": rec["pax"], "cargo": rec["cargo"], "movements": rec["movements"],
            "pax_prev": rec["pax_prev"], "y": year, "rank": rec["pax_rank"], "cargo_rank": rec["cargo_rank"],
            "mov_rank": rec["mov_rank"], "s": "poi_caac_airports",
            "s_coord": "poi_ourairports" if c["oa"] else "poi_wikidata_airports",
        }
        if rec["pax"] is None:
            props["note"] = f"{year} 年无旅客吞吐量记录（公报空白，可能停航或新开通）"
        feats.append(feature("Point", gcj(lng, lat), props))
    # Hong Kong, Macau, Taiwan: location only (CAAC does not publish their figures)
    wd_by_icao = {it["icao"]: it for it in wd if it["icao"]}
    wd_by_iata = {it["iata"]: it for it in wd if it["iata"]}
    n_hmt = 0
    for a in oa:
        if a["country"] == "CN" or not a["scheduled"] or not (a["iata"] or a["icao"]):
            continue
        w = wd_by_icao.get(a["icao"]) or wd_by_iata.get(a["iata"])
        if w and w["closed"]:
            continue
        key = a["icao"] or a["iata"]
        if key in used:
            continue
        used.add(key)
        n_hmt += 1
        feats.append(feature("Point", gcj(a["lng"], a["lat"]), {
            "id": f"airport_{(a['iata'] or a['icao']).lower()}", "name": (w or {}).get("label") or a["name"],
            "iata": a["iata"] or None, "icao": a["icao"] or None,
            "pax": None, "cargo": None, "movements": None, "y": None, "rank": None,
            "s": "poi_ourairports", "region": {"HK": "香港", "MO": "澳门", "TW": "台湾"}[a["country"]],
            "note": "港澳台机场：民航局公报不含其吞吐量，仅标注位置",
        }))
    join = AdminJoin()
    add_admin(feats, join)
    feats.sort(key=lambda f: (f["properties"]["rank"] is None, f["properties"]["rank"] or 0))
    total = len(caac["airports"])
    meta = {"year": year, "source": "poi_caac_airports", "matched": total - len(unmatched), "caac_total": total,
            "unmatched": unmatched, "note": caac.get("note")}
    write_fc("airports.geojson", feats, meta)
    print(f"    CAAC airports matched {total - len(unmatched)}/{total}; HK/MO/TW {n_hmt}; unmatched: {unmatched}")
    print(f"    {join.summary()}")
    print("    coordinate disagreements (>0.05°):", DISAGREE)
    atomic_write_text(INTERIM / "poi_build_airports_report.txt",
                      "\n".join([f"matched {total - len(unmatched)}/{total}", *unmatched]))
