"""Official route facts for motorways and high-speed railways (shown instead of map-computed values).

* nhn_plan     – 《国家公路网规划》（国家发展改革委、交通运输部，发改基础〔2022〕1033号，2022年7月）附件 1
                 《国家高速公路网路线方案表》: every national expressway's 编号, 路线类别, 路线起讫点, 主要控制点.
                 The plan gives no per-route mileage (only network totals), so plan_km is null; it gives no
                 short names (京哈高速 …) either, so name is null except for the ring roads, whose 起讫点 column
                 *is* their name (辽中地区环线, 长沙市绕城高速 …).
* hsr_official – hand-curated facts (线路全长, 设计时速, 起终点, 开通日期) for the major HSR / 客专 / 城际 lines,
                 each taken from one downloaded page of an official publisher (中国国家铁路集团, 新华社, 人民日报/
                 人民网, 省级政府 …). process() re-reads every page and fails if a quoted evidence string is not
                 in it, so no figure can enter the map without its source text.

Station grades (特等站/一等站 …): 国铁集团 publishes no downloadable official grade list, so none is extracted.
"""
from __future__ import annotations

import hashlib
import re
import time

from ..core.source import Source, SourceInfo
from .poi_common import BROWSER_HEADERS, html_text

PLAN_PAGE = "https://www.ndrc.gov.cn/xxgk/zcfb/ghwb/202207/t20220712_1330358.html"
PLAN_PDF = "https://www.ndrc.gov.cn/xxgk/zcfb/ghwb/202207/P020220712348051707026.pdf"

SECTIONS = {1: "首都放射线", 2: "北南纵线", 3: "东西横线", 4: "地区环线", 5: "都市圈环线", 6: "城市绕城环线"}
_HEAD = re.compile(r"^(序 路线 路线|路线起讫点 主要控制点|号 类别 编号|— \d+ —|[一二三四五六]|附件 \d|国家高速公路网路线方案表)$")
_ROUTE = re.compile(r"^(?:\d+\s+)?(主线|联络线|并行线)\s+(G[0-9A-Z]+)\s+(\S+)(?:\s+(.+))?$")
_RING = re.compile(r"^\d+\s+(G\d+)\s+(\S+绕城高速)$")


def parse_plan_table(lines: list[str]) -> list[dict]:
    """Rows of 附件 1 from the PDF text lines. A row whose 主要控制点 cell wraps is printed as
    [prefix line(s)] + route line + [suffix line(s)]; a cell continues while its text ends with "、"."""
    out, buf, cur, section = [], [], None, None
    for ln in lines:
        if ln in "一二三四五六":
            section = "一二三四五六".index(ln) + 1
        if _HEAD.match(ln):
            continue
        m, r = _ROUTE.match(ln), _RING.match(ln)
        if m or r:
            if r:
                cur = {"ref": r.group(1), "kind": "城市绕城环线", "od": r.group(2), "ctl": "", "open": False}
            else:
                kind, ref, od, ctl = m.groups()
                cur = {"ref": ref, "kind": kind, "od": od, "ctl": "".join(buf) + (ctl or "")}
                cur["open"] = not ctl or cur["ctl"].endswith("、")
            cur["section"] = section
            buf = []
            out.append(cur)
        elif cur is not None and cur["open"]:
            cur["ctl"] += ln
            cur["open"] = ln.endswith("、")
        else:
            buf.append(ln)
    if buf:
        raise ValueError(f"unassigned lines in 国家高速公路网路线方案表: {buf}")
    return out


