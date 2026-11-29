"""Airports: CAAC annual airport production bulletin (figures) + OurAirports (coordinates, codes)
+ Wikidata (Chinese airport names ↔ IATA/ICAO, used to match the CAAC "城市/机场" names).

* poi_caac_airports – 《20XX年全国民用运输机场生产统计公报》 attachment "吞吐量排名.xlsx" (latest year
                      found on the CAAC statistics column page)
* poi_ourairports   – OurAirports airports.csv (public domain), China + HK + Macau + Taiwan
* poi_wikidata_airports – SPARQL: every item with an IATA code (P238) in PRC/HK/Macau/Taiwan,
                      with ICAO, coordinates, Chinese labels and aliases
"""
from __future__ import annotations

import re
import urllib.parse

from ..core.source import Source, SourceInfo
from .poi_common import (BROWSER_HEADERS, WD_CHINA, links, num, qid, read_csv, wd_download,
                         wd_point, xlsx_rows)

CAAC_LIST = "http://www.caac.gov.cn/XXGK/XXGK/TJSJ/TJSJ_1/"


class CaacAirports(Source):
    info = SourceInfo(
        id="poi_caac_airports",
        title="全国民用运输机场生产统计公报（机场吞吐量排名）",
        publisher="中国民用航空局（CAAC）",
        homepage=CAAC_LIST,
        license="政府公开信息（中国民用航空局政府信息公开·统计数据），注明来源使用",
        description="民航局每年发布的《全国民用运输机场生产统计公报》附件《全国民用运输机场吞吐量排名》：每个境内"
                    "运输机场的旅客吞吐量（人次）、货邮吞吐量（吨）、起降架次（架次）及名次。机场以“城市/机场”简称"
                    "列出，本项目通过 Wikidata 中文名与 IATA/ICAO 代码匹配到 OurAirports 坐标。不含港澳台。",
        used_for=["机场图层：旅客吞吐量、货邮吞吐量、起降架次、排名"],
    )

    def _cached(self):
        found = sorted(self.raw_dir.glob("caac_*_rank.xlsx")) if self.raw_dir.exists() else []
        return found[-1] if found else None

    def fetch(self, force=False):
        if self._cached() and not force:
            return
        page = self.download(CAAC_LIST, "tjsj_list.html", force=True, headers=BROWSER_HEADERS)
        best = None
        for href, title in links(page.read_bytes()):
            m = re.match(r"(20\d\d)年全国民用运输机场生产统计公报$", title.strip())
            if m and (best is None or int(m.group(1)) > best[0]):
                best = (int(m.group(1)), urllib.parse.urljoin(CAAC_LIST, href))
        if not best:
            raise RuntimeError("no 全国民用运输机场生产统计公报 link on the CAAC statistics page")
        year, url = best
        art = self.download(url, f"caac_{year}_bulletin.html", force=force, headers=BROWSER_HEADERS)
        att = [(h, t) for h, t in links(art.read_bytes()) if h.lower().endswith((".xlsx", ".xls", ".pdf"))]
        rank = next((h for h, t in att if "排名" in t and h.lower().endswith(".xlsx")), None)
        if not rank:
            raise RuntimeError(f"no 吞吐量排名.xlsx attachment on {url}")
        self.download(urllib.parse.urljoin(url, rank), f"caac_{year}_rank.xlsx", force=force,
                      headers=BROWSER_HEADERS, expect_binary=True)
        pdf = next((h for h, t in att if h.lower().endswith(".pdf")), None)
        if pdf:
            self.download(urllib.parse.urljoin(url, pdf), f"caac_{year}_bulletin.pdf", force=force,
                          headers=BROWSER_HEADERS, expect_binary=True)

    def process(self):
        path = self._cached()
        if not path:
            raise FileNotFoundError("run: python -m pipeline fetch poi_caac_airports")
        year = int(re.search(r"caac_(\d{4})_rank", path.name).group(1))
        rows = xlsx_rows(path)
        hdr = next(i for i, r in enumerate(rows) if r and r[0] and str(r[0]).strip() == "合计")
        airports, note = [], None
        for r in rows[hdr + 1:]:
            name = (str(r[0]).strip() if r[0] else "")
            if not name:
                continue
            if name.startswith("注"):
                note = name
                break
            city, _, short = name.partition("/")
            # columns: name | pax rank, pax, pax prev, % | cargo rank, cargo, prev, % | mov rank, mov, prev, %
            airports.append({
                "caac_name": name, "city": city.strip(), "short": short.strip(),
                "pax_rank": int(r[1]) if num(r[1]) else None, "pax": num(r[2]), "pax_prev": num(r[3]),
                "cargo_rank": int(r[5]) if num(r[5]) else None, "cargo": num(r[6]), "cargo_prev": num(r[7]),
                "mov_rank": int(r[9]) if num(r[9]) else None, "movements": num(r[10]), "mov_prev": num(r[11]),
            })
        files = [path.name] + [f"caac_{year}_bulletin.{e}" for e in ("html", "pdf")
                               if (self.raw_dir / f"caac_{year}_bulletin.{e}").exists()]
        return {"vintage": f"{year} 年", "year": year, "note": note, "airports": airports, "_files": files}


