"""Universities: MOE 《全国普通高等学校名单》 + MOE 211 / 985 / 第二轮“双一流” lists + Wikidata labels & coordinates.

* poi_moe_universities – the latest 全国高等学校名单 notice on the MOE public-information column
                         (attachment 1 = 普通高等学校 .xls: name, 学校标识码, 主管部门, 所在地, 办学层次, 备注),
                         the 211 and 985 project school lists (MOE html pages) and the 2022 第二轮“双一流”
                         建设高校及建设学科名单 (PDF attachment 1)
* poi_wikidata_universities – SPARQL: higher-education institutions (P31/P279* Q38723) in the PRC with
                         Chinese labels/aliases, coordinates and inception (P571)
"""
from __future__ import annotations

import re
import urllib.parse

from ..core.source import Source, SourceInfo
from .poi_common import BROWSER_HEADERS, html_text, links, qid, read_csv, wd_download, wd_point, xls_rows

MOE_COLUMN = "http://www.moe.gov.cn/jyb_xxgk/s5743/s5744/"
LIST_211 = "http://www.moe.gov.cn/srcsite/A22/s7065/200512/t20051223_82762.html"
LIST_985 = "http://www.moe.gov.cn/srcsite/A22/s7065/200612/t20061206_128833.html"
SYL_PAGE = "http://www.moe.gov.cn/srcsite/A22/s7065/202202/t20220211_598710.html"


class MoeUniversities(Source):
    info = SourceInfo(
        id="poi_moe_universities",
        title="全国普通高等学校名单；“211工程”“985工程”学校名单；第二轮“双一流”建设高校名单",
        publisher="中华人民共和国教育部",
        homepage=MOE_COLUMN,
        license="政府公开信息（教育部政府信息公开），注明来源使用",
        description="教育部每年公布的《全国普通高等学校名单》（学校名称、学校标识码、主管部门、所在地、办学层次"
                    "本科/专科、民办/中外合作办学备注，不含港澳台）；教育部公布的“211工程”学校名单（2005）、"
                    "“985工程”学校名单（2006）以及教育部 财政部 国家发展改革委 2022 年公布的第二轮“双一流”建设"
                    "高校及建设学科名单。211/985 为历史工程名单，个别学校已更名（如第二军医大学→海军军医大学）。",
        used_for=["高校名单与办学层次", "985 / 211 / 双一流 标记"],
    )

    def _cached(self):
        found = sorted(self.raw_dir.glob("moe_list_*.xls")) if self.raw_dir.exists() else []
        return found[-1] if found else None

    def fetch(self, force=False):
        if force or not self._cached():
            col = self.download(MOE_COLUMN, "moe_column.html", force=True, headers=BROWSER_HEADERS)
            notice = next((urllib.parse.urljoin(MOE_COLUMN, h) for h, t in links(col.read_bytes())
                           if t.strip() == "全国高等学校名单"), None)
            if not notice:
                raise RuntimeError("no 全国高等学校名单 notice on the MOE column page")
            stamp = re.search(r"/(\d{6})/t(\d{8})_", notice).group(2)
            page = self.download(notice, f"moe_notice_{stamp}.html", force=force, headers=BROWSER_HEADERS)
            atts = [h for h, t in links(page.read_bytes()) if h.lower().endswith((".xls", ".xlsx"))]
            # attachment 1 = 普通高等学校 (the other one lists 成人高等学校)
            text = page.read_bytes().decode("utf-8", errors="replace")
            first = min(atts, key=lambda h: text.find(h)) if atts else None
            if not first:
                raise RuntimeError(f"no xls attachment on {notice}")
            self.download(urllib.parse.urljoin(notice, first), f"moe_list_{stamp}.xls", force=force,
                          headers=BROWSER_HEADERS, expect_binary=True)
        self.download(LIST_211, "list_211.html", force=force, headers=BROWSER_HEADERS)
        self.download(LIST_985, "list_985.html", force=force, headers=BROWSER_HEADERS)
        syl = self.download(SYL_PAGE, "syl_notice.html", force=force, headers=BROWSER_HEADERS)
        pdfs = [h for h, t in links(syl.read_bytes()) if h.lower().endswith(".pdf")]
        text = syl.read_bytes().decode("utf-8", errors="replace")
        pdfs.sort(key=lambda h: text.find(h))
        if pdfs:
            self.download(urllib.parse.urljoin(SYL_PAGE, pdfs[0]), "syl_list.pdf", force=force,
                          headers=BROWSER_HEADERS, expect_binary=True)

    @staticmethod
    def _project_list(path) -> list[str]:
        t = html_text(path.read_bytes())
        t = re.sub(r"\s+", " ", t)
        m = re.search(r"内容概述：.*?学校名单 (.*?) 点击右上角", t)
        body = m.group(1) if m else ""
        return [w for w in body.split(" ") if re.search(r"(大学|学院)$", w)]

    def _syl(self) -> list[str]:
        path = self.raw_dir / "syl_list.pdf"
        if not path.exists():
            return []
        import pdfplumber
        names = []
        with pdfplumber.open(path) as pdf:
            for p in pdf.pages:
                for line in (p.extract_text() or "").splitlines():
                    m = re.match(r"^([一-鿿]+(?:大学|学院|研究院)(?:（[一-鿿]+）)?)：", line.strip())
                    if m and m.group(1) not in names:
                        names.append(m.group(1))
        return names

    def process(self):
        path = self._cached()
        stamp = re.search(r"moe_list_(\d{8})", path.name).group(1)
        rows = xls_rows(path)
        hdr = next(i for i, r in enumerate(rows) if r and str(r[0]).strip() == "序号")
        cols = [str(c).strip() for c in rows[hdr]]
        unis, province = [], None
        for r in rows[hdr + 1:]:
            if not isinstance(r[0], float):
                m = re.match(r"^(\S+?)（\d+所）", str(r[0]).strip())
                if m:
                    province = m.group(1)
                continue
            d = dict(zip(cols, r))
            code = d.get("学校标识码")
            unis.append({"name": str(d["学校名称"]).strip(), "code": str(int(code)) if isinstance(code, float) else str(code),
                         "authority": d.get("主管部门"), "city": str(d.get("所在地") or "").strip(),
                         "province": province, "level": d.get("办学层次"), "remark": d.get("备注") or None})
        syl = self._syl()
        files = [path.name, f"moe_notice_{stamp}.html", "list_211.html", "list_985.html", "syl_notice.html"]
        if (self.raw_dir / "syl_list.pdf").exists():
            files.append("syl_list.pdf")
        return {"vintage": f"截至 {stamp[:4]}-{stamp[4:6]}-{stamp[6:]}（名单）；211/985 为 2005/2006 年名单；双一流为 2022 年第二轮",
                "as_of": f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:]}", "universities": unis,
                "p211": self._project_list(self.raw_dir / "list_211.html"),
                "p985": self._project_list(self.raw_dir / "list_985.html"), "syl": syl,
                "_files": [f for f in files if (self.raw_dir / f).exists()]}