class NhnPlan(Source):
    info = SourceInfo(
        id="nhn_plan",
        title="《国家公路网规划》附件1 国家高速公路网路线方案表",
        publisher="国家发展改革委、交通运输部（发改基础〔2022〕1033号，2022年7月）",
        homepage=PLAN_PAGE,
        license="政府公开信息（国家发展改革委·规划文本），注明来源使用",
        description="规划期至2035年的国家高速公路网：7条首都放射线、11条北南纵线、18条东西横线、6条地区环线、"
                    "12条都市圈环线、30条城市绕城环线、31条并行线、163条联络线。逐条给出路线编号、类别、起讫点、"
                    "主要控制点；规划只给出全网规模（约16.2万公里），不列逐条里程。规划路线≠已建成路线。",
        used_for=["高速公路：官方编号、起讫点、主要控制点（off_from/off_to/off_via）"],
    )

    def fetch(self, force=False):
        self.download(PLAN_PAGE, "plan.html", force=force, headers=BROWSER_HEADERS)
        self.download(PLAN_PDF, "国家公路网规划.pdf", force=force, headers=BROWSER_HEADERS, expect_binary=True)

    def process(self):
        import pdfplumber
        lines, on = [], False
        with pdfplumber.open(self.raw_dir / "国家公路网规划.pdf") as pdf:
            for page in pdf.pages:
                for ln in (page.extract_text() or "").split("\n"):
                    ln = ln.strip()
                    if ln == "国家高速公路网路线方案表":
                        on = True
                    elif ln == "普通国道网路线方案表":
                        on = False
                    if on and ln:
                        lines.append(ln)
        rows = parse_plan_table(lines)
        out = []
        for r in rows:
            ring = r["kind"] == "城市绕城环线" or "环线" in r["od"]
            a, sep, b = r["od"].partition("－")
            out.append({
                "ref": r["ref"], "kind": r["kind"], "group": SECTIONS.get(r["section"]),
                "name": r["od"] if ring else None,  # the plan names only the ring roads
                "od": r["od"],
                "from": a if sep and not ring else None, "to": b if sep and not ring else None,
                "via": r["ctl"].split("、") if r["ctl"] else [],
                "plan_km": None,  # not listed per route in the plan
                "source_url": PLAN_PDF,
            })
        return {"vintage": "2022年7月印发（规划期至2035年）", "expressways": out,
                "_files": ["国家公路网规划.pdf", "plan.html"]}


# ---------------------------------------------------------------------------------------------------------------
# HSR: one record per official statement. osm = exact `name` values in web/data/poi/hsr_lines.geojson that the
# record describes (a whole line, or — with seg — one officially named section of it). Every figure must appear in
# the downloaded page: `ev` lists verbatim strings from the page (whitespace-insensitive) that state the figures.
#   km: 线路全长/正线全长 as published (float), speed: 设计时速 km/h (int, or "250/350" when the page gives
#   section speeds), opened: ISO date the page gives for the opening, frm/to: termini as published.
# ---------------------------------------------------------------------------------------------------------------
PUB = {"china-railway.com.cn": "中国国家铁路集团有限公司", "12306.cn": "中国国家铁路集团有限公司",
       "nra.gov.cn": "国家铁路局", "ndrc.gov.cn": "国家发展改革委", "www.gov.cn": "中国政府网",
       "xinhuanet.com": "新华网（新华社）", "news.cn": "新华网（新华社）", "people.com.cn": "人民网（人民日报社）",
       "people.cn": "人民网（人民日报社）"}

CR = "http://www.china-railway.com.cn/"
GCJJ = CR + "zyyw/tljs/gcjj/"  # 国铁集团《工程简介》
NEW2021 = CR + "xwzx/zhxw/202201/t20220101_119179.html"  # 国铁集团《年度回眸：2021年开通新线》
P_CR = "中国国家铁路集团有限公司"


def R(osm, name, url, ev, **kw):
    if isinstance(osm, str):
        osm = [osm]
    return {"osm": osm, "name": name, "url": url, "ev": ev, **kw}


