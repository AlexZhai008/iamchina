"""Prefecture-level (地级) statistics from provincial statistics bureaus (省统计局).

There is no free national table of prefecture-level 常住人口 / GDP (中国城市统计年鉴 is a paid
publication), so each province's own official publication is used: its 统计年鉴 tables
(分市地区生产总值, 各市年末常住人口 …) or its 人口主要数据公报. Each entry of CONFIG below is one
downloaded file (URL + sha256 in the manifest) and says exactly where the values sit:

  mode "rows": the city name is in cell `name_col` of a table row, the value in cell `col`
  mode "cols": city names are the cells of header row `hdr` (cell i -> data cell i + `off`)
               and the values are in row `row`
  mode "blocks": a row holding only a city name, then one row per year (`col` within the year row)
  mode "text": plain text after `anchor`; pairs "<城市名><数字>" up to `stop`

Values are stored under the *table's* city name; build/stats_build.py maps names to DataV
adcodes within the province (prefix match, e.g. "恩施州" -> 恩施土家族苗族自治州).
"""
from __future__ import annotations

import re

from ..core.source import Source, SourceInfo

# Each file: url, rel (local name), mode params, and "metrics": {metric: {"year": y, ...mode params}}
HUBEI_ZIP = "http://tjj.hubei.gov.cn/tjsj/sjkscx/tjnj/qstjnj/202601/P020260114553839802144.zip"
CONFIG: dict[int, dict] = {
    420000: {"publisher": "湖北省统计局", "title": "湖北统计年鉴2025", "files": [
        {"url": HUBEI_ZIP, "rel": "420000_nj2025.zip", "member": "0115-", "mode": "rows",
         "metrics": {"gdp": {"col": 2}, "gdp_1st": {"col": 3}, "gdp_2nd": {"col": 4}, "gdp_3rd": {"col": 5}},
         "year": 2024, "table": "1-15 市、州生产总值(2024)"},
        {"url": HUBEI_ZIP, "rel": "420000_nj2025.zip", "member": "0204-0", "mode": "rows",
         "metrics": {"pop": {"panels": [(0, 3), (4, 7)]}}, "year": 2024, "table": "2-4 全省市、州、县年底人口数(2024)·常住人口"},
        {"url": HUBEI_ZIP, "rel": "420000_nj2025.zip", "member": "0204-1", "mode": "rows",
         "metrics": {"pop": {"panels": [(0, 3), (4, 7)]}}, "year": 2024, "table": "2-4 全省市、州、县年底人口数(2024)续·常住人口"},
    ]},
    370000: {"publisher": "山东省统计局", "title": "山东统计年鉴2025", "files": [
        {"url": "http://tjj.shandong.gov.cn/tjnj/nj2025/zk/html/02-06.xls", "rel": "370000_gdp.xls", "mode": "rows",
         "metrics": {"gdp": {"col": 4}, "gdp_1st": {"col": 8}, "gdp_2nd": {"col": 12}, "gdp_3rd": {"col": 16}, "gdp_pc": {"col": 24}},
         "year": 2024, "table": "2-6 各市地区生产总值", "check_hdr": {"row_has": "'2024'", "col": 4}},
        {"url": "http://tjj.shandong.gov.cn/tjnj/nj2025/zk/html/03-04.xls", "rel": "370000_pop.xls", "mode": "rows",
         "metrics": {"pop": {"col": 2}}, "year": 2024, "table": "3-4 各市人口数(2024年)·年末总人口（常住）"},
    ]},
    440000: {"publisher": "广东省统计局", "title": "广东统计年鉴2025", "files": [
        {"url": "http://tjnj.gdstats.gov.cn:8080/tjnj/2025/directory/02/html/02-24-0.htm", "rel": "440000_gdp.htm",
         "mode": "rows", "metrics": {"gdp": {"col": 2}, "gdp_1st": {"col": 3}, "gdp_2nd": {"col": 4}, "gdp_3rd": {"col": 5}},
         "year": 2024, "table": "2-24 各市地区生产总值(2024年)"},
        {"url": "http://tjnj.gdstats.gov.cn:8080/tjnj/2025/directory/03/html/03-07.htm", "rel": "440000_pop.htm",
         "mode": "rows", "metrics": {"pop": {"col": 10}}, "year": 2024, "table": "3-7 各市年末常住人口数", "check_hdr": {"row_has": "2024", "col": 10}},
    ]},
    320000: {"publisher": "江苏省统计局", "title": "江苏统计年鉴2025", "files": [
        {"url": "http://tj.jiangsu.gov.cn/2025/nj02/nj0209.htm", "rel": "320000_gdp.htm",
         "mode": "rows", "metrics": {"gdp": {"col": 8}}, "year": 2024, "table": "2-9 分市地区生产总值", "check_hdr": {"row_has": "2024", "col": 6}},
        {"url": "http://tj.jiangsu.gov.cn/2025/nj03/nj0306.htm", "rel": "320000_pop.htm",
         "mode": "cols", "hdr": 3, "off": 2, "metrics": {"pop": {"row": 20}}, "year": 2024, "table": "3-6 按地区分常住人口",
         "check_row": {"row": 20, "cell0": "2024"}},
    ]},
}

