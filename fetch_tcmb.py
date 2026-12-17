"""TCMB daily FX mirror: reads today.xml server-side and writes tcmb.json for the Pupa app.

TCMB publishes "Gösterge Niteliğindeki Merkez Bankası Kurları" on business days at about 15:30 (Türkiye) at
https://www.tcmb.gov.tr/kurlar/today.xml. Browsers cannot read it (no CORS), so a scheduled GitHub Action runs this
script and commits tcmb.json, which GitHub serves with CORS "*". The app shows these rates with "Kaynak: TCMB".

Output (read by Pupa's parseTcmbMirror), prices as published per <Unit> (the app divides by unit):
    { "source": "TCMB", "bulletin": "2026/238", "date": "2026-12-17",
      "rates": { "USD": { "unit": 1, "forexBuying": 42.1, "forexSelling": 42.2,
                          "banknoteBuying": 42.0, "banknoteSelling": 42.3 }, ... } }

A broken or implausible bulletin is never written: the previous tcmb.json stays and the run fails.

Usage:  python fetch_tcmb.py [tcmb.json]
"""
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.request import Request, urlopen

URL = "https://www.tcmb.gov.tr/kurlar/today.xml"
HEADERS = {"User-Agent": "Mozilla/5.0 (pupa-cpi-mirror; +https://github.com)"}
FIELDS = {
    "forexBuying": "ForexBuying",
    "forexSelling": "ForexSelling",
    "banknoteBuying": "BanknoteBuying",
    "banknoteSelling": "BanknoteSelling",
}


def number(text):
    if text is None:
        return None
    text = text.strip().replace(",", ".")
    if not text:
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    return value if value > 0 else None


def parse(xml_bytes):
    root = ET.fromstring(xml_bytes)
    if root.tag != "Tarih_Date":
        raise ValueError(f"unexpected root {root.tag}")
    m = re.match(r"^(\d{2})/(\d{2})/(\d{4})$", root.get("Date", ""))
    if not m:
        raise ValueError(f"unexpected Date {root.get('Date')!r}")
    month, day, year = m.groups()  # TCMB writes Date as MM/DD/YYYY (Tarih is DD.MM.YYYY)
    rates = {}
    for cur in root.findall("Currency"):
        code = cur.get("CurrencyCode") or cur.get("Kod")
        if not code or not re.match(r"^[A-Z]{3}$", code):
            continue
        unit = number(cur.findtext("Unit")) or 1
        row = {"unit": int(unit) if unit.is_integer() else unit}
        for key, tag in FIELDS.items():
            v = number(cur.findtext(tag))
            if v is not None:
                row[key] = v
        if "forexBuying" in row or "forexSelling" in row:
            rates[code] = row
    usd = rates.get("USD", {}).get("forexBuying")
    if not usd or not (1 < usd < 1000):
        raise ValueError(f"implausible USD {usd!r}")
    if len(rates) < 10:
        raise ValueError(f"only {len(rates)} currencies")
    return {"source": "TCMB", "bulletin": root.get("Bulten_No", ""), "date": f"{year}-{month}-{day}", "rates": rates}


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "tcmb.json")
    with urlopen(Request(URL, headers=HEADERS), timeout=30) as r:
        data = parse(r.read())
    if out.exists():
        old = json.loads(out.read_text(encoding="utf-8"))
        if old.get("date", "") > data["date"]:
            raise SystemExit(f"older bulletin {data['date']} than stored {old['date']}; keeping the file")
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"tcmb.json: {data['date']} bulletin {data['bulletin']}, {len(data['rates'])} currencies, USD {data['rates']['USD']}")


if __name__ == "__main__":
    main()