HSR_RECORDS: list[dict] = [
    # ---- 国铁集团《工程简介》 -------------------------------------------------------------------------------------
    R("郑渝高速线", "郑渝高铁", GCJJ + "202303/t20230330_126930.html",
      ["郑州至重庆高速铁路（以下简称郑渝高铁）北起河南省郑州市，南至重庆市", "全长1068公里",
       "重庆北至万州北段于2016年11月28日开通，按上限标准时速250公里设计",
       "2022年6月20日，襄阳东至万州北段开通，按上限标准时速350公里设计", "郑渝高铁实现全线贯通运营"],
      km=1068, speed="250/350", frm="郑州", to="重庆", opened="2022-06-20", pub=P_CR,
      note="重庆北—万州北段按时速250公里设计，其余按350公里；2022-06-20 全线贯通"),
    R("京哈高速线", "京哈高铁", GCJJ + "201901/t20190123_92373.html",
      ["北京至哈尔滨高速铁路（简称京哈高铁）南起北京市朝阳区", "终至黑龙江省哈尔滨市，全长1240公里，设计时速350公里",
       "北京至承德段于2021年1月22日开通运营，至此京哈高铁实现全线贯通"],
      km=1240, speed=350, frm="北京", to="哈尔滨", opened="2021-01-22", pub=P_CR,
      note="国铁集团《年度回眸：2021年开通新线》称“全长1198公里的京哈高铁”，两份官方材料口径不同"),
    R("京哈高速线", "京哈高铁", NEW2021, ["京哈高铁京承段全长192公里设计时速350公里1月22日，北京至哈尔滨高速铁路北京至承德段开通运营"],
      seg="北京至承德段", km=192, speed=350, frm="北京", to="承德", opened="2021-01-22", pub=P_CR),
    R("济郑高速线", "济郑高铁", GCJJ + "202303/t20230330_126929.html",
      ["济郑高铁濮郑段全长195公里，按上限标准时速350公里设计", "濮阳至郑州段已于2022年6月20日如期建成"],
      seg="濮阳至郑州段", km=195, speed=350, frm="濮阳", to="郑州", opened="2022-06-20", pub=P_CR),
    R("杭台高速线", "杭绍台高铁", GCJJ + "202204/t20220407_121054.html",
      ["新建杭州至绍兴至台州高铁（简称杭绍台高铁）于2022年1月8日建成开通，线路全长267公里，设计时速350公里"],
      km=267, speed=350, frm="杭州", to="台州", opened="2022-01-08", pub=P_CR),
    R("京港高速线", "京港高铁", GCJJ + "201901/t20190123_92374.html",
      ["京港高速铁路商丘至合肥段（以下简称京港高铁商合段）北起河南省商丘市", "线路全长378公里，设计时速350公里",
       "2019年12月1日京港高铁商合段开通运营"],
      seg="商丘至合肥段", km=378, speed=350, frm="商丘", to="合肥", opened="2019-12-01", pub=P_CR),
    R("京港高速线", "京港高铁", GCJJ + "201901/t20190123_92375.html",
      ["线路全长418公里，设计时速350公里", "2019年12月26日京港高铁昌赣段开通运营"],
      seg="南昌至赣州段", km=418, speed=350, frm="南昌", to="赣州", opened="2019-12-26", pub=P_CR),
    R("京港高速线", "京港高铁", GCJJ + "202101/t20210104_111523.html",
      ["京港高铁赣深段北起江西省赣州市，南至广东省深圳市", "线路全长434公里，设计时速350公里",
       "2021年12月10日京港高铁赣深段开通运营"],
      seg="赣州至深圳段", km=434, speed=350, frm="赣州", to="深圳", opened="2021-12-10", pub=P_CR),
    R("京港高速线", "京港高铁", GCJJ + "202101/t20210104_111522.html",
      ["京港高铁安庆至九江段（以下简称京港高铁安九段）自安庆西站引出", "终至江西省九江市庐山站，线路全长176公里，设计时速350公里",
       "2021年12月30日京港高铁安九段开通运营"],
      seg="安庆至九江段", km=176, speed=350, frm="安庆", to="九江", opened="2021-12-30", pub=P_CR),
    R("沈佳高速线", "沈佳高铁", GCJJ + "202101/t20210104_111520.html",
      ["线路南起牡丹江市", "终至佳木斯市，全长372公里，设计时速250公里", "2021年12月6日沈佳高铁牡佳段开通运营"],
      seg="牡丹江至佳木斯段", km=372, speed=250, frm="牡丹江", to="佳木斯", opened="2021-12-06", pub=P_CR),
    R("沈佳高速线", "沈佳高铁", GCJJ + "202101/t20210104_111521.html",
      ["正线全长99公里，设计时速250公里", "2021年12月24日沈佳高铁白敦段开通运营"],
      seg="长白山至敦化段", km=99, speed=250, frm="长白山", to="敦化", opened="2021-12-24", pub=P_CR),
    R("京包客专线", "张呼高铁", GCJJ + "201901/t20190123_92377.html",
      ["张家口至呼和浩特高速铁路（简称张呼高铁）东起河北省张家口市", "终至呼和浩特市。线路全长287公里，设计时速250公里",
       "2019年12月30日张呼高铁张家口至乌兰察布段于开通运营，标志着北京至呼和浩特高铁全线贯通"],
      seg="张家口至呼和浩特（张呼高铁）", km=287, speed=250, frm="张家口", to="呼和浩特", opened="2019-12-30", pub=P_CR),
    R("徐盐客专线", "徐盐高铁", GCJJ + "201901/t20190123_92378.html",
      ["徐州至盐城高速铁路（简称徐盐高铁）西起京沪高铁徐州东站，向东经宿迁、淮安，终至盐城市，线路全长313公里，设计时速250公里",
       "徐盐高铁已于2019年12月16日开通运营"],
      km=313, speed=250, frm="徐州", to="盐城", opened="2019-12-16", pub=P_CR),
    R("连镇客专线", "连镇高铁", GCJJ + "202303/t20230331_126943.html",
      ["设计时速250公里，董集至淮安段新建线路105公里", "连镇高铁连淮段已于2019年12月16日开通运营"],
      seg="连云港至淮安段", speed=250, frm="连云港", to="淮安", opened="2019-12-16", pub=P_CR),
    R("渝厦高速线", "渝厦高铁", GCJJ + "201812/t20181228_92047.html",
      ["重庆至厦门高速铁路益阳至长沙段（简称渝厦高铁益长段）", "线路全长63公里", "按上限标准时速350公里设计",
       "渝厦高铁益长段于2022年9月6日开通运营"],
      seg="益阳至长沙段", km=63, speed=350, frm="益阳", to="长沙", opened="2022-09-06", pub=P_CR),
    # ---- 国铁集团《年度回眸：2021年开通新线》 -------------------------------------------------------------------------
    R("徐连高速线", "徐连高铁", NEW2021, ["2021年开通新线", "徐连高铁全长185公里设计时速350公里2月8日，徐州至连云港高速铁路开通运营"],
      km=185, speed=350, frm="徐州", to="连云港", opened="2021-02-08", pub=P_CR),
    R("绵泸高速线", "绵泸高铁", NEW2021, ["2021年开通新线", "绵泸高铁内自泸段全长128公里设计时速250公里6月28日，绵泸高铁内自泸段开通运营"],
      seg="内江至自贡至泸州段", km=128, speed=250, frm="内江", to="泸州", opened="2021-06-28", pub=P_CR),
    R("朝凌高速线", "朝凌高铁", NEW2021, ["2021年开通新线", "朝凌高铁全长107公里设计时速350公里8月3日，辽宁朝阳至凌海南高速铁路开通运营"],
      km=107, speed=350, frm="朝阳", to="凌海", opened="2021-08-03", pub=P_CR),
    R("张吉怀高速线", "张吉怀高铁", NEW2021,
      ["2021年开通新线", "张吉怀高铁全长245公里设计时速350公里12月6日，张家界至吉首至怀化高速铁路开通运营"],
      km=245, speed=350, frm="张家界", to="怀化", opened="2021-12-06", pub=P_CR),
    R("日兰高速线", "日兰高铁", NEW2021,
      ["2021年开通新线", "日兰高铁曲庄段全长199公里设计时速350公里12月26日，日照至兰考高速铁路曲阜至庄寨段开通运营"],
      seg="曲阜至庄寨段", km=199, speed=350, frm="曲阜", to="庄寨", opened="2021-12-26", pub=P_CR),
    R("中老昆万线", "中老铁路", NEW2021, ["2021年开通新线", "中老铁路全长1035公里设计时速160公里12月3日，连接昆明和万象"],
      km=1035, speed=160, frm="昆明", to="万象", opened="2021-12-03", pub=P_CR),
    # ---- 国铁集团新闻 / 人民网（人民日报社） ----------------------------------------------------------------------------
    R("京沪高铁", "京沪高铁", CR + "xwzx/ywsl/202001/t20200116_98746.html", ["京沪高铁全长1318公里，于2011年6月30日开通运营"],
      km=1318, opened="2011-06-30", pub=P_CR),
    R("京广高速线", "京广高铁", "http://finance.people.com.cn/n1/2022/0513/c1004-32421151.html",
      ["京广高铁按时速300至350公里标准建设", "2012年12月26日全线贯通以来", "线路全长2298公里"],
      km=2298, speed="300/350", opened="2012-12-26", note="按时速300至350公里标准建设"),
    R("兰新客专线", "兰新高铁", "http://qh.people.com.cn/n2/2024/1117/c182775-41044793.html",
      ["兰新高铁全长1786公里，东起甘肃兰州，经青海西宁，终至新疆乌鲁木齐"], km=1786, frm="兰州", to="乌鲁木齐"),
    R("沪昆高速线", "沪昆高铁", "http://sh.people.com.cn/n2/2025/0716/c134768-41293196.html",
      ["2016年12月28日，上海至昆明高速铁路贵阳至昆明段开通运营", "沪昆高铁全线贯通", "全长2252公里"],
      km=2252, frm="上海", to="昆明", opened="2016-12-28"),
    R("西成客专线", "西成高铁", "http://sn.people.com.cn/n2/2024/1029/c186331-41023397.html",
      ["2017年12月", "西成高铁建成通车", "北起西安，南至成都，西成高铁全长658公里，设计时速250公里"],
      km=658, speed=250, frm="西安", to="成都", opened="2017-12"),
    R("包银高速线", "包银高铁", "http://finance.people.com.cn/n1/2025/1223/c1004-40630448.html",
      ["包银高铁全长519公里，起自内蒙古包头", "终至银川"], km=519, frm="包头", to="银川"),
    R("日兰高速线", "日兰高铁", "http://sd.people.com.cn/n2/2021/1203/c166192-35034130.html",
      ["日兰高铁全长494公里，东起山东省日照市，西至河南省兰考县"], km=494, frm="日照", to="兰考"),
    R("长珲城际线", "长珲城际铁路", "http://finance.people.com.cn/n1/2025/0921/c1004-40568471.html",
      ["长珲城际铁路全长471公里"], km=471),
    R("贵南高速线", "贵南高铁", "http://gx.people.com.cn/n2/2024/0316/c179430-40777727.html",
      ["贵南高铁全长482公里，是贵州、广西之间首条设计时速350公里的铁路"], km=482, speed=350),
    R("银兰高速线", "银兰高铁", "http://nx.people.com.cn/n2/2025/1230/c192482-41458344.html",
      ["银兰高铁全长约474公里，设计时速250公里"], km=474, speed=250, note="原文为“全长约474公里”"),
    R("济郑高速线", "济郑高铁", "http://sd.people.com.cn/n2/2023/1221/c386909-40687160.html",
      ["济郑高铁全长407公里，始于郑州东站，止于济南西站"], km=407, frm="郑州", to="济南"),
    R("广湛高速线", "广湛高铁", "http://finance.people.com.cn/n1/2025/1223/c1004-40630057.html",
      ["广湛高铁全长401公里，设计时速350公里，自广州站引出", "终至湛江北站"], km=401, speed=350, frm="广州", to="湛江"),
    R("哈伊高速线", "哈伊高铁", "http://finance.people.com.cn/n1/2026/0928/c1004-40806750.html",
      ["哈伊高铁全长318公里，设计时速250公里"], km=318, speed=250),
    R("京包客专线", "京张高铁", "http://he.people.com.cn/n2/2024/1104/c192235-41029998.html",
      ["京张高铁全长174公里，从北京北站引出", "最高设计时速350公里"],
      seg="北京至张家口（京张高铁）", km=174, speed=350, frm="北京", to="张家口"),
    R("成渝高速线", "成渝高铁", "http://cq.people.com.cn/n2/2025/0630/c367697-41275599.html", ["1.成渝高铁，全长308公里"], km=308),
    R("武西高速线", "西十高铁", "http://hb.people.com.cn/n2/2026/0128/c192237-41485976.html",
      ["西十高铁全长255.7公里、设计时速350公里"], seg="西安至十堰（西十高铁）", km=255.7, speed=350, frm="西安", to="十堰"),
    R("沈佳高速线", "沈白高铁", "http://cpc.people.com.cn/n1/2025/1106/c64387-40597910.html",
      ["沈佳高铁沈阳至长白山段，简称沈白高铁，全长约430公里", "9月28日，沈白高铁开通运营"],
      seg="沈阳至长白山段", km=430, frm="沈阳", to="长白山", opened="2025-09-28", note="原文“全长约430公里”；开通日期年份据报道日期（2025-11-06）"),
    R("杭温高速线", "杭温高铁", CR + "xwzx/mtjj/xhs/xinhuanet/202409/t20240909_137813.html",
      ["杭温高铁自杭州市桐庐东站引出", "引入温州北站", "正线全长276公里，设计时速350公里"],
      km=276, speed=350, frm="桐庐东", to="温州北", pub="新华每日电讯（新华社），国铁集团网站转载",
      note="人民网2023-06-10报道称“杭温高铁全长331公里”，口径不同；此处取正线全长"),
    R("渝万高速线", "渝万高铁", "http://cq.people.com.cn/n2/2026/1116/c367698-41751757.html", ["渝万高铁全长约254公里"],
      km=254, note="原文“全长约254公里”"),
    R("潍烟高速线", "潍烟高铁", "http://cpc.people.com.cn/n1/2024/1231/c64387-40392786.html", ["潍烟高铁全长237公里"], km=237),
    R("成宜高速线", "成宜高铁", "http://finance.people.com.cn/n1/2023/0714/c1004-40035774.html",
      ["成宜高铁全长约260公里，设计时速350公里"], km=260, speed=350, note="建设期报道，原文“全长约260公里”"),
    R("沪宁沿江高速线", "沪宁沿江高铁", CR + "xwzx/mtjj/workercn/202309/t20230928_130518.html",
      ["沪宁沿江高铁正线长278.5公里，西起南京枢纽", "东出苏州太仓"], km=278.5, frm="南京", to="太仓",
      pub="工人日报（引江苏省交通运输厅），国铁集团网站转载"),
    R("沪宁沿江高速线", "沪宁沿江高铁", CR + "xwzx/zhxw/202311/t20231101_131182.html", ["沪宁沿江高铁于9月28日开通运营"],
      opened="2023-09-28", pub=P_CR, note="开通日期年份据报道日期（2023-11-01）"),
    R("成贵客专线", "成贵高铁", "http://pic.people.com.cn/n1/2024/1217/c1016-40383687.html",
      ["成贵高铁线路全长648公里，设计时速250公里"], km=648, speed=250),
    R("杭昌高速线", "杭昌高铁", "http://finance.people.com.cn/n1/2023/1228/c1004-40148072.html",
      ["杭昌高铁线路全长560公里"], km=560),
    R("杭昌高速线", "杭昌高铁", "http://finance.people.com.cn/n1/2023/1228/c1004-40148072.html",
      ["本次建成通车的杭昌高铁黄昌段线路全长288公里，设计时速350公里"], seg="黄山至南昌段", km=288, speed=350,
      frm="黄山", to="南昌"),
    R("银西高速线", "银西高铁", "http://nx.people.com.cn/n2/2022/0606/c192482-35302116.html",
      ["2020年12月26日，宁夏人盼了许久的银西高铁开通运营"], opened="2020-12-26"),
    R("衡柳线", "衡柳铁路", "http://finance.people.com.cn/n1/2023/1216/c1004-40140135.html",
      ["2013年12月28日，随着衡柳铁路开通运营"], opened="2013-12-28"),
    R("合杭高速线", "商合杭高铁", "http://zj.people.com.cn/n2/2021/1115/c186327-35005281.html",
      ["2020年6月28日，商合杭高铁合湖段开通运营，商合杭高铁全线贯通"], seg="合肥至湖州段（商合杭高铁合湖段）",
      frm="合肥", to="湖州", opened="2020-06-28"),
    R("青盐线", "青盐铁路", "http://js.people.com.cn/n2/2024/0910/c360301-40971576.html",
      ["2018年12月26日，青盐铁路开通运营"], opened="2018-12-26"),
    R("渝贵线", "渝贵铁路", "http://gz.people.com.cn/n2/2022/0126/c388766-35113772.html",
      ["2018年1月25日，全长347公里、连接重庆和贵州两省（市）的渝贵铁路开通运营"], km=347, opened="2018-01-25"),
    R("沪宁城际线", "沪宁城际铁路", "http://sh.people.com.cn/n2/2022/1025/c176737-40169262.html",
      ["2010年7月1日，沪宁城际铁路开通运营"], opened="2010-07-01"),
    R("成渝高速线", "成渝高铁", "http://cq.people.com.cn/n2/2022/0704/c367698-40022470.html",
      ["2015年12月26日，成渝高铁开通运营"], opened="2015-12-26"),
    R("川青线", "川青铁路", "http://sc.people.com.cn/n2/2023/1126/c345167-40654801.html",
      ["川青铁路正线全长约836公里，设计时速200公里"], km=836, speed=200, note="原文“正线全长约836公里”；分段建设"),
    # ---- media reports reposted on the 国铁集团 website (publisher = the newspaper) -----------------------------------
    R("合福高速线", "合福高铁", CR + "xwzx/mtjj/xhs/xinhuanet/202506/t20250630_146441.html",
      ["境内第一条设计时速300公里的高铁——合福高铁"], speed=300, pub="新华每日电讯（新华社），国铁集团网站转载"),
    R("合福高速线", "合福高铁", "http://jx.people.com.cn/n2/2025/0628/c186330-41274426.html",
      ["2015年6月28日", "合福高铁开通运营"], opened="2015-06-28"),
    R("贵南高速线", "贵南高铁", CR + "xwzx/mtjj/kjrb/202308/t20230831_129954.html",
      ["南宁至荔波段将于8月31日开通运营", "届时，贵南高铁将实现全线开通运营", "线路全长482公里"],
      km=482, opened="2023-08-31", pub="科技日报（引国铁集团），国铁集团网站转载"),
    R("广湛高速线", "广湛高铁", CR + "xwzx/mtjj/workercn/202512/t20251223_150959.html",
      ["记者从中国国家铁路集团有限公司获悉，12月22日，广湛高铁正式开通运营", "线路全长401公里，设计时速350公里"],
      km=401, speed=350, opened="2025-12-22", pub="工人日报（引国铁集团），国铁集团网站转载",
      note="开通日期年份据报道日期（2025-12-23）"),
    R("郑阜高速线", "郑阜高铁", CR + "xwzx/mtjj/rmrb/rmrb_pc/202006/t20200602_105067.html",
      ["郑阜高铁线路长276公里，自郑州南站引出",
       "终到安徽省阜阳市"],
      km=276, frm="郑州", to="阜阳", pub="人民日报客户端，国铁集团网站转载"),
    R("郑阜高速线", "郑阜高铁", "http://ah.people.com.cn/n2/2023/1204/c358428-40664123.html",
      ["2019年12月1日，京港高铁商合段、郑阜高铁开通运营"], opened="2019-12-01"),
    R("郑阜高速线", "郑阜高铁", CR + "xwzx/mtjj/xhs/xinhuanet/201912/t20191202_97748.html",
      ["京港高铁商合段、郑阜高铁设计时速350公里"], speed=350, pub="新华每日电讯（新华社），国铁集团网站转载"),
    R("合新高速线", "合新高铁", CR + "xwzx/mtjj/workercn/202407/t20240716_137067.html",
      ["合新高铁起自安徽省合肥市", "终至新沂市，线路全长约324公里，设计时速350公里"],
      km=324, speed=350, frm="合肥", to="新沂", pub="工人日报，国铁集团网站转载", note="建设期报道，原文“全长约324公里”"),
    R("徐连高速线", "徐连高铁", CR + "xwzx/mtjj/workercn/202102/t20210209_112749.html",
      ["徐连高铁西起江苏省徐州市，东至连云港市，全长185公里，设计时速350公里"],
      km=185, speed=350, frm="徐州", to="连云港", pub="工人日报，国铁集团网站转载"),
    R("沪苏湖高速线", "沪苏湖高铁", CR + "xwzx/mtjj/jjrb/jjrb/202412/t20241227_140154.html",
      ["本报上海12月26日讯", "标志着沪苏湖高铁正式开通运营",
       "沪苏湖高铁自上海虹桥站引出，途经江苏省苏州市，终至浙江省湖州市湖州站，线路全长164公里，设计时速350公里"],
      km=164, speed=350, frm="上海", to="湖州", opened="2024-12-26", pub="经济日报，国铁集团网站转载"),
    R("盐通高速线", "盐通高铁", CR + "xwzx/mtjj/jjrb/jjrb/202012/t20201230_111382.html",
      ["盐通高铁今日正式开通运营", "北起盐城市", "终至南通市，线路全长158公里，设计时速350公里"],
      km=158, speed=350, frm="盐城", to="南通", opened="2020-12-30", pub="经济日报，国铁集团网站转载",
      note="原文“今日正式开通运营”（报道日期2020-12-30）"),
    R("沪苏通线", "沪苏通铁路", CR + "xwzx/rdzt/tlky/bddt/202007/t20200702_106310.html",
      ["7月1日拍摄的沪苏通长江公铁大桥", "沪苏通铁路也于当日开通运营"], opened="2020-07-01",
      pub="新华每日电讯（新华社），国铁集团网站转载"),
    R("巴南高速线", "巴南高铁", CR + "xwzx/mtjj/gmrb/gmrb/202406/t20240628_136840.html",
      ["巴南高铁线路起自巴中东站，向西经巴中市、南充市，接入南充北站，线路全长149公里，设计时速250公里"],
      km=149, speed=250, frm="巴中", to="南充", pub="光明日报，国铁集团网站转载"),
    R("襄荆高速线", "襄荆高铁", CR + "xwzx/mtjj/xhs/xinhuanet/202509/t20250929_148849.html",
      ["9月28日11时30分", "襄荆高铁正式开通运营", "北起襄阳，南抵荆门，途经宜城市，线路全长116公里，设计时速为350公里"],
      km=116, speed=350, frm="襄阳", to="荆门", opened="2025-09-28", pub="新华每日电讯（新华社），国铁集团网站转载",
      note="开通日期年份据报道日期（2025-09-29）"),
    R("兰渝线", "兰渝铁路", "http://cq.people.com.cn/n2/2023/1017/c365402-40606456.html", ["兰渝铁路全长886公里"], km=886),
]


