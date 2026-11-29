"""国家统计局「国家数据」主要城市年度数据 (36 cities: 4 municipalities, provincial capitals,
计划单列市). Used for prefecture-level GDP, 三次产业, 社会消费品零售总额, 一般公共预算收入.

Note: the portal's population indicator for these cities is 年末户籍人口 (household-registered),
not 常住人口, so it is NOT used for the `pop` metric.
"""
from __future__ import annotations

from ..core.source import Source, SourceInfo
from . import _nbs_portal as nbs

Y0, Y1 = 2014, 2025
CITY_DAS = [
    ("110000000000", "北京"), ("120000000000", "天津"), ("130100000000", "石家庄"), ("140100000000", "太原"),
    ("150100000000", "呼和浩特"), ("210100000000", "沈阳"), ("210200000000", "大连"), ("220100000000", "长春"),
    ("230100000000", "哈尔滨"), ("310000000000", "上海"), ("320100000000", "南京"), ("330100000000", "杭州"),
    ("330200000000", "宁波"), ("340100000000", "合肥"), ("350100000000", "福州"), ("350200000000", "厦门"),
    ("360100000000", "南昌"), ("370100000000", "济南"), ("370200000000", "青岛"), ("410100000000", "郑州"),
    ("420100000000", "武汉"), ("430100000000", "长沙"), ("440100000000", "广州"), ("440300000000", "深圳"),
    ("450100000000", "南宁"), ("460100000000", "海口"), ("500000000000", "重庆"), ("510100000000", "成都"),
    ("520100000000", "贵阳"), ("530100000000", "昆明"), ("540100000000", "拉萨"), ("610100000000", "西安"),
    ("620100000000", "兰州"), ("630100000000", "西宁"), ("640100000000", "银川"), ("650100000000", "乌鲁木齐"),
]
TABLES = {  # key -> (catalog id, indicator prefix)
    "gdp": ("75a85abe58c749e0ad1d85be343e9056", "地区生产总值 (当年价格)"),
    "gdp_1st": ("75a85abe58c749e0ad1d85be343e9056", "第一产业增加值"),
    "gdp_2nd": ("75a85abe58c749e0ad1d85be343e9056", "第二产业增加值"),
    "gdp_3rd": ("75a85abe58c749e0ad1d85be343e9056", "第三产业增加值"),
    "fiscal_rev": ("682afd3512d0423b8865b2534fd5aff6", "地方一般公共预算收入"),
    "retail": ("e4703d312cd44d498c168a10d2337f4a", "社会消费品零售总额"),
}


class NbsMainCities(Source):
    info = SourceInfo(
        id="nbs_main_cities",
        title="国家数据·主要城市年度数据",
        publisher="国家统计局",
        homepage="https://data.stats.gov.cn/dg/website/page.html#/pc/national/mainYearData",
        license="国家统计局网站公开数据，引用请注明来源（国家统计局）",
        description="36 个主要城市（直辖市、省会城市、计划单列市）的地区生产总值及三次产业增加值、"
        "地方一般公共预算收入、社会消费品零售总额（全市口径）。",
        used_for=["地级市 GDP/三次产业（36 个主要城市）", "地级市一般公共预算收入、社会消费品零售总额"],
    )

    def fetch(self, force=False):
        for key, (cid, prefix) in TABLES.items():
            lst = nbs.indicators(self.id, cid, f"{cid}.indicators.json", force=force)
            nbs.es_data(self.id, f"{key}.json", page="8", cid=cid, indicator_ids=[nbs.pick(lst, prefix)["_id"]],
                        das=CITY_DAS, years=(Y0, Y1), force=force)

    def process(self):
        out, files = {}, set()
        for key, (cid, prefix) in TABLES.items():
            files |= {f"{cid}.indicators.json", f"{key}.json"}
            for r in nbs.parse_values(self.raw_dir / f"{key}.json"):
                code = str(r["area_code"])[:6]
                out.setdefault(code, {"name": r["area"]}).setdefault(key, {})[r["year"]] = r["value"]
        return {"vintage": f"国家数据 主要城市年度数据 {Y0}–{Y1}", "_files": sorted(files), "cities": out}
