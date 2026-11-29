"""Ports: 交通运输部 annual 《港口货物、集装箱吞吐量》 table (main ports) + Wikidata port items for coordinates.

* poi_mot_ports      – latest full-year table (PDF) linked from www.mot.gov.cn/shuju/ (xxgk.mot.gov.cn)
* poi_wikidata_ports – SPARQL lookup of items labelled "<港口名>港" (e.g. 大连港, 宁波舟山港) with coordinates
"""
from __future__ import annotations

import json
import re
import urllib.parse

from ..core.source import Source, SourceInfo
from .poi_common import BROWSER_HEADERS, links, qid, read_csv, wd_download, wd_point

MOT_DATA = "https://www.mot.gov.cn/shuju/index.html"
PROVINCES = {"北京", "天津", "河北", "山西", "内蒙古", "辽宁", "吉林", "黑龙江", "上海", "江苏", "浙江", "安徽", "福建",
             "江西", "山东", "河南", "湖北", "湖南", "广东", "广西", "海南", "重庆", "四川", "贵州", "云南", "西藏",
             "陕西", "甘肃", "青海", "宁夏", "新疆"}
MUNICIPAL_PORTS = {"天津", "上海", "重庆"}  # province-level rows that are themselves a port


def _n(s):
    s = (s or "").replace(" ", "").replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


class MotPorts(Source):
    info = SourceInfo(
        id="poi_mot_ports",
        title="交通运输部：全国港口货物、集装箱吞吐量（年度，主要港口）",
        publisher="中华人民共和国交通运输部 综合规划司",
        homepage=MOT_DATA,
        license="政府公开信息（交通运输部政府信息公开·统计数据），注明来源使用",
        description="交通运输部每月发布的《港口货物、集装箱吞吐量》表，取最近一个完整年度（1-12 月累计）：沿海与内河"
                    "主要港口的货物吞吐量（万吨）、外贸货物吞吐量（万吨）、集装箱吞吐量（万TEU）及同比增速。"
                    "自 2024 年起只发布《全国港口与航道布局规划》所列主要港口。",
        used_for=["港口图层：货物吞吐量、集装箱吞吐量、排名"],
    )

    def _cached(self):
        found = sorted(self.raw_dir.glob("ports_*.pdf")) if self.raw_dir.exists() else []
        return found[-1] if found else None

    def fetch(self, force=False):
        if self._cached() and not force:
            return
        page = self.download(MOT_DATA, "mot_shuju.html", force=True, headers=BROWSER_HEADERS)
        best = None
        for h, t in links(page.read_bytes()):
            m = re.match(r"^(20\d\d)年港口货物、集装箱吞吐量$", t.strip())
            if m and (best is None or int(m.group(1)) > best[0]):
                best = (int(m.group(1)), urllib.parse.urljoin(MOT_DATA, h))
        if not best:
            raise RuntimeError("no full-year 港口货物、集装箱吞吐量 link on the MOT data page")
        year, url = best
        art = self.download(url, f"ports_{year}.html", force=force, headers=BROWSER_HEADERS)
        pdf = next((h for h, t in links(art.read_bytes()) if h.lower().endswith(".pdf")), None)
        if not pdf:
            raise RuntimeError(f"no PDF attachment on {url}")
        self.download(urllib.parse.urljoin(url, pdf), f"ports_{year}.pdf", force=force,
                      headers=BROWSER_HEADERS, expect_binary=True)

    def process(self):
        import pdfplumber
        path = self._cached()
        year = int(re.search(r"ports_(\d{4})", path.name).group(1))
        ports, zone, province = [], None, None
        with pdfplumber.open(path) as pdf:
            for p in pdf.pages:
                for t in p.extract_tables():
                    for r in t:
                        cells = [c or "" for c in r] + [""] * 8
                        head = (cells[0] + cells[1]).replace(" ", "").replace("\n", "")
                        if head.startswith("1.沿海"):
                            zone = "沿海"
                            continue
                        if head.startswith("2.内河"):
                            zone = "内河"
                            continue
                        if not zone or not head or _n(cells[2]) is None and _n(cells[6]) is None:
                            continue
                        name = head.replace("其中：", "")
                        if name in PROVINCES:
                            province = name
                            if name not in MUNICIPAL_PORTS:
                                continue
                        ports.append({"name": name, "zone": zone, "province": province,
                                      "throughput": _n(cells[2]), "throughput_yoy": _n(cells[3]),
                                      "foreign": _n(cells[4]), "teu": _n(cells[6]), "teu_yoy": _n(cells[7])})
        return {"vintage": f"{year} 年（1-12 月累计）", "year": year, "ports": ports,
                "_files": [path.name, f"ports_{year}.html"]}


def port_labels(name: str) -> list[str]:
    base = re.sub(r"\((沿海|沿江)\)$|内河$", "", name)
    out = [base + "港"] if not base.endswith("港") else [base]
    if base.endswith("港"):
        out.append(base[:-1] + "港")
    return out


class WikidataPorts(Source):
    info = SourceInfo(
        id="poi_wikidata_ports",
        title="Wikidata：中国港口条目坐标",
        publisher="Wikimedia 基金会 · Wikidata",
        homepage="https://www.wikidata.org/",
        license="CC0 1.0（公有领域贡献）",
        description="按交通运输部表中的港口名查询 Wikidata 中文名为“<港口名>港”的条目（如 大连港、宁波舟山港）及其"
                    "坐标（P625），作为港口位置。",
        used_for=["港口坐标"],
    )

    def fetch(self, force=False):
        from ..core.paths import RAW
        mot = MotPorts()
        if not mot._cached():
            mot.fetch()
        names = sorted({lab for p in mot.process()["ports"] for lab in port_labels(p["name"])})
        values = " ".join(json.dumps(n, ensure_ascii=False) + "@zh" for n in names)
        query = """SELECT ?i ?lab ?coord ?cls WHERE { VALUES ?lab { %s } ?i rdfs:label ?lab ; wdt:P625 ?coord .
                   OPTIONAL { ?i wdt:P31 ?cls } }""" % values
        wd_download(self, query, "ports.csv", force=force)

    def process(self):
        items = {}
        for r in read_csv(self.raw_dir / "ports.csv"):
            items.setdefault(r["lab"], {})
            q = qid(r["i"])
            it = items[r["lab"]].setdefault(q, {"qid": q, "coord": wd_point(r["coord"]), "classes": []})
            if r.get("cls"):
                it["classes"].append(qid(r["cls"]))
        return {"vintage": "Wikidata 下载日快照", "by_label": {k: list(v.values()) for k, v in items.items()},
                "_files": ["ports.csv"]}
