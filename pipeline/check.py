"""Validate web/data against docs/DATA_CONTRACTS.md. Prints PASS/NOTE/WARN/FAIL; returns 1 on any FAIL.

Each area may add checks as pipeline/checks/<name>.py with `def run(report)`; report(level, msg).
"""
from __future__ import annotations

import importlib
import json
import pkgutil

from .core.paths import WEB_DATA

_results: list[tuple[str, str]] = []


def report(level: str, msg: str) -> None:
    _results.append((level, msg))
    print(f"  {level:4s} {msg}")


def _core_checks():
    src_path = WEB_DATA / "sources.json"
    if not src_path.exists():
        report("FAIL", "web/data/sources.json missing (run catalog)")
        return
    ids = {s["id"] for s in json.loads(src_path.read_text(encoding="utf-8"))}
    report("PASS", f"sources.json: {len(ids)} sources")
    for name in ("provinces.json", "cities.json"):
        p = WEB_DATA / "stats" / name
        if not p.exists():
            report("WARN", f"stats/{name} missing")
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        bad, n = 0, 0
        for code, item in d["items"].items():
            for mid, val in item.get("m", {}).items():
                n += 1
                if val is None:
                    continue
                if not isinstance(val, dict) or "v" not in val or "y" not in val or "s" not in val:
                    bad += 1
                elif any(s.strip() not in ids for s in str(val["s"]).split(",")):
                    bad += 1
        report("FAIL" if bad else "PASS", f"stats/{name}: {len(d['items'])} items, {n} values, {bad} without valid v/y/s provenance")
    for p in sorted((WEB_DATA / "poi").glob("*.geojson")):
        d = json.loads(p.read_text(encoding="utf-8"))
        missing = sum(1 for f in d["features"] if f["properties"].get("s") not in ids)
        report("FAIL" if missing else "PASS", f"poi/{p.name}: {len(d['features'])} features, {missing} without valid source id")


def main() -> int:
    _results.clear()
    print("[check]")
    _core_checks()
    from . import checks as pkg
    for m in pkgutil.iter_modules(pkg.__path__):
        importlib.import_module(f"{pkg.__name__}.{m.name}").run(report)
    fails = sum(1 for lvl, _ in _results if lvl == "FAIL")
    print(f"  {fails} FAIL")
    return 1 if fails else 0
