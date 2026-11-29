"""Client for the NBS data portal "国家数据" (https://data.stats.gov.cn/dg/website/).

The portal (relaunched 2025) is a single-page app over a small JSON API:

  GET  .../new/queryIndexTreeAsync?pid=<catalog>&code=<page>   catalog tree
  GET  .../new/queryIndicatorsByCid?cid=<catalog>&dt=...        indicators of a leaf table
  POST .../stream/esData {cid, indicatorIds, das, dts, showType, rootId}
       values; das = regions [{"text","value":"110000000000"}], dts = ["2014YY-2025YY"],
       showType "3" = rows by year, each value tagged with area/areaCode.

Page codes: 3 national annual, 6 分省年度, 8 主要城市年度, 31 香港, 32 澳门, 33 台湾.

The site sits behind a WAF that first answers with a 302/307 + "wzws_cid" cookie and
expects the request to be repeated with it, so all calls share one cookie jar and a GET
warms the session before the first POST. Every response is saved under data/raw/<source>/
with a manifest entry (url, sha256 and, for POSTs, the exact request body), so values
are traceable to the portal response they came from.
"""
from __future__ import annotations

import hashlib
import http.cookiejar
import json
import time
import urllib.request
from pathlib import Path

from ..core import fetch

BASE = "https://data.stats.gov.cn/dg/website/publicrelease/web/external"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
PAGE_ROOT = {  # page code -> root catalog id (needed as "rootId" in esData)
    "3": "884c062607104a91967b22742537f44f",
    "6": "c4d82af16c3d4f0cb4f09d4af7d5888e",
    "8": "2d06bab01494417e9052ef0f8d93e23e",
    "31": "aebae14d36634993b18e84f0a1da92ce",
    "32": "ebdcecc45cad49dcbcb0b46992f38769",
    "33": "14ca7710646c46d98a909d620c135ee1",
}
PROVINCE_DAS = [  # the 31 mainland provincial units as the portal lists them
    ("110000000000", "北京市"), ("120000000000", "天津市"), ("130000000000", "河北省"), ("140000000000", "山西省"),
    ("150000000000", "内蒙古自治区"), ("210000000000", "辽宁省"), ("220000000000", "吉林省"), ("230000000000", "黑龙江省"),
    ("310000000000", "上海市"), ("320000000000", "江苏省"), ("330000000000", "浙江省"), ("340000000000", "安徽省"),
    ("350000000000", "福建省"), ("360000000000", "江西省"), ("370000000000", "山东省"), ("410000000000", "河南省"),
    ("420000000000", "湖北省"), ("430000000000", "湖南省"), ("440000000000", "广东省"), ("450000000000", "广西壮族自治区"),
    ("460000000000", "海南省"), ("500000000000", "重庆市"), ("510000000000", "四川省"), ("520000000000", "贵州省"),
    ("530000000000", "云南省"), ("540000000000", "西藏自治区"), ("610000000000", "陕西省"), ("620000000000", "甘肃省"),
    ("630000000000", "青海省"), ("640000000000", "宁夏回族自治区"), ("650000000000", "新疆维吾尔自治区"),
]

_opener = None


def _open(url: str, body: dict | None = None, timeout: int = 120) -> bytes:
    global _opener
    if _opener is None:
        _opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        # warm-up GET: collects the WAF cookie (GET redirects are followed automatically)
        req = urllib.request.Request(f"{BASE}/new/queryIndexTreeAsync?pid=&code=6", headers={"User-Agent": UA, "client": "pc"})
        _opener.open(req, timeout=timeout).read()
    headers = {"User-Agent": UA, "client": "pc", "Accept": "application/json, text/plain, */*"}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    time.sleep(0.4)  # be gentle with the portal
    with _opener.open(urllib.request.Request(url, data=data, headers=headers), timeout=timeout) as r:
        return r.read()


def _save(source_id: str, url: str, rel_path: str, body: dict | None, force: bool) -> Path:
    def attempt(tmp: Path):
        raw = _open(url, body)
        d = json.loads(raw.decode("utf-8"))  # raises on an HTML/WAF page -> not cached
        if not d.get("success"):
            raise fetch.UnexpectedContentError(f"{url}: portal answered success=false: {d.get('message')}")
        tmp.write_bytes(raw)
        return hashlib.sha256(raw).hexdigest(), len(raw)

    extra = {"method": "POST", "post_body": body} if body is not None else None
    return fetch._download_with(source_id, url, rel_path, attempt, force=force, extra=extra)


def indicators(source_id: str, cid: str, rel_path: str, force: bool = False) -> list[dict]:
    p = _save(source_id, f"{BASE}/new/queryIndicatorsByCid?cid={cid}&dt=2000-2030&name=", rel_path, None, force)
    return json.loads(p.read_text(encoding="utf-8"))["data"]["list"]


def es_data(source_id: str, rel_path: str, *, page: str, cid: str, indicator_ids: list[str], das: list[tuple[str, str]],
            years: tuple[int, int], force: bool = False) -> Path:
    body = {
        "cid": cid, "indicatorIds": indicator_ids, "daCatalogId": "",
        "das": [{"text": t, "value": v} for v, t in das],
        "showType": "3", "dts": [f"{years[0]}YY-{years[1]}YY"], "rootId": PAGE_ROOT[page],
    }
    return _save(source_id, f"{BASE}/stream/esData", rel_path, body, force)


def pick(ind_list: list[dict], showname_prefix: str) -> dict:
    """The indicator whose display name starts with `showname_prefix` (exactly one expected)."""
    hits = [i for i in ind_list if (i.get("i_showname") or "").strip().startswith(showname_prefix)]
    if not hits:
        raise KeyError(f"indicator {showname_prefix!r} not found in {[i.get('i_showname') for i in ind_list]}")
    return hits[0]


def parse_values(path: Path) -> list[dict]:
    """Flatten an esData showType=3 response: [{year, area_code, area, ind_id, value(float), unit}] (blanks skipped)."""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    out = []
    for row in d["data"]:
        year = int(row["code"][:4])
        for v in row["values"]:
            s = (v.get("value") or "").strip()
            if s in ("", "-", "--"):
                continue
            try:
                val = float(s.replace(",", ""))
            except ValueError:
                continue
            out.append({"year": year, "area_code": v.get("areaCode"), "area": v.get("area"),
                        "ind_id": v["_id"], "name": (v.get("i_showname") or "").strip(), "value": val,
                        "unit": v.get("du_name")})
    return out
