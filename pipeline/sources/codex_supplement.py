"""Data found by Codex lookup tasks (data/codex/<task>/), accepted as provided (2026-11-29, user decision).

Codex (gpt-6-astra) downloaded the original files itself into data/codex/<task>/raw/ and recorded the
source URLs. fetch() copies those raw files into data/raw/<source id>/ and writes the usual manifest
(url, sha256, bytes, retrieved), so the Almanac cites them like every other source. Nothing is
re-downloaded; values are taken as Codex extracted them (some from table images; not re-checked).
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil

from ..core.paths import ROOT
from ..core.source import Source, SourceInfo
from ..core.store import atomic_write_text

CODEX = ROOT / "data" / "codex"
NOTE = "由 Codex 查询任务从官方原始文件中提取，按提供值采用，未经二次人工核对。"


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


class _CodexSource(Source):
    task = ""

    def _entries(self) -> list[dict]:
        """[{raw_file, source_url, retrieved}] as Codex recorded them."""
        raise NotImplementedError

    def fetch(self, force: bool = False) -> None:
        src_dir = CODEX / self.task
        manifest = {}
        for e in self._entries():
            rel = e["raw_file"].replace("raw/", "", 1)
            src = src_dir / e["raw_file"]
            if not src.exists() or rel in manifest:
                continue
            dest = self.raw_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            manifest[rel] = {"url": e["source_url"], "sha256": _sha(dest), "bytes": dest.stat().st_size,
                             "retrieved": e.get("retrieved") or "2026-11-29T06:00:00+00:00", "via": f"codex:{self.task}"}
        atomic_write_text(self.raw_dir / "manifest.json", json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False))
        print(f"    {len(manifest)} raw files from data/codex/{self.task}")


class CodexFxGdp(_CodexSource):
    task = "c4_fx"
    info = SourceInfo(
        id="codex_fx_gdp",
        title="澳门、台湾地区生产总值（原币）与人民币汇率",
        publisher="澳门统计暨普查局 / 澳门金融管理局；国家统计局；台湾地区统计及金融主管部门（经 Codex 查询提取）",
        homepage="https://www.dsec.gov.mo/",
        license="各发布机构公开资料，引用请注明来源",
        description="澳门本地生产总值（百万澳门元）及澳门元兑人民币年平均汇率；台湾地区生产总值（新台币）及新台币兑人民币年平均汇率。"
                    "用于把澳门、台湾 GDP 按年平均汇率折算为人民币。" + NOTE,
        used_for=["澳门、台湾地区生产总值（折算人民币）"],
    )

    def _results(self):
        return json.loads((CODEX / self.task / "results.json").read_text(encoding="utf-8"))

    def _entries(self):
        r = self._results()
        man = {m["raw_file"]: m for m in json.loads((CODEX / self.task / "raw" / "manifest.json").read_text(encoding="utf-8"))}
        out = []
        for x in r["fx"] + r["gdp"]:
            if x.get("raw_file"):
                out.append({**x, "retrieved": man.get(x["raw_file"], {}).get("retrieved")})
        return out

    def process(self) -> dict:
        r = self._results()
        files = sorted({x["raw_file"].replace("raw/", "", 1) for x in r["fx"] + r["gdp"] if x.get("raw_file")})
        return {"fx": r["fx"], "gdp": r["gdp"], "vintage": "2024–2025", "_files": files}


class CodexCityStats(_CodexSource):
    task = "c2_cities"
    info = SourceInfo(
        id="codex_city_stats",
        title="地级市常住人口与地区生产总值（补充）",
        publisher="各省统计局（统计年鉴）/ 各市统计局（统计公报）（经 Codex 查询提取）",
        homepage="https://www.stats.gov.cn/",
        license="政府网站公开数据，引用请注明来源",
        description="为缺少统计数据的地级单元补充年末常住人口、地区生产总值及三次产业增加值，来自省统计年鉴分市表和地级市统计公报。" + NOTE,
        used_for=["地级市人口、GDP（补缺）"],
    )

    def _items(self):
        return json.loads((CODEX / self.task / "verified.json").read_text(encoding="utf-8"))

    def _entries(self):
        return [x["value"] for x in self._items() if x["value"].get("raw_file")]

    def process(self) -> dict:
        items = self._items()
        files = sorted({x["value"]["raw_file"].replace("raw/", "", 1) for x in items if x["value"].get("raw_file")})
        return {"items": items, "vintage": "2024", "_files": files}


class CodexMct5A(_CodexSource):
    task = "c1_5a"
    info = SourceInfo(
        id="codex_mct_5a",
        title="国家 5A 级旅游景区名录",
        publisher="文化和旅游部（数据服务平台 sjfw.mct.gov.cn，经 Codex 查询提取）",
        homepage="https://sjfw.mct.gov.cn/",
        license="政府网站公开信息",
        description="文化和旅游部公布的国家 5A 级旅游景区名录（名称、所在省份、确定年份）。景区坐标不来自此名录，"
                    "而是按名称与 Wikidata 5A 景区条目匹配取得；匹配不上的景区没有坐标，不在地图上显示。" + NOTE,
        used_for=["5A 景区名录（名称、确定年份）"],
    )

    def _entries(self):
        man = [json.loads(l) for l in (CODEX / self.task / "raw" / "manifest.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        return [m for m in man if m.get("raw_file", "").startswith("raw/sjfw") and m.get("status", 200) == 200]

    def process(self) -> dict:
        work = json.loads((CODEX / self.task / "coord_work.json").read_text(encoding="utf-8"))
        items = []
        for w in work:
            o = w["original"]
            y = re.match(r"(\d{4})", str(o.get("year") or ""))
            items.append({"name": o["name"], "province_adcode": o.get("province"), "province": w["province"],
                          "core": w.get("core"), "year": int(y.group(1)) if y else None})
        files = sorted(m["raw_file"].replace("raw/", "", 1) for m in self._entries())
        return {"items": items, "count": len(items), "vintage": "截至 2026-11", "_files": files}
