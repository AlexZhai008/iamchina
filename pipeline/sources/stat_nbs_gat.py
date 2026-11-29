"""国家统计局「国家数据」香港特别行政区 / 澳门特别行政区 / 台湾省 年度数据.

NBS republishes the main annual indicators of 香港 (from C&SD), 澳门 (from DSEC) and 台湾省
on its data portal. Values are kept in their native units here; currency conversion (HK GDP
→ 人民币) is done in pipeline/build/stats_build.py with the NBS 人民币对港元年平均汇率.
"""
from __future__ import annotations

from ..core.source import Source, SourceInfo
from . import _nbs_portal as nbs

Y0, Y1 = 2014, 2025

# region adcode -> (page, region code, {key: (catalog id, indicator display-name prefix)})
REGIONS = {
    "810000": ("31", "810000000000", "中国香港", {
        "area": ("643906342c854198801994676ec9c01c", "香港陆地面积"),
        "pop": ("6a8dc095ce1147dabff984a63ef6daef", "年中人口"),
        "birth_rate": ("6a8dc095ce1147dabff984a63ef6daef", "粗出生率"),
        "death_rate": ("6a8dc095ce1147dabff984a63ef6daef", "粗死亡率"),
        "gdp_hkd": ("2bb9dce5b6bb49388280867ac0c11e29", "按当年价格计算的本地生产总值"),
        "gdp_pc_hkd": ("2bb9dce5b6bb49388280867ac0c11e29", "按当年价格计算的人均本地生产总值"),
        "gdp_growth": ("2bb9dce5b6bb49388280867ac0c11e29", "按环比物量计算的本地生产总值实际增长率"),
    }),
    "820000": ("32", "820000000000", "中国澳门", {
        "area": ("b30d18a97591404a98fe4fe69dd55f32", "陆地总面积"),
        "pop": ("7c27755d075941fe9bb19c2df032311d", "年中人口"),
        "birth_rate": ("7c27755d075941fe9bb19c2df032311d", "粗出生率"),
        "death_rate": ("7c27755d075941fe9bb19c2df032311d", "粗死亡率"),
        "gdp_mop": ("f7fbf02623434d79b5b7eca54866292a", "按当年价格计算的本地生产总值"),
        "gdp_growth": ("f7fbf02623434d79b5b7eca54866292a", "按环比物量计算的本地生产总值实际增长率"),
    }),
    "710000": ("33", "710000000000", "中国台湾", {
        "area_10k": ("6bc72cc32ad14e01b0515e4a85059288", "土地面积"),
        "pop": ("d16bf86de61b43519d4b4ede5fcd6c22", "户籍登记人口数"),
        "natural_growth": ("d16bf86de61b43519d4b4ede5fcd6c22", "人口自然增长率"),
        "density": ("d16bf86de61b43519d4b4ede5fcd6c22", "人口密度"),
        "gdp_twd": ("f02668d3795141c4b09fe2f89fd16002", "本地生产总值(新台币亿元)"),
        "gdp_growth": ("f02668d3795141c4b09fe2f89fd16002", "本地生产总值增长率"),
    }),
}


class NbsGat(Source):
    info = SourceInfo(
        id="nbs_gat",
        title="国家数据·香港特别行政区、澳门特别行政区、台湾省年度数据",
        publisher="国家统计局（转载香港特区政府统计处、澳门特区统计暨普查局等资料）",
        homepage="https://data.stats.gov.cn/dg/website/page.html#/pc/national/hongKongYearData",
        license="国家统计局网站公开数据，引用请注明来源（国家统计局）",
        description="国家统计局数据发布库中的港澳台年度数据：陆地面积、年中人口/户籍登记人口、出生率、死亡率、"
        "本地生产总值（港元/澳门元/新台币，当年价）及实际增长率。",
        used_for=["香港、澳门、台湾省 人口/面积/出生率/死亡率/GDP 增速", "香港 GDP（按国家统计局人民币对港元年平均汇率折算）"],
    )

    def fetch(self, force=False):
        for code, (page, da, name, inds) in REGIONS.items():
            for key, (cid, prefix) in inds.items():
                lst = nbs.indicators(self.id, cid, f"{code}.{cid}.indicators.json", force=force)
                nbs.es_data(self.id, f"{code}.{key}.json", page=page, cid=cid, indicator_ids=[nbs.pick(lst, prefix)["_id"]],
                            das=[(da, name)], years=(Y0, Y1), force=force)

    def process(self):
        out, files = {}, []
        for code, (page, da, name, inds) in REGIONS.items():
            for key, (cid, prefix) in inds.items():
                files += [f"{code}.{cid}.indicators.json", f"{code}.{key}.json"]
                for r in nbs.parse_values(self.raw_dir / f"{code}.{key}.json"):
                    out.setdefault(code, {}).setdefault(key, {})[r["year"]] = r["value"]
        return {"vintage": f"国家数据 港澳台年度数据 {Y0}–{Y1}", "_files": sorted(set(files)), "regions": out}