SC = "http://tjj.sc.gov.cn/scstjj/tjnjnew/2025/zk/html/"
CONFIG[510000] = {"publisher": "四川省统计局", "title": "四川统计年鉴2025", "files": [
    {"url": SC + "02-05.xls", "rel": "510000_gdp.xls", "mode": "rows", "year": 2024, "table": "2-5 各市(州)按三次产业分地区生产总值(2024年)",
     "metrics": {"gdp": {"col": 2}, "gdp_1st": {"col": 3}, "gdp_2nd": {"col": 4}, "gdp_3rd": {"col": 5}, "gdp_pc": {"col": 6}}},
    {"url": SC + "03-02.xls", "rel": "510000_pop.xls", "mode": "rows", "year": 2024, "table": "3-2 各市(州)年末常住人口数",
     "metrics": {"pop": {"col": 12}}, "check_hdr": {"row_has": "2024", "col": 12}},
]}

HB = "https://tjj.hebei.gov.cn/hbstjj/tjnj/2025/zk/html/"
CONFIG[130000] = {"publisher": "河北省统计局", "title": "河北统计年鉴2025", "files": [
    {"url": HB + "0308.xls", "rel": "130000_gdp.xls", "mode": "rows", "year": 2024, "table": "3-8 分市地区生产总值(2024年)",
     "metrics": {"gdp": {"col": 2}, "gdp_1st": {"col": 3}, "gdp_2nd": {"col": 4}, "gdp_3rd": {"col": 5}, "gdp_pc": {"col": 6}},
     "note": "石家庄、保定为含辛集、定州的全市口径"},
    {"url": HB + "0204.xls", "rel": "130000_pop.xls", "mode": "rows", "year": 2024, "table": "2-4 分市人口城乡构成(2024年)·总人口(年末常住)",
     "metrics": {"pop": {"col": 2}}, "note": "石家庄、保定为含辛集、定州的全市口径"},
]}
FJ = "https://tjj.fujian.gov.cn/tongjinianjian/dz2025/zk/html/"
CONFIG[350000] = {"publisher": "福建省统计局", "title": "福建统计年鉴2025", "files": [
    {"url": FJ + "21-01.xls", "rel": "350000_gdp.xls", "mode": "rows", "year": 2024, "table": "21-1 地区生产总值(2024年)",
     "metrics": {"gdp": {"col": 2}, "gdp_1st": {"col": 3}, "gdp_2nd": {"col": 4}, "gdp_3rd": {"col": 5}, "gdp_pc": {"col": 8}}},
    {"url": FJ + "21-04.xls", "rel": "350000_pop.xls", "mode": "rows", "year": 2024, "table": "21-4 年末常住人口数(2024年)",
     "metrics": {"pop": {"col": 2}}},
]}

