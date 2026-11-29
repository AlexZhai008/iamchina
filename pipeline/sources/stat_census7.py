"""中国人口普查年鉴-2020（第七次全国人口普查）: inter-provincial migration matrix + census population.

Table 7-3「全国按现住地、性别分的户口登记地在外省的人口」is a full province × province matrix
(rows = 现住地 / place of residence, columns = 户口登记地 / place of household registration).
  省外流入 (inflow)  of province P = row P total (residents of P registered in another province)
  流出到省外 (outflow) of P        = column P in the 全国 row (people registered in P living elsewhere)
Table 1-1「各地区户数、人口数和性别比」gives the census 常住人口 used as the rate denominator.
Census standard time: 2020-11-01 00:00.
"""
from __future__ import annotations

from ..core.source import Source, SourceInfo
from ._stat_common import SHORT2CODE, norm

BASE = "https://www.stats.gov.cn/sj/pcsj/rkpc/7rp/zk/html/"
FILES = {"A0703.xls": "7-3 全国按现住地、性别分的户口登记地在外省的人口", "A0101.xls": "1-1 各地区户数、人口数和性别比"}


def _sheet(path):
    import xlrd
    return xlrd.open_workbook(str(path), encoding_override="gbk").sheet_by_index(0)


class Census7(Source):
    info = SourceInfo(
        id="census7_yearbook",
        title="中国人口普查年鉴-2020（第七次全国人口普查）",
        publisher="国务院第七次全国人口普查领导小组办公室、国家统计局",
        homepage="https://www.stats.gov.cn/sj/pcsj/rkpc/7rp/indexch.htm",
        license="国家统计局网站公开数据，引用请注明来源",
        description="表 7-3 现住地×户口登记地（外省）人口矩阵，用于计算各省省外流入、流出到省外及净流入人口；"
        "表 1-1 各地区人口数（普查常住人口，2020-11-01 零时）。",
        used_for=["省外流入人口", "流出到省外人口", "净流入人口及占常住人口比"],
    )

    def fetch(self, force=False):
        for f in FILES:
            self.download(BASE + f, f, force=force, expect_binary=True)

    def process(self):
        s = _sheet(self.raw_dir / "A0703.xls")
        # header row with registration-province names: one per 3 columns starting at col 4
        hdr = next(r for r in range(3, 8) if norm(s.cell_value(r, 4)) == "北京")
        col2code = {}
        for c in range(4, s.ncols, 3):
            code = SHORT2CODE.get(norm(s.cell_value(hdr, c)))
            if code:
                col2code[c] = code
        inflow, outflow = {}, {}
        for r in range(hdr + 1, s.nrows):
            label = norm(s.cell_value(r, 0))
            if label == "全国":
                for c, code in col2code.items():
                    outflow[code] = float(s.cell_value(r, c))
            elif label in SHORT2CODE:
                inflow[SHORT2CODE[label]] = float(s.cell_value(r, 1))
        assert len(col2code) == 31 and len(inflow) == 31 and len(outflow) == 31, (len(col2code), len(inflow), len(outflow))

        s = _sheet(self.raw_dir / "A0101.xls")
        hdr = next(r for r in range(0, 10) if norm(s.cell_value(r, 0)) == "地区")
        pop = {}
        for r in range(hdr + 1, s.nrows):
            label = norm(s.cell_value(r, 0))
            if label in SHORT2CODE:
                pop[SHORT2CODE[label]] = float(s.cell_value(r, 4))  # 人口数·合计 (persons)
        assert len(pop) == 31, len(pop)
        return {"vintage": "第七次全国人口普查（2020-11-01）", "_files": list(FILES),
                "year": 2020, "inflow": inflow, "outflow": outflow, "pop": pop, "unit": "人"}
