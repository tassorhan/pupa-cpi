# TÜFE mirror (for Pupa)

Pupa needs Turkey's monthly CPI (TÜFE) without anyone typing it. TÜİK and TCMB pages cannot be read
from a browser (no CORS), so this tiny public repository reads TCMB's TÜFE page on a schedule and
publishes `cpi.json`, which GitHub serves to any browser. CPI is public data; nothing private lives here.

## Files

- `fetch_cpi.py` — reads the TCMB "Tüketici Fiyatları" table (the page the old Excel macro read), keeps
  earlier months, writes `cpi.json`. Python 3, `requests` + `beautifulsoup4` only.
- `.github/workflows/cpi.yml` — runs it every day at 10:05 (Türkiye) and on demand; commits only when
  `cpi.json` changed.
- `cpi.json` — created by the first run.

`cpi.json` shape, rates as ratios, months ascending:

```json
{ "2026-09": { "monthly": 0.0184, "annual": 0.2973 } }
```

## Setup (one time, ~5 minutes)

1. Create a **public** GitHub repository (e.g. `pupa-cpi`) and copy these files into its root,
   keeping `.github/workflows/cpi.yml` at that path.
2. Repository → Settings → Actions → General → Workflow permissions: **Read and write**.
3. Actions tab → `cpi` → **Run workflow** once. `cpi.json` appears after a minute.
4. Give the app this URL (no key needed, CORS open):
   `https://raw.githubusercontent.com/<owner>/<repo>/main/cpi.json`
5. Optional: add a free TCMB EVDS key as the secret `EVDS_KEY`; it only fills months the page lacks.

## Run locally

```bash
pip install requests beautifulsoup4
python fetch_cpi.py cpi.json
```

If TCMB changes the page layout, the script refuses to write (fewer than 12 rows or implausible rates)
and the run fails, so a bad parse never reaches the app; the app keeps its World Bank fallback.

## TCMB daily FX rates (`tcmb.json`)

`fetch_tcmb.py` reads TCMB's daily bulletin (`https://www.tcmb.gov.tr/kurlar/today.xml`, "Gösterge Niteliğindeki
Merkez Bankası Kurları") and writes `tcmb.json`; `.github/workflows/tcmb.yml` runs it on weekdays at 16:05 and 18:05
(Türkiye) and on demand, committing only when the bulletin changed. Standard library only. A broken or implausible
bulletin (no USD, fewer than 10 currencies, an older date) is never written, so the app keeps the last good rates.
Pupa shows these rates with the credit "Kaynak: TCMB".

```json
{ "source": "TCMB", "bulletin": "2026/238", "date": "2026-12-17",
  "rates": { "USD": { "unit": 1, "forexBuying": 0, "forexSelling": 0, "banknoteBuying": 0, "banknoteSelling": 0 } } }
```
