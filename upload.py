"""Read uploaded price files and merge them into the dashboard's daily closes.

No login and no broker connection: the dashboard only needs daily closing prices.
Accepted files (CSV, CSV.GZ, or a ZIP holding any of these):

1. NSE equity bhavcopy, any of its layouts:
   - current UDiFF file  BhavCopy_NSE_CM_0_0_0_YYYYMMDD_F_0000.csv  (TckrSymb, SctySrs, ClsPric, TradDt)
   - full file           sec_bhavdata_full_DDMMYYYY.csv              (SYMBOL, SERIES, CLOSE_PRICE, DATE1)
   - older file          cmDDMMMYYYYbhav.csv                         (SYMBOL, SERIES, CLOSE, TIMESTAMP)
2. NSE index closing file  ind_close_all_DDMMYYYY.csv  (Index Name, Index Date, Closing Index Value)
3. A simple long file with columns  date, symbol, close
4. A wide file: first column is the date, every other column is a symbol
   (the same layout as data/daily_close.csv.gz, so a saved copy can be uploaded back)

Only symbols already in data/meta.csv are kept. Index names from NSE files are matched
to the dashboard's names (for example "Nifty Private Bank" -> NIFTY PVT BANK).
"""
import io
import re
import zipfile

import pandas as pd

EQ_SERIES = {"EQ", "BE", "BZ"}

# NSE's index file names -> the dashboard's names
INDEX_ALIASES = {
    "NIFTY 50": "NIFTY 50",
    "NIFTY 500": "NIFTY 500",
    "NIFTY NEXT 50": "NIFTY NEXT 50",
    "NIFTY MIDCAP 100": "NIFTY MIDCAP 100",
    "NIFTY SMALLCAP 100": "NIFTY SMLCAP 100",
    "NIFTY AUTO": "NIFTY AUTO",
    "NIFTY BANK": "NIFTY BANK",
    "NIFTY PRIVATE BANK": "NIFTY PVT BANK",
    "NIFTY PSU BANK": "NIFTY PSU BANK",
    "NIFTY FINANCIAL SERVICES": "NIFTY FIN SERVICE",
    "NIFTY CAPITAL MARKETS": "NIFTY CAPITAL MKT",
    "NIFTY FMCG": "NIFTY FMCG",
    "NIFTY IT": "NIFTY IT",
    "NIFTY MEDIA": "NIFTY MEDIA",
    "NIFTY METAL": "NIFTY METAL",
    "NIFTY PHARMA": "NIFTY PHARMA",
    "NIFTY HEALTHCARE INDEX": "NIFTY HEALTHCARE",
    "NIFTY HEALTHCARE": "NIFTY HEALTHCARE",
    "NIFTY REALTY": "NIFTY REALTY",
    "NIFTY ENERGY": "NIFTY ENERGY",
    "NIFTY OIL AND GAS": "NIFTY OIL AND GAS",
    "NIFTY OIL GAS": "NIFTY OIL AND GAS",
    "NIFTY INFRASTRUCTURE": "NIFTY INFRA",
    "NIFTY INFRA": "NIFTY INFRA",
    "NIFTY CONSUMER DURABLES": "NIFTY CONSR DURBL",
    "NIFTY CPSE": "NIFTY CPSE",
    "NIFTY INDIA DEFENCE": "NIFTY IND DEFENCE",
}


def _norm_index(name):
    s = str(name).upper().replace("&", " AND ")
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _to_dates(s):
    s = s.astype(str).str.strip()
    iso = pd.to_datetime(s, format="%Y-%m-%d", errors="coerce")
    if iso.notna().all():
        return iso
    other = pd.to_datetime(s, dayfirst=True, errors="coerce", format="mixed")
    return iso.fillna(other)


def _read_bytes(name, data):
    """Yield (name, DataFrame) for each table inside one uploaded file."""
    low = name.lower()
    if low.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for inner in z.namelist():
                if inner.endswith("/") or inner.startswith("__MACOSX"):
                    continue
                yield from _read_bytes(inner, z.read(inner))
        return
    comp = "gzip" if low.endswith(".gz") else None
    if not (low.endswith(".csv") or low.endswith(".csv.gz") or low.endswith(".txt")):
        raise ValueError(f"{name}: only CSV, CSV.GZ or ZIP files can be read")
    df = pd.read_csv(io.BytesIO(data), compression=comp, dtype=str, skipinitialspace=True)
    df.columns = [str(c).strip() for c in df.columns]
    yield name, df


def _pick(cols, *options):
    lower = {c.lower(): c for c in cols}
    for o in options:
        if o.lower() in lower:
            return lower[o.lower()]
    return None


