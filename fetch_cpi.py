"""TÜFE mirror: reads TCMB's consumer-price page server-side and writes cpi.json for the Pupa app.

The page is the one the owner's Excel macro read ("Fiyat Endeksi (Tüketici Fiyatları)"): a table of
Ay-Yıl (MM-YYYY) · TÜFE yıllık % · TÜFE aylık %. Browsers cannot read it (no CORS), so a scheduled
GitHub Action runs this script and commits cpi.json, which GitHub serves with CORS "*".

Output (docs/DECISIONS.md D19), rates as ratios (1,84 % -> 0.0184), months ascending:
    { "2026-09": { "monthly": 0.0184, "annual": 0.2973 }, ... }

Optional second path: with EVDS_KEY set (a free TCMB EVDS key), months missing from the page are filled
from EVDS series TP.FG.J0 (CPI index). Existing months in cpi.json are kept unless the source revises them.

Usage:  python fetch_cpi.py [cpi.json]
"""
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

import requests
from bs4 import BeautifulSoup

TCMB_URL = (
    "https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Main+Menu/Istatistikler/Enflasyon+Verileri/Tuketici+Fiyatlari"
)
EVDS_URL = "https://evds2.tcmb.gov.tr/service/evds/series=TP.FG.J0&startDate=01-01-2004&endDate={end}&type=json"
HEADERS = {"User-Agent": "Mozilla/5.0 (pupa-cpi-mirror; +https://github.com)"}
MONTH = re.compile(r"^(\d{2})-(\d{4})$")


def number(text):
    """'29.73', '29,73', '-0.40' -> float; None when not a number."""
    t = text.strip().replace("\\", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def from_tcmb():
    """Rows of the TCMB table as { 'yyyy-mm': { monthly, annual } } (ratios)."""
    res = requests.get(TCMB_URL, headers=HEADERS, timeout=60)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")
    out = {}
    for tr in soup.find_all("tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
        if len(cells) < 3:
            continue
        m = MONTH.match(cells[0])
        annual, monthly = number(cells[1]), number(cells[2])
        if m and monthly is not None:
            out[f"{m.group(2)}-{m.group(1)}"] = {
                "monthly": round(monthly / 100, 6),
                "annual": None if annual is None else round(annual / 100, 6),
            }
    return out


def from_evds(key):
    """Monthly and annual change computed from the EVDS CPI index (TP.FG.J0)."""
    end = date.today().strftime("%d-%m-%Y")
    res = requests.get(EVDS_URL.format(end=end), headers={**HEADERS, "key": key}, timeout=60)
    res.raise_for_status()
    levels = {}
    for item in res.json().get("items", []):
        m = re.match(r"^(\d{4})-(\d{1,2})$", str(item.get("Tarih", "")))
        v = item.get("TP_FG_J0")
        if m and v not in (None, ""):
            levels[f"{m.group(1)}-{int(m.group(2)):02d}"] = float(v)
    out = {}
    for ym, level in levels.items():
        y, mo = int(ym[:4]), int(ym[5:])
        prev = f"{y - 1}-12" if mo == 1 else f"{y}-{mo - 1:02d}"
        year_ago = f"{y - 1}-{mo:02d}"
        if prev in levels:
            out[ym] = {
                "monthly": round(level / levels[prev] - 1, 6),
                "annual": round(level / levels[year_ago] - 1, 6) if year_ago in levels else None,
            }
    return out


def sane(months):
    """Guards against a changed page layout: enough rows, plausible monthly rates."""
    return len(months) >= 12 and all(-0.1 < v["monthly"] < 0.3 for v in months.values())


def main():
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "cpi.json")
    current = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    fetched = {}
    try:
        fetched = from_tcmb()
    except requests.RequestException as e:
        print("TCMB page failed:", e)
    if not sane(fetched):
        print(f"TCMB page gave {len(fetched)} rows; not trusted")
        fetched = {}

    key = os.environ.get("EVDS_KEY")
    if key:
        try:
            for ym, v in from_evds(key).items():
                fetched.setdefault(ym, v)
        except requests.RequestException as e:
            print("EVDS failed:", e)

    if not fetched:
        sys.exit("no source returned data; cpi.json left unchanged")

    merged = {**current, **fetched}
    merged = dict(sorted(merged.items()))
    if merged == current:
        print("no change; latest", next(reversed(merged)))
        return
    path.write_text(json.dumps(merged, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    added = sorted(set(merged) - set(current))
    shown = ", ".join(added[-6:]) + (f" (+{len(added) - 6} earlier)" if len(added) > 6 else "")
    print(f"wrote {len(merged)} months; new: {shown or 'revisions only'}")


if __name__ == "__main__":
    main()