AH = "https://tjj.ah.gov.cn/oldfiles/tjj/tjjweb/tjnj/2025/statics/"
CONFIG[340000] = {"publisher": "安徽省统计局", "title": "安徽统计年鉴2025", "files": [
    {"url": AH + "2-9.html", "rel": "340000_gdp.html", "mode": "rows", "year": 2024, "table": "2-9 各市生产总值",
     "metrics": {"gdp": {"col": 8}}, "check_hdr": {"row_has": "2024", "col": 8}},
    {"url": AH + "3-7.html", "rel": "340000_pop.html", "mode": "rows", "year": 2024, "table": "3-7 各市主要人口指标(2024年)·常住人口",
     "metrics": {"pop": {"col": 2}}},
]}

SN = "https://tjj.shaanxi.gov.cn/upload/2025/zk/html/"
CONFIG[610000] = {"publisher": "陕西省统计局", "title": "陕西统计年鉴2025", "files": [
    {"url": SN + "0309.xls", "rel": "610000_gdp.xls", "mode": "blocks", "year": 2024, "table": "3-9 各市(区)生产总值",
     "metrics": {"gdp": {"col": 1}, "gdp_1st": {"col": 2}, "gdp_2nd": {"col": 3}, "gdp_3rd": {"col": 4}, "gdp_pc": {"col": 6}}},
    {"url": SN + "0405.xls", "rel": "610000_pop.xls", "mode": "rows", "year": 2024, "table": "4-5 各市(区)常住人口和城镇人口比重",
     "metrics": {"pop": {"col": 16}}, "check_hdr": {"row_has": "2024年", "col": 16}},
]}

SX = "https://tjj.shanxi.gov.cn/tjsj/tjnj/nj2025/zk/html/"
CONFIG[140000] = {"publisher": "山西省统计局", "title": "山西统计年鉴2025", "files": [
    {"url": SX + "19-01.xls", "rel": "140000_gdp.xls", "mode": "rows", "year": 2024, "table": "19-1 地区生产总值(2024年)（原表单位万元，已换算为亿元）",
     "metrics": {"gdp": {"col": 2, "scale": 1e-4}, "gdp_1st": {"col": 3, "scale": 1e-4}, "gdp_2nd": {"col": 4, "scale": 1e-4},
                 "gdp_3rd": {"col": 5, "scale": 1e-4}, "gdp_pc": {"col": 9}}},
    {"url": SX + "19-11.xls", "rel": "140000_pop.xls", "mode": "rows", "year": 2024, "table": "19-11 常住人口及构成(2024年)（原表单位人，已换算为万人）",
     "metrics": {"pop": {"col": 2, "scale": 1e-4}}},
]}

LN = "https://tjj.ln.gov.cn/tjj/tjsj/otherpages/2025/zk/html/"
CONFIG[210000] = {"publisher": "辽宁省统计局", "title": "辽宁统计年鉴2025", "files": [
    {"url": LN + "03-08.xls", "rel": "210000_gdp.xls", "mode": "rows", "year": 2024, "table": "3-8 各地区生产总值(2024年)",
     "metrics": {"gdp": {"col": 1}, "gdp_1st": {"col": 2}, "gdp_2nd": {"col": 3}, "gdp_3rd": {"col": 4}, "gdp_pc": {"col": 5}}},
]}

GX = "http://tjj.gxzf.gov.cn/tjsj/tjnj/material/tjnj20200415/2025/zk/html/"
CONFIG[450000] = {"publisher": "广西壮族自治区统计局", "title": "广西统计年鉴2025", "files": [
    {"url": GX + "03-06.xls", "rel": "450000_gdp.xls", "mode": "rows", "year": 2024, "table": "3-6 各市生产总值、人均地区生产总值(2024年)",
     "metrics": {"gdp": {"col": 2}, "gdp_1st": {"col": 3}, "gdp_2nd": {"col": 4}, "gdp_3rd": {"col": 7}, "gdp_pc": {"col": 8}}},
    {"url": GX + "02-06.xls", "rel": "450000_pop.xls", "mode": "rows", "year": 2024, "table": "2-6 各市县人口数(2024年末)·常住人口",
     "metrics": {"pop": {"col": 7}}},
]}

