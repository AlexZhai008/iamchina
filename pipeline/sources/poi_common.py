"""Shared helpers for the transport & POI sources (poi_*.py). Defines no Source, so discovery ignores it.

* sparql_url()   – a Wikidata Query Service GET url (results downloaded as CSV via Source.download)
* overpass_url() – an Overpass API GET url; OVERPASS_ENDPOINTS lists the mirrors tried in order
* read_csv(), xlsx_rows(), xls_rows(), html_text() – small readers for downloaded files
"""
from __future__ import annotations

import csv
import html as _html
import io
import re
import urllib.parse
from pathlib import Path

WDQS = "https://query.wikidata.org/sparql"
SPARQL_HEADERS = {"Accept": "text/csv",
                  "User-Agent": "chinamap-open-data-pipeline/0.1 (non-commercial open-data visualisation)"}
OVERPASS_ENDPOINTS = [
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass-api.de/api/interpreter",
]
# overpass-api.de answers 406 to browser-like user agents
OVERPASS_HEADERS = {"User-Agent": "chinamap-open-data-pipeline/0.1 (non-commercial open-data visualisation)"}
BROWSER_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) chinamap open-data pipeline"}

# Countries / territories whose Wikidata items count as "China" for the POI layers
# (Q148 PRC, Q8646 Hong Kong, Q14773 Macau, Q865 Taiwan).
WD_CHINA = "wd:Q148 wd:Q8646 wd:Q14773 wd:Q865"


def sparql_url(query: str) -> str:
    q = re.sub(r"\s+", " ", query).strip()
    return WDQS + "?" + urllib.parse.urlencode({"query": q})


def overpass_url(endpoint: str, query: str) -> str:
    q = re.sub(r"\s+", " ", query).strip()
    return endpoint + "?" + urllib.parse.urlencode({"data": q})


def read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def wd_point(s: str | None):
    """'Point(lng lat)' → (lng, lat) or None."""
    if not s:
        return None
    m = re.match(r"Point\(([-\d.eE]+) ([-\d.eE]+)\)", s.strip())
    return (float(m.group(1)), float(m.group(2))) if m else None


def qid(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def xlsx_rows(path: Path) -> list[tuple]:
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    return [tuple(r) for r in wb.worksheets[0].iter_rows(values_only=True)]


def xls_rows(path: Path, sheet: int = 0) -> list[list]:
    import xlrd
    book = xlrd.open_workbook(str(path))
    sh = book.sheet_by_index(sheet)
    return [sh.row_values(i) for i in range(sh.nrows)]


def html_text(raw: bytes | str) -> str:
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="replace")
    raw = re.sub(r"<(script|style)\b.*?</\1>", " ", raw, flags=re.S | re.I)
    raw = re.sub(r"<br\s*/?>|</p>|</tr>|</li>|</div>", "\n", raw, flags=re.I)
    t = _html.unescape(re.sub(r"<[^>]+>", " ", raw))
    t = t.replace("　", " ").replace("\xa0", " ")
    return re.sub(r"[ \t\r\f\v]+", " ", t)


def links(raw: bytes | str) -> list[tuple[str, str]]:
    """(href, text-or-title) pairs of an html page."""
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="replace")
    out = []
    for m in re.finditer(r"<a\b([^>]*)>(.*?)</a>", raw, flags=re.S | re.I):
        attrs, inner = m.group(1), m.group(2)
        h = re.search(r'href\s*=\s*["\']([^"\']+)["\']', attrs)
        if not h:
            continue
        t = re.search(r'title\s*=\s*["\']([^"\']+)["\']', attrs)
        text = _html.unescape(re.sub(r"<[^>]+>", "", inner)).strip()
        out.append((h.group(1), (t.group(1) if t else "") or text))
    return out


def num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return v
    s = str(v).replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def wd_download(source, query: str, rel_path: str, force: bool = False, tries: int = 6):
    """Source.download of a SPARQL result (CSV), waiting out WDQS rate limits (HTTP 429)."""
    import time
    import urllib.error
    for n in range(tries):
        try:
            return source.download(sparql_url(query), rel_path, force=force, headers=SPARQL_HEADERS)
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 502, 503, 504) or n == tries - 1:
                raise
            wait = int(exc.headers.get("Retry-After") or 0) or 65
        except urllib.error.URLError as exc:  # TLS resets / DNS blips during WDQS overload
            if n == tries - 1:
                raise
            wait = 65
        print(f"      WDQS busy / rate limited; waiting {wait}s")
        time.sleep(min(wait + 5, 1800))  # WDQS asks for long back-offs; retrying early extends them
