"""ChinaMap data pipeline CLI.

  python -m pipeline list
  python -m pipeline fetch [source ...] [--force]
  python -m pipeline process [source ...]
  python -m pipeline build [builder ...]
  python -m pipeline catalog            # web/data/sources.json from SourceInfo + manifests
  python -m pipeline check
  python -m pipeline all [--offline]
  python -m pipeline serve [--port 8766]

Sources: any module in pipeline/sources/ defining a subclass of core.source.Source with `info`.
Builders: any module in pipeline/build/ with ORDER (int, lower first), REQUIRES (list of source ids)
and build() -> None.
"""
from __future__ import annotations

import importlib
import inspect
import json
import pkgutil
import sys
import traceback

from .core import fetch
from .core.paths import ROOT, WEB, WEB_DATA
from .core.source import Source
from .core.store import atomic_write_text, save_interim


def discover_sources() -> dict[str, Source]:
    from . import sources as pkg
    out: dict[str, Source] = {}
    for m in pkgutil.iter_modules(pkg.__path__):
        if m.name.startswith("_"):
            continue
        mod = importlib.import_module(f"{pkg.__name__}.{m.name}")
        for _, cls in inspect.getmembers(mod, inspect.isclass):
            if issubclass(cls, Source) and cls is not Source and getattr(cls, "info", None) and cls.__module__ == mod.__name__:
                inst = cls()
                out[inst.id] = inst
    return out


def discover_builders() -> list:
    from . import build as pkg
    mods = []
    for m in pkgutil.iter_modules(pkg.__path__):
        if m.name.startswith("_"):
            continue
        mod = importlib.import_module(f"{pkg.__name__}.{m.name}")
        if hasattr(mod, "build"):
            mods.append(mod)
    return sorted(mods, key=lambda x: (getattr(x, "ORDER", 50), x.__name__))


def cmd_fetch(names, force=False):
    srcs = discover_sources()
    for sid in names or srcs:
        print(f"[fetch] {sid}")
        srcs[sid].fetch(force=force)


def cmd_process(names):
    srcs = discover_sources()
    for sid in names or srcs:
        print(f"[process] {sid}")
        data = srcs[sid].process()
        save_interim(sid, data, vintage=data.get("vintage") if isinstance(data, dict) else None)


def cmd_build(names):
    for mod in discover_builders():
        short = mod.__name__.rsplit(".", 1)[-1]
        if names and short not in names:
            continue
        print(f"[build] {short}")
        mod.build()


def cmd_catalog():
    from .core.store import load_interim_payload
    srcs = discover_sources()
    out = []
    for sid, s in sorted(srcs.items()):
        entry = s.info.to_dict()
        manifest = fetch.read_manifest(sid)
        try:
            payload = load_interim_payload(sid)
            entry["vintage"] = payload.get("vintage")
            used = payload.get("files")
        except FileNotFoundError:
            used = None
        files = []
        for rel, m in sorted(manifest.items()):
            if used is not None and rel not in used:
                continue
            files.append({"file": rel, "url": m["url"], "retrieved": m["retrieved"], "sha256": m["sha256"], "bytes": m["bytes"]})
        entry["files"] = files
        out.append(entry)
    atomic_write_text(WEB_DATA / "sources.json", json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    print(f"    → web/data/sources.json ({len(out)} sources)")


def cmd_check():
    from . import check
    return check.main()


def cmd_serve(port=8766):
    import functools
    import http.server
    class NoCache(http.server.SimpleHTTPRequestHandler):
        def end_headers(self):
            self.send_header("Cache-Control", "no-cache")
            super().end_headers()

    handler = functools.partial(NoCache, directory=str(WEB))
    handler.func.extensions_map.update({".geojson": "application/geo+json", ".pbf": "application/x-protobuf", ".js": "text/javascript"})
    class Server(http.server.ThreadingHTTPServer):
        request_queue_size = 256  # default 5 refuses parallel tile requests on Windows
        daemon_threads = True

    with Server(("127.0.0.1", port), handler) as httpd:
        print(f"serving {WEB} at http://127.0.0.1:{port}")
        httpd.serve_forever()


def main(argv):
    if not argv:
        print(__doc__)
        return 0
    cmd, *rest = argv
    force = "--force" in rest
    if "--offline" in rest:
        fetch.OFFLINE = True
    port = 8766
    if "--port" in rest:
        port = int(rest[rest.index("--port") + 1])
    names = [a for a in rest if not a.startswith("--") and not a.isdigit()]
    if cmd == "list":
        for sid, s in sorted(discover_sources().items()):
            print(f"source  {sid:28s} {s.info.title}")
        for mod in discover_builders():
            print(f"builder {mod.__name__.rsplit('.', 1)[-1]}")
    elif cmd == "fetch":
        cmd_fetch(names, force)
    elif cmd == "process":
        cmd_process(names)
    elif cmd == "build":
        cmd_build(names)
    elif cmd == "catalog":
        cmd_catalog()
    elif cmd == "check":
        return cmd_check()
    elif cmd == "all":
        if not fetch.OFFLINE:
            cmd_fetch(names, force)
        cmd_process(names)
        cmd_build([])
        cmd_catalog()
        return cmd_check()
    elif cmd == "serve":
        cmd_serve(port)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