def parse_table(name, df, known):
    """Return (long DataFrame with date, symbol, close; description)."""
    cols = list(df.columns)
    sym = _pick(cols, "TckrSymb", "SYMBOL", "symbol", "tradingsymbol")
    close = _pick(cols, "ClsPric", "CLOSE_PRICE", "CLOSE", "close", "Close")
    date = _pick(cols, "TradDt", "DATE1", "TIMESTAMP", "date", "Date")
    series = _pick(cols, "SctySrs", "SERIES")
    iname = _pick(cols, "Index Name")
    iclose = _pick(cols, "Closing Index Value")
    idate = _pick(cols, "Index Date")

    if iname and iclose and idate:
        out = pd.DataFrame({
            "date": _to_dates(df[idate]),
            "symbol": df[iname].map(lambda n: INDEX_ALIASES.get(_norm_index(n), _norm_index(n))),
            "close": pd.to_numeric(df[iclose].str.replace(",", ""), errors="coerce"),
        })
        kind = "NSE index closing file"
    elif sym and close and date:
        d = df
        if series:
            d = d[d[series].astype(str).str.strip().isin(EQ_SERIES)]
        out = pd.DataFrame({
            "date": _to_dates(d[date]),
            "symbol": d[sym].astype(str).str.strip().str.upper(),
            "close": pd.to_numeric(d[close].astype(str).str.replace(",", ""), errors="coerce"),
        })
        kind = "NSE bhavcopy" if series else "date, symbol, close file"
    else:
        # wide: first column dates, others symbols
        first = cols[0]
        dates = _to_dates(df[first])
        if dates.isna().mean() > 0.5 or len(cols) < 2:
            raise ValueError(f"{name}: couldn't recognise the columns. See the upload help for the layouts it reads.")
        wide = df.drop(columns=[first]).apply(lambda c: pd.to_numeric(c.str.replace(",", ""), errors="coerce"))
        wide.index = dates
        out = wide.stack().rename("close").reset_index()
        out.columns = ["date", "symbol", "close"]
        out["symbol"] = out["symbol"].astype(str).str.strip()
        kind = "wide price table"

    out = out.dropna(subset=["date", "close"])
    out = out[out.close > 0]
    unknown = sorted(set(out.symbol) - set(known))
    out = out[out.symbol.isin(known)]
    return out, kind, unknown


def read_uploads(files, known):
    """files: list of (name, bytes). Returns (long DataFrame, list of report lines)."""
    parts, report = [], []
    for name, data in files:
        try:
            for inner, df in _read_bytes(name, data):
                out, kind, unknown = parse_table(inner, df, known)
                if out.empty:
                    report.append(f"{inner}: read as {kind}, but no dashboard symbols were in it")
                    continue
                dmin, dmax = out.date.min(), out.date.max()
                span = f"{dmin:%d %b %Y}" if dmin == dmax else f"{dmin:%d %b %Y} to {dmax:%d %b %Y}"
                report.append(f"{inner}: {kind}, {out.symbol.nunique()} symbols, {span}")
                parts.append(out)
        except Exception as e:  # report and carry on with the other files
            report.append(f"{name}: not used ({e})")
    if not parts:
        return pd.DataFrame(columns=["date", "symbol", "close"]), report
    allp = pd.concat(parts, ignore_index=True)
    allp = allp.drop_duplicates(["date", "symbol"], keep="last")
    return allp, report


def merge(close, new, bench="NIFTY 50"):
    """Add uploaded closes to the existing wide table. Uploaded values win on the same date.

    Trading days are the days Nifty 50 has a close; a day without a Nifty 50 close is dropped,
    because RS can't be measured without the benchmark. Returns (merged, notes).
    """
    notes = []
    if new.empty:
        return close, notes
    wide = new.pivot_table(index="date", columns="symbol", values="close", aggfunc="last")
    merged = close.combine_first(wide)
    merged.update(wide)
    days = merged.index[merged[bench].notna()]
    dropped = merged.index.difference(days)
    if len(dropped):
        notes.append("Left out " + ", ".join(f"{d:%d %b %Y}" for d in dropped[:5])
                     + (" and more" if len(dropped) > 5 else "")
                     + ": no Nifty 50 close for that day. Upload NSE's index closing file for it.")
    merged = merged.loc[days].sort_index()
    first_valid = merged.apply(lambda c: c.first_valid_index())
    merged = merged.ffill()
    for c in merged.columns:
        fv = first_valid[c]
        if fv is not None:
            merged.loc[merged.index < fv, c] = float("nan")
    new_days = wide.index.intersection(days).difference(close.index)
    if len(new_days):
        notes.append(f"Added {len(new_days)} new trading day(s), up to {new_days.max():%d %b %Y}.")
    # stocks with no price on the newest day
    last = merged.index[-1]
    if last in wide.index:
        missing = [c for c in close.columns if pd.isna(wide.loc[last].get(c))]
        if missing:
            notes.append(f"{len(missing)} symbols had no price for {last:%d %b %Y}; "
                         "their previous close is carried forward.")
    return merged, notes