JL = "https://tjj.jl.gov.cn/tjsj/tjnj/2025/html/"
CONFIG[220000] = {"publisher": "吉林省统计局", "title": "吉林统计年鉴2025", "files": [
    {"url": JL + "20-2.html", "rel": "220000_gdp.html", "mode": "rows", "year": 2024, "table": "20-2 各市县地区生产总值(2024年)（原表单位万元，已换算为亿元）",
     "metrics": {"gdp": {"col": 1, "scale": 1e-4}, "gdp_1st": {"col": 2, "scale": 1e-4}, "gdp_2nd": {"col": 3, "scale": 1e-4},
                 "gdp_3rd": {"col": 4, "scale": 1e-4}, "gdp_pc": {"col": 5}}},
    {"url": JL + "20-4.html", "rel": "220000_pop.html", "mode": "rows", "year": 2024, "table": "20-4 全省常住人口(2024年末)",
     "metrics": {"pop": {"col": 1}}},
]}

HL = "https://tjj.hlj.gov.cn/tjjnianjian/2025/zk/html/"
CONFIG[230000] = {"publisher": "黑龙江省统计局", "title": "黑龙江统计年鉴2025", "files": [
    {"url": HL + "03-07.xls", "rel": "230000_gdp.xls", "mode": "rows", "year": 2024, "table": "3-7 分地区生产总值和指数",
     "metrics": {"gdp": {"col": 7}}, "check_hdr": {"row_has": "2024", "col": 7}},
    {"url": HL + "02-06.xls", "rel": "230000_pop.xls", "mode": "rows", "year": 2024, "table": "2-6 分地区年末人口数(2024年)·总人口（常住）",
     "metrics": {"pop": {"col": 2}}},
]}

JX = "http://tjj.jiangxi.gov.cn/resource/nj/2025CD/zk/html/"
CONFIG[360000] = {"publisher": "江西省统计局", "title": "江西统计年鉴2025", "files": [
    {"url": JX + "0115.xls", "rel": "360000_gdp.xls", "mode": "rows", "year": 2024, "table": "1-15 各设区市地区生产总值(2024年)",
     "metrics": {"gdp": {"col": 2}, "gdp_1st": {"col": 3}, "gdp_2nd": {"col": 4}, "gdp_3rd": {"col": 5}, "gdp_pc": {"col": 15}}},
    {"url": JX + "0205.xls", "rel": "360000_pop.xls", "mode": "rows", "year": 2024, "table": "2-5 各地区按城乡分的人口数(2024年末)（原表单位人，已换算为万人）",
     "metrics": {"pop": {"col": 2, "scale": 1e-4}}},
]}

HN = "http://222.240.193.190/2025tjnj/zk/html/"  # online edition linked from tjj.hunan.gov.cn (湖南统计年鉴2025 page)
CONFIG[430000] = {"publisher": "湖南省统计局", "title": "湖南统计年鉴2025", "files": [
    {"url": HN + "21-01.xls", "rel": "430000_gdp.xls", "mode": "rows", "year": 2024, "table": "21-1 按产业和主要行业分的地区生产总值(2024年)",
     "metrics": {"gdp": {"col": 2}, "gdp_1st": {"col": 3}, "gdp_2nd": {"col": 4}, "gdp_3rd": {"col": 5}, "gdp_pc": {"col": 15}}},
    {"url": HN + "21-03.xls", "rel": "430000_pop.xls", "mode": "rows", "year": 2024, "table": "21-3 年末常住人口(2024年)",
     "metrics": {"pop": {"col": 3}}},
]}

CONFIG[630000] = {"publisher": "青海省统计局（经青海省人民政府网转载）", "title": "2025年末青海省分市州常住人口分布情况", "files": [
    {"url": "http://www.qinghai.gov.cn/zwgk/system/2026/04/18/030097502.shtml", "rel": "630000_pop2025.html", "mode": "text",
     "anchor": "从分市州常住人口总量看", "stop": "从人口增减变化情况看", "year": 2025,
     "table": "青海省统计局发布的2025年末分市州常住人口（青海省人民政府网转载西海都市报报道）",
     "metrics": {"pop": {"pattern": r"([一-鿿]+?(?:市|州))(?:常住人口为)?([\d.]+)万人"}}},
]}

