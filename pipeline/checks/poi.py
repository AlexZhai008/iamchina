"""Checks for web/data/poi/*.geojson (DATA_CONTRACTS §4)."""
from __future__ import annotations

import json

from ..core.paths import WEB_DATA

POI = WEB_DATA / "poi"
BBOX = (73.0, 3.0, 136.0, 54.0)
BUDGET = {"motorways.geojson": 6_500_000,  # 6.5 MB: + route facts (len/from/to/via), loaded off the main thread
          "motorways-lod0.geojson": 800_000, "hsr_lines.geojson": 4_000_000,
          "hsr_lines-lod0.geojson": 800_000, "rail_lines.geojson": 4_000_000}
EXPECT = {  # file: (min features, required properties)
    "airports.geojson": (240, ["id", "name", "s", "iata", "icao", "pax", "cargo", "movements", "y", "rank"]),
    "hsr_lines.geojson": (100, ["id", "name", "s", "speed", "kind"]),
    "hsr_stations.geojson": (500, ["id", "name", "s", "kind"]),
    "motorways.geojson": (200, ["id", "name", "s", "ref", "kind"]),
    "ports.geojson": (30, ["id", "name", "s", "throughput", "teu", "y", "rank"]),
    "universities.geojson": (1000, ["id", "name", "s", "level", "city", "founded"]),
    "scenic.geojson": (100, ["id", "name", "s", "grade", "category"]),
}


def _coords(g):
    if g["type"] == "Point":
        yield g["coordinates"]
    elif g["type"] == "LineString":
        yield from g["coordinates"]
    elif g["type"] == "MultiLineString":
        for line in g["coordinates"]:
            yield from line


def _official(report):
    """Official route facts added by build/zz_line_official (off_*): provenance and plausibility."""
    import re
    src_path = WEB_DATA / "sources.json"
    known = {s["id"] for s in json.loads(src_path.read_text(encoding="utf-8"))} if src_path.exists() else set()
    for name, sid in (("motorways.geojson", "nhn_plan"), ("hsr_lines.geojson", "hsr_official")):
        p = POI / name
        if not p.exists():
            continue
        fs = json.loads(p.read_text(encoding="utf-8"))["features"]
        off = [f["properties"] for f in fs if "off_s" in f["properties"]]
        if not off:
            report("WARN", f"poi/{name}: no official route facts (off_*) — run build zz_line_official")
            continue
        bad_s = {q["off_s"] for q in off} - {sid}
        report("FAIL" if bad_s or sid not in known else "PASS",
               f"poi/{name}: off_s = {sid} on {len(off)} features" + (f"; unexpected {bad_s}" if bad_s else "")
               + ("" if sid in known else f"; {sid} missing from sources.json"))
        bad = []
        for q in off:
            km = q.get("off_km")
            if km is not None and not (5 <= km <= 3000):
                bad.append(f"{q.get('name') or q.get('ref')} km={km}")
            sp = q.get("off_speed")
            if sp is not None and not re.fullmatch(r"\d{3}(/\d{3})?", str(sp)):
                bad.append(f"{q.get('name')} speed={sp}")
            op = q.get("off_opened")
            if op is not None and not re.fullmatch(r"(19|20)\d\d(-\d\d){0,2}", op):
                bad.append(f"{q.get('name')} opened={op}")
        report("FAIL" if bad else "PASS", f"poi/{name}: official values plausible" + (f" — {bad[:5]}" if bad else ""))
        if name == "motorways.geojson":
            g = {(f["properties"].get("ref") or "").split()[0] for f in fs if (f["properties"].get("ref") or "").startswith("G")}
            hit = {(q.get("ref") or "").split()[0] for q in off}
            report("NOTE", f"motorways: {len(hit)}/{len(g)} G-numbers on the map found in 《国家公路网规划》(2022)")
        else:
            names = {q["name"] for q in off}
            report("NOTE", f"hsr_lines: {len(names)} line names carry official facts "
                           f"({sum(1 for q in off if q.get('off_km') is not None)} features with off_km)")


def run(report):
    for name, (min_n, props) in EXPECT.items():
        p = POI / name
        if not p.exists():
            report("WARN", f"poi/{name} missing")
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        fs = d["features"]
        size = p.stat().st_size
        report("PASS" if len(fs) >= min_n else "FAIL", f"poi/{name}: {len(fs)} features (expect ≥ {min_n}), {size / 1e3:.0f} kB")
        miss = [k for k in props if any(k not in f["properties"] for f in fs)]
        report("FAIL" if miss else "PASS", f"poi/{name}: required properties {'missing: ' + ', '.join(miss) if miss else 'present'}")
        out = sum(1 for f in fs for x, y in _coords(f["geometry"])
                  if not (BBOX[0] <= x <= BBOX[2] and BBOX[1] <= y <= BBOX[3]))
        report("FAIL" if out else "PASS", f"poi/{name}: {out} coordinates outside the China bbox")
        ids = [f["properties"]["id"] for f in fs]
        report("FAIL" if len(ids) != len(set(ids)) else "PASS", f"poi/{name}: ids unique")
        if fs and fs[0]["geometry"]["type"] == "Point":
            no_adm = sum(1 for f in fs if not f["properties"].get("province_adcode"))
            report("WARN" if no_adm else "PASS", f"poi/{name}: {no_adm} points without province_adcode")
    for name, budget in BUDGET.items():
        p = POI / name
        if p.exists():
            size = p.stat().st_size
            report("PASS" if size <= budget else "FAIL", f"poi/{name}: {size / 1e6:.2f} MB (budget {budget / 1e6:.1f} MB)")

    _official(report)

    p = POI / "airports.geojson"
    if p.exists():
        fs = json.loads(p.read_text(encoding="utf-8"))["features"]
        top = [f["properties"]["iata"] for f in sorted((f for f in fs if f["properties"].get("rank")),
                                                        key=lambda f: f["properties"]["rank"])[:6]]
        ok = {"CAN", "PVG", "PEK"} <= set(top)
        report("PASS" if ok else "FAIL", f"airports: top-6 by passengers {top} (expect CAN, PVG, PEK among them)")
        bad = [f["properties"]["name"] for f in fs if f["properties"].get("pax") is not None
               and f["properties"].get("y") is None]
        report("FAIL" if bad else "PASS", f"airports: {len(bad)} figures without year y")
    p = POI / "ports.geojson"
    if p.exists():
        fs = json.loads(p.read_text(encoding="utf-8"))["features"]
        top = [f["properties"]["name"] for f in fs[:3]]
        report("PASS" if any("宁波舟山" in n for n in top) else "WARN", f"ports: top-3 by tonnage {top}")
    p = POI / "universities.geojson"
    if p.exists():
        d = json.loads(p.read_text(encoding="utf-8"))
        m = d.get("meta", {})
        names = {f["properties"]["name"] for f in d["features"]}
        report("PASS" if {"北京大学", "清华大学", "复旦大学"} <= names else "FAIL", "universities: 北大/清华/复旦 present")
        if m:
            report("NOTE", f"universities: located {m.get('located')}/{m.get('moe_total')}; 985 {m.get('located_985')}/{m.get('n985')}, "
                           f"211 {m.get('located_211')}/{m.get('n211')}, 双一流 {m.get('located_syl')}/{m.get('nsyl')}")
