"""Official route facts for motorways and HSR lines (runs after zz_line_info, never touches its computed fields).

Motorways (motorways*.geojson), matched by the G-number in `ref` against 《国家公路网规划》(source nhn_plan):
  off_name  (ring roads only: e.g. 辽中地区环线 / 长沙市绕城高速; the plan gives no other names → absent)
  off_from, off_to  路线起讫点 as written in the plan (e.g. 北京 / 哈尔滨)
  off_via   主要控制点 (list, in plan order)
  off_kind  路线类别（主线/联络线/并行线/城市绕城环线）, off_group (首都放射线/北南纵线/…)
  off_km    null: the plan lists no per-route mileage
  off_s     "nhn_plan"
S-numbered provincial routes are not in the national plan and get nothing.

HSR lines (hsr_lines*.geojson), matched by exact OSM `name` against the curated records of source hsr_official:
  off_name, off_from, off_to, off_km, off_speed, off_opened, off_s="hsr_official",
  off_url (page of the first record), off_urls / off_pub (all pages / publishers used), off_note (e.g. when
  official sources disagree)
  off_segs  when the official figures exist only per section: [{name, seg, km, speed, from, to, opened, url}]
A feature gets off_* only if an official record exists; nothing is filled in otherwise.
"""
from __future__ import annotations

import json

from ..core.paths import WEB_DATA
from ..core.store import atomic_write_text, load_interim

ORDER = 42
REQUIRES = ["nhn_plan", "hsr_official"]
MOTORWAYS = ["motorways", "motorways-lod0"]
HSR = ["hsr_lines", "hsr_lines-lod0"]


def _load(name):
    path = WEB_DATA / "poi" / f"{name}.geojson"
    return path, json.loads(path.read_text(encoding="utf-8"))


def _save(path, fc):
    atomic_write_text(path, json.dumps(fc, ensure_ascii=False, separators=(",", ":")))


def _motorways():
    plan = {e["ref"]: e for e in load_interim("nhn_plan")["expressways"]}
    for name in MOTORWAYS:
        path, fc = _load(name)
        hit, refs, g_refs = 0, set(), set()
        for f in fc["features"]:
            p = f["properties"]
            ref = (p.get("ref") or "").split()[0] if p.get("ref") else ""
            if not ref.startswith("G"):
                continue
            g_refs.add(ref)
            e = plan.get(ref)
            if e is None:
                continue
            hit += 1
            refs.add(ref)
            add = {"off_from": e["from"], "off_to": e["to"], "off_via": e["via"], "off_kind": e["kind"],
                   "off_group": e["group"], "off_km": e["plan_km"], "off_s": "nhn_plan"}
            if e["name"]:
                add["off_name"] = e["name"]
            p.update(add)
        unmatched = sorted(g_refs - refs)
        fc.setdefault("meta", {})["line_official"] = {
            "note": "off_* 取自《国家公路网规划》(2022) 国家高速公路网路线方案表：起讫点、主要控制点为规划文本原文；"
                    "规划不列逐条里程（off_km 为空），除环线外不给路线简称。",
            "g_refs_on_map": len(g_refs), "g_refs_matched": len(refs), "g_refs_unmatched": unmatched}
        _save(path, fc)
        print(f"    {name}: {hit} features / {len(refs)} of {len(g_refs)} G-numbers matched to the plan"
              + (f"; not in plan: {', '.join(unmatched)}" if unmatched else ""))


def _hsr():
    recs = load_interim("hsr_official")["hsr"]
    whole, segs = {}, {}
    for r in recs:
        for n in r["osm_names"]:
            (segs if r.get("segment") else whole).setdefault(n, []).append(r)
    for name in HSR:
        path, fc = _load(name)
        hit, names = 0, set()
        for f in fc["features"]:
            p = f["properties"]
            n = p.get("name")
            w, s = whole.get(n), segs.get(n)
            if not w and not s:
                continue
            hit += 1
            names.add(n)
            add = {"off_s": "hsr_official"}
            if w:
                # several pages may each state some of the facts: first record giving a field wins
                def first(k, w=w):
                    return next((r[k] for r in w if r.get(k) is not None), None)
                urls = list(dict.fromkeys(r["source_url"] for r in w))
                add.update(off_name=w[0]["official_name"], off_from=first("from"), off_to=first("to"),
                           off_km=first("length_km"), off_speed=first("speed"), off_opened=first("opened"),
                           off_url=urls[0], off_urls=urls, off_pub=list(dict.fromkeys(r["publisher"] for r in w)))
                note = first("note")
                if note:
                    add["off_note"] = note
            if s:
                add["off_segs"] = [{"name": r["official_name"], "seg": r["segment"], "km": r["length_km"],
                                    "speed": r["speed"], "from": r["from"], "to": r["to"], "opened": r["opened"],
                                    "url": r["source_url"]} for r in s]
            p.update(add)
        fc.setdefault("meta", {})["line_official"] = {
            "note": "off_* 为官方发布（国铁集团/新华社/人民日报等）的线路全长、设计时速、起终点、开通日期，逐条见 off_url；"
                    "off_segs 为仅有分段官方数据的线路。无官方数据的线路不赋值。len_km/from/to/via 仍为地图计算值。",
            "names_matched": len(names)}
        _save(path, fc)
        print(f"    {name}: {hit} features / {len(names)} line names with official facts")


def build():
    _motorways()
    _hsr()