CONFIG[330000] = {"publisher": "浙江省统计局", "title": "2024年浙江省人口主要数据公报", "files": [
    {"url": "http://tjj.zj.gov.cn/art/2025/3/1/art_1229129205_5469687.html", "rel": "330000_pop2024.html", "mode": "text",
     "anchor": "各市常住人口总数分别为：", "stop": "。", "year": 2024, "table": "六、各市常住人口（2024年末）",
     "metrics": {"pop": {"pattern": r"([一-鿿]{2,4})([\d.]+)万人"}}},
]}

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"


def decode(b: bytes) -> str:
    m = re.search(rb'charset=["\']?([\w-]+)', b[:3000])
    enc = m.group(1).decode().lower() if m else "utf-8"
    if enc in ("gb2312", "gbk"):
        enc = "gb18030"
    try:
        return b.decode(enc)
    except (UnicodeDecodeError, LookupError):
        return b.decode("gb18030", "replace")


def table_rows(text: str) -> list[list[str]]:
    out = []
    for r in re.findall(r"<tr.*?</tr>", text, re.S | re.I):
        out.append([re.sub(r"<[^>]+>|&nbsp;|\s+", "", c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, re.S | re.I)])
    return out


def _num(s: str):
    s = s.replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def _label(s: str) -> str:
    """Chinese part of a bilingual label: '南京NanJing' -> '南京'."""
    m = re.match(r"[一-鿿·]+", s)
    return m.group(0) if m else ""


def zip_member(path, substr: str) -> tuple[str, bytes]:
    """(name, bytes) of the single member of zip `path` whose (GBK- or UTF-8-encoded) name contains `substr`."""
    import zipfile
    z = zipfile.ZipFile(path)
    hits = []
    for i in z.infolist():
        name = i.filename
        if not i.flag_bits & 0x800:
            try:
                name = name.encode("cp437").decode("gbk")
            except (UnicodeEncodeError, UnicodeDecodeError):
                pass
        if substr in name and not name.endswith("/"):
            hits.append((name, i))
    if len(hits) != 1:
        raise ValueError(f"{path}: {len(hits)} members match {substr!r}: {[h[0] for h in hits][:5]}")
    return hits[0][0], z.read(hits[0][1])


def xls_rows(path_or_bytes, panels=None) -> list[list[str]]:
    import xlrd
    if isinstance(path_or_bytes, (bytes, bytearray)):
        sh = xlrd.open_workbook(file_contents=path_or_bytes, encoding_override="gbk").sheet_by_index(0)
    else:
        sh = xlrd.open_workbook(str(path_or_bytes), encoding_override="gbk").sheet_by_index(0)
    cell = lambda v: repr(v) if isinstance(v, float) else "".join(str(v).split())
    return [[cell(sh.cell_value(r, c)) for c in range(sh.ncols)] for r in range(sh.nrows)]