UNI_QUERY = """
SELECT ?i ?coord ?lab ?lang ?alt ?inc WHERE {
  ?i wdt:P17 wd:Q148 ; wdt:P31 ?cls .
  ?cls wdt:P279* wd:Q38723 .
  OPTIONAL { ?i wdt:P625 ?coord }
  OPTIONAL { ?i wdt:P571 ?inc }
  { ?i rdfs:label ?lab BIND(0 AS ?alt) } UNION { ?i skos:altLabel ?lab BIND(1 AS ?alt) }
  FILTER(LANG(?lab) IN ("zh","zh-hans","zh-cn"))
  BIND(LANG(?lab) AS ?lang)
}"""


class WikidataUniversities(Source):
    info = SourceInfo(
        id="poi_wikidata_universities",
        title="Wikidata：中国高等教育机构中文名称、坐标与创办时间",
        publisher="Wikimedia 基金会 · Wikidata",
        homepage="https://www.wikidata.org/wiki/Q38723",
        license="CC0 1.0（公有领域贡献）",
        description="Wikidata SPARQL：国家为中华人民共和国、类型为高等教育机构（Q38723）及其子类的条目，含中文名称、"
                    "别名、坐标（P625）与成立时间（P571）。按学校全称与教育部名单精确匹配。",
        used_for=["高校坐标", "高校创办年份"],
    )

    def fetch(self, force=False):
        wd_download(self, UNI_QUERY, "universities.csv", force=force)

    def process(self):
        items = {}
        for r in read_csv(self.raw_dir / "universities.csv"):
            q = qid(r["i"])
            it = items.setdefault(q, {"qid": q, "coord": None, "inc": None, "labels": [], "aliases": []})
            it["coord"] = it["coord"] or wd_point(r.get("coord"))
            if r.get("inc") and re.match(r"^\d{4}", r["inc"]):
                y = int(r["inc"][:4])
                it["inc"] = min(it["inc"], y) if it["inc"] else y
            key = "aliases" if r.get("alt") == "1" else "labels"
            if r["lab"] not in it[key]:
                it[key].append(r["lab"])
        return {"vintage": "Wikidata 下载日快照", "items": list(items.values()), "_files": ["universities.csv"]}