class OurAirports(Source):
    info = SourceInfo(
        id="poi_ourairports",
        title="OurAirports 全球机场数据（airports.csv）",
        publisher="OurAirports（David Megginson 等）",
        homepage="https://ourairports.com/data/",
        license="Public Domain（公有领域）",
        description="全球机场位置、类型、IATA/ICAO 代码（WGS-84，写出前转换为 GCJ-02）。用于机场坐标；"
                    "港澳台机场仅有位置、无民航局吞吐量。",
        used_for=["机场坐标、IATA/ICAO 代码", "港澳台机场位置"],
    )
    URL = "https://davidmegginson.github.io/ourairports-data/airports.csv"

    def fetch(self, force=False):
        self.download(self.URL, "airports.csv", force=force)

    def process(self):
        out = []
        for r in read_csv(self.raw_dir / "airports.csv"):
            # "XP" = OurAirports' code for the South China Sea islands (e.g. 永兴岛, 三沙市)
            if r["iso_country"] not in ("CN", "HK", "MO", "TW", "XP") or r["type"] == "closed":
                continue
            if r["type"] not in ("large_airport", "medium_airport", "small_airport"):
                continue
            out.append({"ident": r["ident"], "type": r["type"], "name": r["name"], "country": "CN" if r["iso_country"] == "XP" else r["iso_country"],
                        "lat": float(r["latitude_deg"]), "lng": float(r["longitude_deg"]),
                        "municipality": r["municipality"], "scheduled": r["scheduled_service"] == "yes",
                        "icao": r["icao_code"] or (r["gps_code"] if re.fullmatch(r"Z[A-Z]{3}|V[HM][A-Z]{2}|RC[A-Z]{2}", r["gps_code"] or "") else "")
                        or next(iter(re.findall(r"(Z[A-Z]{3})", r["keywords"] or "")), ""),
                        "iata": r["iata_code"], "keywords": r["keywords"]})
        return {"vintage": "OurAirports 持续更新（下载日快照）", "airports": out, "_files": ["airports.csv"]}


AIRPORT_QUERY = """
SELECT ?a ?iata ?icao ?coord ?closed ?lab ?lang ?alt WHERE {
  { ?a wdt:P238 [] } UNION { ?a wdt:P239 [] }
  ?a wdt:P17 ?c . VALUES ?c { %s }
  OPTIONAL { ?a wdt:P238 ?iata }
  OPTIONAL { ?a wdt:P239 ?icao }
  OPTIONAL { ?a wdt:P625 ?coord }
  OPTIONAL { ?a wdt:P3999|wdt:P576 ?closed }
  { ?a rdfs:label ?lab BIND(0 AS ?alt) } UNION { ?a skos:altLabel ?lab BIND(1 AS ?alt) }
  FILTER(LANG(?lab) IN ("zh","zh-hans","zh-cn","zh-hant","zh-tw","zh-hk"))
  BIND(LANG(?lab) AS ?lang)
}""" % WD_CHINA


LANG_PREF = {"zh-hans": 0, "zh-cn": 1, "zh": 2, "zh-hant": 5, "zh-tw": 6, "zh-hk": 7}


class WikidataAirports(Source):
    info = SourceInfo(
        id="poi_wikidata_airports",
        title="Wikidata：中国机场中文名称与 IATA/ICAO 代码",
        publisher="Wikimedia 基金会 · Wikidata",
        homepage="https://www.wikidata.org/",
        license="CC0 1.0（公有领域贡献）",
        description="Wikidata SPARQL 查询：中华人民共和国（含港澳台）所有带 IATA（P238）或 ICAO（P239）代码的条目及其 ICAO 代码、"
                    "坐标、中文名称和别名。用于把民航局公报里的“城市/机场”简称匹配到机场代码。",
        used_for=["机场中文名称", "公报机场名 ↔ IATA/ICAO 匹配"],
    )

    def fetch(self, force=False):
        wd_download(self, AIRPORT_QUERY, "airports.csv", force=force)

    def process(self):
        items: dict[str, dict] = {}
        for r in read_csv(self.raw_dir / "airports.csv"):
            q = qid(r["a"])
            it = items.setdefault(q, {"qid": q, "iata": r.get("iata") or "", "icao": r.get("icao") or "",
                                      "coord": wd_point(r.get("coord")), "closed": bool(r.get("closed")),
                                      "labels": [], "label": None})
            if r["lab"] and r["lab"] not in it["labels"]:
                it["labels"].append(r["lab"])
            # display name: simplified-Chinese main label first
            pref = LANG_PREF.get(r.get("lang"), 9) + 10 * int(r.get("alt") or 0)
            if r["lab"] and (it["label"] is None or pref < it["_pref"]):
                it["label"], it["_pref"] = r["lab"], pref
        for it in items.values():
            it.pop("_pref", None)
        return {"vintage": "Wikidata 下载日快照", "items": list(items.values()), "_files": ["airports.csv"]}