def extract(text, f: dict) -> dict[str, dict[str, float]]:
    """`text`: decoded HTML, or a list of rows (xls). -> {metric: {city label: value}}"""
    out: dict[str, dict[str, float]] = {}
    if f["mode"] == "text":
        plain = re.sub(r"<script.*?</script>|<style.*?</style>", "", text, flags=re.S)
        plain = re.sub(r"\s+", "", re.sub(r"<[^>]+>|&nbsp;", "", plain))
        i = plain.index(f["anchor"])
        seg = plain[i + len(f["anchor"]): plain.index(f["stop"], i) if f.get("stop") else None]
        for metric, m in f["metrics"].items():
            out[metric] = {name: float(v) for name, v in re.findall(m.get("pattern", r"([一-鿿]{2,10}?)(?:市)?([\d.]+)万人"), seg)}
        return out
    rows = text if isinstance(text, list) else table_rows(text)
    if "check_hdr" in f:  # make sure the value column is the expected year
        c = f["check_hdr"]
        want = str(c["row_has"]).strip("'")
        if not any(len(r) > c["col"] and r[c["col"]].strip("'") in (want, want + ".0") for r in rows):
            raise ValueError(f"{f['rel']}: no header row with {c['row_has']!r} at cell {c['col']}")
    if "check_row" in f:
        c = f["check_row"]
        if rows[c["row"]][0].strip("'") not in (c["cell0"], c["cell0"] + ".0"):
            raise ValueError(f"{f['rel']}: row {c['row']} starts with {rows[c['row']][0]!r}, expected {c['cell0']!r}")
    for metric, m in f["metrics"].items():
        vals = {}
        if f["mode"] == "rows":
            # several side-by-side panels: [(name_col, value_col), ...]
            panels = m.get("panels") or [(f.get("name_col", 0), m["col"])]
            for nc, vc in panels:
                for r in rows:
                    if len(r) > max(nc, vc):
                        name, v = _label(r[nc]), _num(r[vc])
                        if name and v is not None and name not in vals:  # first table on the page wins
                            vals[name] = v
        elif f["mode"] == "blocks":  # a city-name row followed by one row per year: [year, v1, v2, ...]
            cur = None
            for r in rows:
                if not r:
                    continue
                lab = _label(r[0])
                if lab and all(_num(c) is None for c in r[1:]):
                    cur = lab
                elif cur and r[0].strip("'").split(".")[0] == str(f["year"]) and len(r) > m["col"]:
                    v = _num(r[m["col"]])
                    if v is not None and cur not in vals:
                        vals[cur] = v
        elif f["mode"] == "cols":
            hdr, data = rows[f["hdr"]], rows[m["row"]]
            for i, cell in enumerate(hdr):
                name = _label(cell)
                j = i + f["off"]
                if name and j < len(data) and _num(data[j]) is not None:
                    vals[name] = _num(data[j])
        sc = m.get("scale", f.get("scale", 1))
        out[metric] = {k: round(v * sc, 4) for k, v in vals.items()} if sc != 1 else vals
    return out


class ProvincialCityStats(Source):
    info = SourceInfo(
        id="prov_city_stats",
        title="各省统计年鉴 / 人口数据公报（地级市数据）",
        publisher="各省（自治区）统计局",
        homepage="https://www.stats.gov.cn/",
        license="各省统计局网站公开数据，引用请注明来源（相应省统计局）",
        description="各省统计局公开发布的统计年鉴分市表格及人口主要数据公报中的地级市常住人口、地区生产总值等。"
        "每个文件的原始网址与 sha256 见文件列表；各省覆盖情况见 docs/data_sources/stats.md。",
        used_for=["地级市常住人口", "地级市地区生产总值及三次产业"],
    )

    def fetch(self, force=False):
        for prov, cfg in CONFIG.items():
            for f in cfg["files"]:
                try:
                    self.download(f["url"], f["rel"], force=force, headers={"User-Agent": UA},
                                  expect_binary=f["rel"].endswith((".xls", ".zip")))
                except Exception as exc:  # one unreachable provincial site must not stop the rest
                    print(f"      ! {prov} {f['rel']}: {exc}")

    def process(self):
        out, files, problems = {}, [], []
        for prov, cfg in CONFIG.items():
            for f in cfg["files"]:
                p = self.raw_dir / f["rel"]
                if not p.exists():
                    problems.append(f"{f['rel']} missing")
                    continue
                try:
                    if f.get("member"):
                        mname, data = zip_member(p, f["member"])
                        src = xls_rows(data) if mname.endswith(".xls") else decode(data)
                    elif f["rel"].endswith(".xls"):
                        src = xls_rows(p)
                    else:
                        src = decode(p.read_bytes())
                    vals = extract(src, f)
                except Exception as exc:
                    problems.append(f"{f['rel']}: {exc}")
                    continue
                files.append(f["rel"])
                for metric, d in vals.items():
                    year = f["metrics"][metric].get("year", f["year"])
                    out.setdefault(str(prov), []).append({
                        "metric": metric, "year": year, "values": d, "file": f["rel"],
                        "table": f.get("table", ""), "publisher": cfg["publisher"], "title": cfg["title"],
                        "note": f["metrics"][metric].get("note", f.get("note", "")),
                    })
        for msg in problems:
            print("      !", msg)
        return {"vintage": "各省统计年鉴2025（2024年数据）等，见 stats.md", "_files": files, "provinces": out, "problems": problems}
