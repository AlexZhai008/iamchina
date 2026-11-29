"""国家统计局「国家数据」分省年度数据 (31 mainland provinces) + national annual totals.

Values come straight from the portal's JSON API (see _nbs_portal). One esData response per
table, all 31 provinces, years 2014..latest. National totals (page 3, 全国) are fetched too:
they are only used by pipeline/checks/stats.py to compare against the provincial sum, and
for the 人民币对港元 average exchange rate used to convert Hong Kong GDP.
"""
from __future__ import annotations

from ..core.source import Source, SourceInfo
from . import _nbs_portal as nbs

Y0, Y1 = 2014, 2025

# key -> (page, catalog id, [indicator display-name prefixes])
TABLES = {
    "gdp": ("6", "6f8fbd415cbc40ffa7ecb7fd917f2598",
            ["地区生产总值 (亿元)", "第一产业增加值", "第二产业增加值", "第三产业增加值", "人均地区生产总值"]),
    "gdp_index": ("6", "05cf8a895d3e41658f4dbc56fdfabf9b", ["地区生产总值指数"]),
    "pop": ("6", "755d5f6efbcf41a6a411ad819aa93c17", ["年末常住人口", "城镇人口"]),
    "vital": ("6", "05d3864c379f469292a08f7061e59562", ["人口出生率", "人口死亡率", "人口自然增长率"]),
    "age": ("6", "5a4602c60d764cc6adc7d88d9b512efc", ["人口数 (人口抽样调查)", "65岁及以上人口数"]),
    "edu": ("6", "3909d60111c344a0b0059dd49b066b1f", ["6岁及6岁以上人口数", "6岁及6岁以上大专及以上人口数"]),
    "income": ("6", "5c072e1073514e448de4132760308fcf", ["全体居民人均可支配收入"]),
    "retail": ("6", "77cb81a53dd9438ab00f6b4f27196ad9", ["社会消费品零售总额"]),
    "fiscal": ("6", "bcd3d7159957431b8f3f5b7d10bdeceb", ["地方财政一般公共预算收入"]),
    "nat_gdp": ("3", "f7fd25aaad184414875632cf2327da60", ["国内生产总值", "人均国内生产总值"]),
    "nat_pop": ("3", "6331ad868e8b4f55b8e9b6e765609ce1", ["年末总人口", "城镇人口"]),
    "fx": ("3", "844094d7c9b842f8b84b2e7aebbaf97d", ["人民币对港元汇率"]),
}

# (table, indicator prefix) -> output key
KEYS = {
    ("gdp", "地区生产总值 (亿元)"): "gdp", ("gdp", "第一产业增加值"): "gdp_1st", ("gdp", "第二产业增加值"): "gdp_2nd",
    ("gdp", "第三产业增加值"): "gdp_3rd", ("gdp", "人均地区生产总值"): "gdp_pc",
    ("gdp_index", "地区生产总值指数"): "gdp_index",
    ("pop", "年末常住人口"): "pop", ("pop", "城镇人口"): "pop_urban",
    ("vital", "人口出生率"): "birth_rate", ("vital", "人口死亡率"): "death_rate", ("vital", "人口自然增长率"): "natural_growth",
    ("age", "人口数 (人口抽样调查)"): "sample_pop", ("age", "65岁及以上人口数"): "sample_65",
    ("edu", "6岁及6岁以上人口数"): "sample_6plus", ("edu", "6岁及6岁以上大专及以上人口数"): "sample_college",
    ("income", "全体居民人均可支配收入"): "income_pc", ("retail", "社会消费品零售总额"): "retail",
    ("fiscal", "地方财政一般公共预算收入"): "fiscal_rev",
    ("nat_gdp", "国内生产总值"): "gdp", ("nat_gdp", "人均国内生产总值"): "gdp_pc",
    ("nat_pop", "年末总人口"): "pop", ("nat_pop", "城镇人口"): "pop_urban",
    ("fx", "人民币对港元汇率"): "cny_per_100hkd",
}


class NbsProvinceAnnual(Source):
    info = SourceInfo(
        id="nbs_fsnd",
        title="国家数据·分省年度数据（及全国年度数据）",
        publisher="国家统计局",
        homepage="https://data.stats.gov.cn/dg/website/page.html#/pc/national/fsYearData",
        license="国家统计局网站公开数据，引用请注明来源（国家统计局）",
        description="国家统计局数据发布库（2025 年新版“国家数据”）分省年度数据：地区生产总值及三次产业、"
        "地区生产总值指数、年末常住人口与城镇人口、出生率/死亡率/自然增长率、人口抽样调查样本（年龄、受教育程度）、"
        "居民人均可支配收入、社会消费品零售总额、地方一般公共预算收入；另取全国年度 GDP/人口用于校验，"
        "以及人民币对港元年平均汇率（用于换算香港 GDP）。数据经门户 JSON 接口按表下载并原样存档。",
        used_for=["省级 GDP/三次产业/人均GDP/增速", "常住人口/城镇化率", "出生率/死亡率/自然增长率",
                  "65岁及以上占比", "每10万人大学文化程度人数", "居民人均可支配收入", "社会消费品零售总额",
                  "一般公共预算收入", "省级时间序列"],
    )

    def fetch(self, force=False):
        for key, (page, cid, prefixes) in TABLES.items():
            inds = nbs.indicators(self.id, cid, f"{key}.indicators.json", force=force)
            das = nbs.PROVINCE_DAS if page == "6" else [("000000000000", "全国")]
            # showType 3 answers only the first indicator of a request -> one request per indicator
            for n, p in enumerate(prefixes):
                nbs.es_data(self.id, f"{key}.{n}.json", page=page, cid=cid, indicator_ids=[nbs.pick(inds, p)["_id"]],
                            das=das, years=(Y0, Y1), force=force)

    def process(self):
        prov: dict[str, dict] = {}
        nat: dict[str, dict] = {}
        files = []
        for key, (page, cid, prefixes) in TABLES.items():
            files.append(f"{key}.indicators.json")
            inds = nbs.indicators(self.id, cid, f"{key}.indicators.json")
            id2key = {nbs.pick(inds, p)["_id"]: KEYS[(key, p)] for p in prefixes}
            rows = []
            for n in range(len(prefixes)):
                files.append(f"{key}.{n}.json")
                rows += nbs.parse_values(self.raw_dir / f"{key}.{n}.json")
            for r in rows:
                k = id2key.get(r["ind_id"])
                if k is None:
                    continue
                if page == "6":
                    code = str(r["area_code"])[:6]
                    prov.setdefault(code, {}).setdefault(k, {})[r["year"]] = r["value"]
                else:
                    nat.setdefault(k, {})[r["year"]] = r["value"]
        latest = max(y for d in prov.values() for s in d.values() for y in s)
        return {"vintage": f"国家数据 分省年度数据 {Y0}–{latest}（检索于数据发布库）", "_files": files,
                "provinces": prov, "national": nat}
