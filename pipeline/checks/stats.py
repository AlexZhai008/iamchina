"""Checks for web/data/stats (DATA_CONTRACTS §3): coverage, plausible ranges, totals."""
from __future__ import annotations

import json
from collections import Counter, defaultdict

from ..core.paths import INTERIM, WEB_DATA

RANGES = {  # metric -> (min, max) plausible for a Chinese province / city
    "birth_rate": (3, 20), "death_rate": (3, 15), "natural_growth": (-12, 15),
    "urbanization": (20, 100), "share_2nd": (5, 75), "share_3rd": (25, 95),
    "gdp_growth": (-25, 80), "aged65": (3, 30), "edu_college": (3000, 60000),
    "income_pc": (15000, 120000), "density": (1, 30000), "gdp_pc": (20000, 600000),
    "pop": (1, 15000), "net_migration_rate": (-30, 60),
}


def _load(name):
    p = WEB_DATA / "stats" / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def run(report):
    metrics = _load("metrics.json")
    prov = _load("provinces.json")
    city = _load("cities.json")
    if not (metrics and prov and city):
        report("FAIL", "stats: metrics.json / provinces.json / cities.json missing (run: build stats_build)")
        return
    mids = {m["id"] for m in metrics}
    for name, d in (("provinces", prov), ("cities", city)):
        unknown = {k for it in d["items"].values() for k in it["m"]} - mids
        report("FAIL" if unknown else "PASS", f"stats/{name}: every metric id is in metrics.json" + (f" (unknown: {unknown})" if unknown else ""))

    # ---- coverage ----
    pi = prov["items"]
    report("PASS" if len(pi) == 34 else "FAIL", f"stats/provinces: {len(pi)} items (expect 34)")
    cnt, years = Counter(), defaultdict(Counter)
    for it in pi.values():
        for k, v in it["m"].items():
            cnt[k] += 1
            years[k][v["y"]] += 1
    report("NOTE", "stats/provinces coverage: " + ", ".join(
        f"{k} {cnt[k]} ({'/'.join(str(y) for y in sorted(years[k]))})" for k in sorted(cnt)))
    for k in ("pop", "gdp", "birth_rate", "urbanization", "income_pc", "pop_inflow"):
        mainland = sum(1 for c, it in pi.items() if int(c) < 700000 and k in it["m"])
        report("PASS" if mainland == 31 else "WARN", f"stats/provinces: {k} for {mainland}/31 mainland provinces")
    ci = city["items"]
    cc = Counter(k for it in ci.values() for k in it["m"])
    lv = Counter(it["level"] for it in ci.values())
    report("NOTE", f"stats/cities: {len(ci)} units ({dict(lv)}); coverage: " + ", ".join(f"{k} {cc[k]}" for k in sorted(cc)))

    # ---- ranges ----
    for name, items in (("provinces", pi), ("cities", ci)):
        bad = []
        for code, it in items.items():
            for k, (lo, hi) in RANGES.items():
                v = it["m"].get(k)
                if v and not lo <= v["v"] <= hi:
                    bad.append(f"{it['name']}.{k}={v['v']}")
        report("WARN" if bad else "PASS", f"stats/{name}: values within plausible ranges" + (f" — outside: {bad[:12]}" if bad else ""))

    # ---- totals: sum of provinces vs national ----
    try:
        nat = json.loads((INTERIM / "nbs_fsnd.json").read_text(encoding="utf-8"))["data"]["national"]
    except FileNotFoundError:
        nat = None
    if nat:
        for k, tol in (("gdp", 0.05), ("pop", 0.01)):
            ys = Counter(it["m"][k]["y"] for c, it in pi.items() if int(c) < 700000 and k in it["m"])
            y = max(ys, key=ys.get)
            tot = sum(it["m"][k]["v"] for c, it in pi.items() if int(c) < 700000 and k in it["m"] and it["m"][k]["y"] == y)
            n = nat.get(k, {}).get(str(y))
            if n:
                diff = tot / n - 1
                report("PASS" if abs(diff) <= tol else "WARN",
                       f"stats: Σ31 provinces {k} {y} = {tot:,.1f} vs national {n:,.1f} ({diff:+.2%})")
        # net migration must balance (census matrix is closed over the 31 provinces)
        net = sum(it["m"]["net_migration"]["v"] for it in pi.values() if "net_migration" in it["m"])
        report("PASS" if abs(net) < 1 else "WARN", f"stats: Σ net_migration over provinces = {net:.2f} 万人 (expect ≈0)")

    # ---- cities: sum within province vs province total ----
    by_prov = defaultdict(list)
    for it in ci.values():
        if it["level"] in ("city", "county"):
            by_prov[str(it["province_adcode"])].append(it)
    for k, tol in (("pop", 0.03), ("gdp", 0.03)):
        notes = []
        for pc, items in sorted(by_prov.items()):
            vals = [it["m"][k] for it in items if k in it["m"]]
            if not vals or len(vals) < len(items):
                continue  # incomplete province: no balance check
            y = vals[0]["y"]
            if any(v["y"] != y for v in vals):
                continue
            pv = None
            try:
                pv = json.loads((INTERIM / "nbs_fsnd.json").read_text(encoding="utf-8"))["data"]["provinces"][pc][k].get(str(y))
            except (FileNotFoundError, KeyError):
                pass
            if pv:
                diff = sum(v["v"] for v in vals) / pv - 1
                notes.append((pi[pc]["name"], diff))
        bad = [f"{n} {d:+.1%}" for n, d in notes if abs(d) > tol]
        report("WARN" if bad else "PASS", f"stats/cities: Σ{k} of complete provinces vs provincial total ({len(notes)} provinces checked)"
               + (f" — off: {bad}" if bad else ""))
