"""Scenic POIs: UNESCO World Heritage List (official XML) + Wikidata (5A scenic areas; Chinese names/coords).

* poi_unesco_whc      – whc.unesco.org/en/list/xml : every inscribed property with category, year and
                        component coordinates; filtered to sites in China (iso cn, incl. transnational)
* poi_wikidata_scenic – SPARQL (a) items designated "Chinese AAAAA-rated tourist attraction"
                        (Q6838244, P31) with coordinates, admin unit and
                        designation date; (b) items with a World Heritage Site ID (P757) in China, for the
                        Chinese name of each UNESCO site.
"""
from __future__ import annotations

import html
import re

from ..core.source import Source, SourceInfo
from .poi_common import WD_CHINA, qid, read_csv, wd_download, wd_point

FIVE_A_QUERY = """
SELECT ?i ?coord ?lab ?lang ?start WHERE {
  ?i p:P31 ?st . ?st ps:P31 wd:Q6838244 .
  OPTIONAL { ?st pq:P580 ?start }
  OPTIONAL { ?i wdt:P625 ?coord }
  ?i rdfs:label ?lab FILTER(LANG(?lab) IN ("zh","zh-hans","zh-cn"))
  BIND(LANG(?lab) AS ?lang)
}"""

WHS_QUERY = """
SELECT ?i ?whs ?coord ?lab ?lang WHERE {
  ?i wdt:P757 ?whs ; wdt:P17 ?c . VALUES ?c { %s }
  OPTIONAL { ?i wdt:P625 ?coord }
  ?i rdfs:label ?lab FILTER(LANG(?lab) IN ("zh","zh-hans","zh-cn"))
  BIND(LANG(?lab) AS ?lang)
}""" % WD_CHINA

LANG_PREF = {"zh-hans": 0, "zh-cn": 1, "zh": 2}


class UnescoWhc(Source):
    info = SourceInfo(
        id="poi_unesco_whc",
        title="UNESCO《世界遗产名录》（World Heritage List XML）",
        publisher="联合国教科文组织世界遗产中心（UNESCO World Heritage Centre）",
        homepage="https://whc.unesco.org/en/list/",
        license="© UNESCO 1992–2026；名录数据公开发布（whc.unesco.org 使用条款），注明来源",
        description="世界遗产中心发布的全部列入遗产地：名称、类别（文化/自然/混合）、列入年份、组成部分坐标"
                    "（WGS-84）。筛选位于中国（含跨国项目中的中国部分）的遗产地。",
        used_for=["世界遗产图层：类别、列入年份、位置"],
    )
    URL = "https://whc.unesco.org/en/list/xml/"

    def fetch(self, force=False):
        self.download(self.URL, "whc_list.xml", force=force)

    def process(self):
        t = (self.raw_dir / "whc_list.xml").read_text(encoding="utf-8")
        sites = []
        for row in re.findall(r"<row>(.*?)</row>", t, re.S):
            def g(tag):
                m = re.search(rf"<{tag}>(.*?)</{tag}>", row, re.S)
                return html.unescape(m.group(1)).strip() if m else ""
            iso = [c.strip() for c in g("iso_code").split(",")]
            if "cn" not in iso:
                continue
            pois = [(float(lo), float(la)) for la, lo, iso2 in re.findall(
                r"<poi><latitude>([-\d.]+)</latitude><longitude>([-\d.]+)</longitude><iso2>(\w*)</iso2></poi>", row)
                if iso2 == "cn"]
            sites.append({"id": int(g("id_number")), "name_en": g("site"), "category": g("category"),
                          "year": int(g("date_inscribed")) if g("date_inscribed").isdigit() else None,
                          "states": g("states"), "transnational": g("transnational") == "1",
                          "danger": g("danger") == "1", "url": g("http_url"), "pois": pois})
        return {"vintage": "世界遗产名录（下载日版本）", "sites": sites, "_files": ["whc_list.xml"]}


class WikidataScenic(Source):
    info = SourceInfo(
        id="poi_wikidata_scenic",
        title="Wikidata：国家 5A 级旅游景区与中国世界遗产中文名称",
        publisher="Wikimedia 基金会 · Wikidata",
        homepage="https://www.wikidata.org/wiki/Q6838244",
        license="CC0 1.0（公有领域贡献）",
        description="Wikidata SPARQL：被标注为“国家5A级旅游景区”（Q6838244，P31 实例）的条目，"
                    "含坐标与评定时间；以及带世界遗产编号（P757）的中国条目的中文名称和坐标。"
                    "注意：5A 名录取自 Wikidata 社区整理，并非文化和旅游部官方名录原件，可能有遗漏或滞后。",
        used_for=["5A 级景区名称与位置", "世界遗产中文名称"],
    )

    def fetch(self, force=False):
        wd_download(self, FIVE_A_QUERY, "five_a.csv", force=force)
        wd_download(self, WHS_QUERY, "whs.csv", force=force)

    @staticmethod
    def _items(rows, extra):
        items = {}
        for r in rows:
            q = qid(r["i"])
            it = items.setdefault(q, {"qid": q, "coord": wd_point(r.get("coord")), "label": None, "_p": 9,
                                      **{k: None for k in extra}})
            p = LANG_PREF.get(r.get("lang"), 9)
            if r.get("lab") and p < it["_p"]:
                it["label"], it["_p"] = r["lab"], p
            if not it["coord"]:
                it["coord"] = wd_point(r.get("coord"))
            for k in extra:
                v = r.get(k)
                if v and (it[k] is None or (k == "start" and v < it[k])):
                    it[k] = v
        for it in items.values():
            it.pop("_p")
        return list(items.values())

    def process(self):
        five = self._items(read_csv(self.raw_dir / "five_a.csv"), ["start"])
        for it in five:
            it["year"] = int(it.pop("start")[:4]) if it.get("start") else None
        whs = self._items(read_csv(self.raw_dir / "whs.csv"), ["whs"])
        return {"vintage": "Wikidata 下载日快照", "five_a": five, "whs": whs, "_files": ["five_a.csv", "whs.csv"]}