def _slug(url: str) -> str:
    return "pages/" + hashlib.sha1(url.encode()).hexdigest()[:12] + ".html"


def _publisher(url: str, given: str | None) -> str:
    if given:
        return given
    host = re.sub(r"^https?://", "", url).split("/")[0]
    for k, v in PUB.items():
        if host == k or host.endswith("." + k) or host.endswith(k):
            return v
    return host


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s)


def _decode(b: bytes) -> str:
    m = re.search(rb'charset=["\']?([\w-]+)', b[:4000], re.I)
    enc = (m.group(1).decode() if m else "utf-8").lower()
    if enc in ("gb2312", "gbk"):
        enc = "gb18030"
    try:
        return b.decode(enc)
    except (LookupError, UnicodeDecodeError):
        return b.decode("utf-8", errors="replace")


class HsrOfficial(Source):
    info = SourceInfo(
        id="hsr_official",
        title="高速铁路线路官方信息（线路全长、设计时速、起终点、开通日期）",
        publisher="中国国家铁路集团有限公司、新华社、人民日报社等（逐条记录发布者）",
        homepage="http://www.china-railway.com.cn/",
        license="政府/中央媒体公开发布信息，注明来源使用",
        description="主要高铁/客专/城际线路的官方数据，逐条摘自国铁集团新闻、新华社或人民日报（人民网）开通报道"
                    "所下载的网页；每条记录保存原文证据句，处理时校验。线路与 OSM 线名（hsr_lines 的 name）手工对应。"
                    "未在官方页面中找到的线路不赋值（留空）。",
        used_for=["高铁线路：官方全长、设计时速、起终点、开通日期（off_*）"],
    )

    def fetch(self, force=False):
        for url in dict.fromkeys(r["url"] for r in HSR_RECORDS):
            if force or not (self.raw_dir / _slug(url)).exists():
                time.sleep(1.1)  # be polite: ≥1 s between requests
            self.download(url, _slug(url), force=force, headers=BROWSER_HEADERS)

    def process(self):
        out, files, bad = [], set(), []
        texts: dict[str, str] = {}
        for r in HSR_RECORDS:
            rel = _slug(r["url"])
            if rel not in texts:
                texts[rel] = _norm(html_text(_decode((self.raw_dir / rel).read_bytes())))
            t = texts[rel]
            missing = [e for e in r["ev"] if _norm(e) not in t]
            if missing:
                bad.append((r["name"], r["url"], missing))
                continue
            files.add(rel)
            out.append({"osm_names": r["osm"], "official_name": r["name"], "segment": r.get("seg"),
                        "length_km": r.get("km"), "speed": r.get("speed"), "from": r.get("frm"), "to": r.get("to"),
                        "opened": r.get("opened"), "source_url": r["url"], "publisher": _publisher(r["url"], r.get("pub")),
                        "note": r.get("note"), "evidence": r["ev"]})
        if bad:
            raise ValueError("hsr_official: evidence not found in page: " + "; ".join(f"{n} {u} {m}" for n, u, m in bad))
        return {"vintage": "各线开通报道（见 source_url）", "hsr": out, "station_grades": [],
                "station_grades_note": "国铁集团未公开发布可下载的车站等级（特等站/一等站…）名录，未提取。",
                "_files": sorted(files)}
