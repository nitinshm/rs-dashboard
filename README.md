# RS Rank and Stage dashboard (Nifty indices + NSE 500)

A Streamlit dashboard that shows Mansfield RS, RS Rank (1-99) and Weinstein Stage
for 24 Nifty indices and the NSE 500 stocks, following the rules in the RS class deck.
It needs only daily closing prices. It has no broker login and stores no passwords or keys.

The bundled data has closes up to **11 Dec 2026**.

## Run it on your Mac

```
cd rs-dashboard
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Next time: `cd rs-dashboard`, `source .venv/bin/activate`, `streamlit run app.py`.

## Update the prices by upload

Use **Update prices** in the left sidebar. Drop in one or more files and every table and chart
recalculates. It reads:

- **NSE equity bhavcopy** for stock closes: the daily CM bhavcopy from nseindia.com, as CSV or ZIP
  (`BhavCopy_NSE_CM_..._YYYYMMDD_F_0000.csv`, `sec_bhavdata_full_DDMMYYYY.csv` or the older `cmDDMMMYYYYbhav.csv`).
- **NSE index closing file** for Nifty 50 and the sector indices: `ind_close_all_DDMMYYYY.csv`.
- **Your own CSV** with columns `date, symbol, close`, or a table with dates down the first column and symbols across.

Upload the index file for every day you add, because RS is measured against Nifty 50. A day with no
Nifty 50 close is left out, and the sidebar says so. A stock missing from a day's file keeps its previous close.

The sidebar lists what it read from each file. Then:

- **Save as the dashboard's data** keeps the new prices after you close the app (the old file is kept as `data/daily_close.backup.csv.gz`).
- **Download all prices** gives you one file with every close in use. Upload it later to pick up where you left off.

A weekly routine: on the weekend, download that week's five bhavcopy files and five index closing files
from NSE, upload all ten, check the sidebar, and press Save.

## Put it online privately (Streamlit Community Cloud)

1. Make a GitHub repository and upload everything in this folder to it, including the `data` folder.
2. Sign in at share.streamlit.io with GitHub, choose **Create app**, pick the repository and `app.py`, and deploy.
3. In the app's settings, keep it private and invite the people who may view it by email.

On Community Cloud, **Save** lasts only until the app restarts. To keep new prices there for good,
press **Download all prices** and upload that file to the repository as `data/daily_close.csv.gz`.

## Tabs

- **Nifty indices**: RS Rank, Mansfield RS, stage and quadrant for broad and sector indices, with a quadrant chart.
- **NSE 500 stocks**: the same columns for every stock, with filters and a CSV download.
- **Weekly shortlist**: the deck's scan (Stage 2, RS above 0 or a cross within 4 weeks, RS Rank 80+, within 15% of the 52-week high, not more than 15% above the 30-week average), plus sectors with RS above 0 and rising.
- **Chart**: weekly close with the 30-week average and Mansfield RS bars for any symbol.
- **How it's calculated**: the formulas, and one-day moves over 30% that may be unadjusted corporate actions.

## Notes on the data

- RS Rank compares stocks with stocks and indices with indices.
- Stocks with under 12 months of history get a partial RS Rank, marked in the table.
- The stock list is the NSE 500 as of Dec 2026. Uploads only update symbols already on that list.
- Left out: BAGMANE, BIRET, EMBASSY, STLTECH, VAML, VISL, VOGL, VEDPOWER and URBANCO.
- Prices are not adjusted for demergers or splits, so VEDL (30 Apr 2026), HEGAM and POLICYBZR show large one-day moves.
- Showing NSE prices to the public may need a data licence from the exchange; keep the app private unless you have checked.

Investment in securities market are subject to market risks. Please consult with a SEBI Registered Investment Advisor before investing.
