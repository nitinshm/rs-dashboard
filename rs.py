"""Relative Strength and Stage Analysis calculations, following the class deck.

Inputs: a wide table of daily closes (rows = trading days, columns = symbols) that includes
"NIFTY 50", which is the benchmark for every Mansfield RS reading.

Definitions (same as the deck)
- Weekly bars: last close of each week ending Friday.
- Mansfield RS: RP = close / Nifty 50 close x 100; MRS = (RP / 52-week average of RP - 1) x 100.
  Above 0 means the stock is beating Nifty 50 compared with its own last year.
- RS Rank: score = 0.4 x 3-month return + 0.2 x 6-month + 0.2 x 9-month + 0.2 x 12-month
  (63, 126, 189, 252 trading days), turned into a percentile from 1 to 99 within its group
  (stocks are ranked against the other Nifty 500 stocks, indices against the other indices).
  A stock with less than 12 months of history uses the periods it has, weights rescaled,
  and is marked as a partial rank.
- RS quadrant: MRS above or below 0, and MRS higher or lower than 4 weeks ago.
  Leading (above 0, rising), Weakening (above 0, falling), Improving (below 0, rising),
  Lagging (below 0, falling).
- Stage (Weinstein, 30-week average of weekly closes, slope = change over the last 4 weeks):
  Stage 2  price above a rising 30-week average
  Stage 4  price below a falling 30-week average
  Stage 1  otherwise, after a decline (30-week average lower than 26 weeks ago)
  Stage 3  otherwise, after an advance (30-week average higher than 26 weeks ago)
  "Rising" and "falling" mean a 4-week change of more than +/- SLOPE_FLAT percent.
"""
import numpy as np
import pandas as pd

BENCH = "NIFTY 50"
SLOPE_FLAT = 0.5  # percent change of the 30-week average over 4 weeks that still counts as flat
RANK_WEIGHTS = {63: 0.4, 126: 0.2, 189: 0.2, 252: 0.2}


def weekly(close: pd.DataFrame) -> pd.DataFrame:
    w = close.resample("W-FRI").last()
    # label each week with its last actual trading day, not the calendar Friday
    last_day = close.index.to_series().resample("W-FRI").last()
    w.index = pd.DatetimeIndex(last_day.values)
    return w.dropna(how="all")


def mansfield(wk: pd.DataFrame) -> pd.DataFrame:
    rp = wk.div(wk[BENCH], axis=0) * 100
    return (rp / rp.rolling(52, min_periods=52).mean() - 1) * 100


def stage_frame(wk: pd.DataFrame):
    ma = wk.rolling(30, min_periods=30).mean()
    slope = (ma / ma.shift(4) - 1) * 100
    prior = ma / ma.shift(26) - 1
    above = wk > ma
    rising, falling = slope > SLOPE_FLAT, slope < -SLOPE_FLAT
    st = pd.DataFrame(np.where(prior > 0, 3, 1), index=wk.index, columns=wk.columns).astype(float)
    st = st.mask(above & rising, 2).mask(~above & falling, 4)
    st = st.where(ma.notna() & ma.shift(26).notna())
    return st, ma, slope


def rs_score(close: pd.DataFrame):
    """Weighted return score on the last row, plus how many of the 4 periods each symbol had."""
    last = close.iloc[-1]
    score = pd.Series(0.0, index=close.columns)
    wsum = pd.Series(0.0, index=close.columns)
    for n, w in RANK_WEIGHTS.items():
        if len(close) <= n:
            continue
        roc = last / close.iloc[-1 - n] - 1
        ok = roc.notna()
        score[ok] += w * roc[ok]
        wsum[ok] += w
    score = (score / wsum).where(wsum > 0)
    periods = (wsum.round(2) / 0.2).round().map({2.0: 1, 3.0: 2, 4.0: 3, 5.0: 4}).fillna(0).astype(int)
    return score, periods


def percentile_rank(s: pd.Series) -> pd.Series:
    r = s.rank(pct=True)
    return (1 + r * 98).round().clip(1, 99).where(s.notna())


def quadrant(mrs_now, mrs_chg):
    if pd.isna(mrs_now) or pd.isna(mrs_chg):
        return None
    if mrs_now >= 0:
        return "Leading" if mrs_chg >= 0 else "Weakening"
    return "Improving" if mrs_chg >= 0 else "Lagging"


STAGE_NAME = {1: "Stage 1 (basing)", 2: "Stage 2 (advancing)", 3: "Stage 3 (topping)", 4: "Stage 4 (declining)"}


def snapshot(close: pd.DataFrame, meta: pd.DataFrame) -> pd.DataFrame:
    """One row per symbol with every reading the dashboard shows, as of the last data date."""
    wk = weekly(close)
    mrs = mansfield(wk)
    st, ma, slope = stage_frame(wk)
    score, periods = rs_score(close)

    kind = meta.set_index("symbol")["kind"].reindex(close.columns)
    is_stock = kind == "stock"
    rank = pd.concat([percentile_rank(score[is_stock]), percentile_rank(score[~is_stock])])

    w_last = wk.iloc[-1]
    hi52 = close.iloc[-252:].max()
    mrs_now, mrs_4 = mrs.iloc[-1], mrs.shift(4).iloc[-1]
    # weeks since MRS last crossed above zero (counting back up to 8 weeks)
    cross = (mrs > 0) & (mrs.shift(1) <= 0)
    recent = cross.iloc[-8:][::-1]
    wks_since_cross = recent.apply(lambda c: int(np.argmax(c.values)) if c.any() else np.nan)
    # weeks in current stage
    cur = st.iloc[-1]
    same = st.eq(cur, axis=1)[::-1]
    run = same.apply(lambda c: int(np.argmin(c.values)) if not c.all() else len(c))

    df = pd.DataFrame({
        "close": close.iloc[-1],
        "chg_1w_pct": (w_last / wk.iloc[-2] - 1) * 100,
        "ret_3m_pct": (close.iloc[-1] / close.iloc[-64] - 1) * 100,
        "ret_12m_pct": (close.iloc[-1] / close.iloc[-253] - 1) * 100 if len(close) > 252 else np.nan,
        "rs_score": score * 100,
        "rs_rank": rank.reindex(close.columns),
        "rank_periods": periods,
        "mrs": mrs_now,
        "mrs_chg_4w": mrs_now - mrs_4,
        "mrs_cross_wks": wks_since_cross,
        "stage_num": cur,
        "weeks_in_stage": run.where(cur.notna()),
        "ma30w": ma.iloc[-1],
        "ma30w_slope_pct": slope.iloc[-1],
        "pct_above_ma30w": (w_last / ma.iloc[-1] - 1) * 100,
        "pct_from_52w_high": (close.iloc[-1] / hi52 - 1) * 100,
        "history_days": close.notna().sum(),
    })
    df["quadrant"] = [quadrant(a, b) for a, b in zip(df.mrs, df.mrs_chg_4w)]
    df["stage"] = df.stage_num.map(STAGE_NAME)
    df.loc[df.index == BENCH, ["mrs", "mrs_chg_4w", "quadrant"]] = np.nan
    df = df.join(meta.set_index("symbol")[["name", "kind", "industry", "source"]])
    df.index.name = "symbol"
    return df


def shortlist(snap: pd.DataFrame, min_rank=80, max_ext=15.0, max_off_high=15.0, cross_weeks=4):
    """The deck's weekly scan (step 3) plus the step 4 and 'don't chase' checks."""
    s = snap[snap.kind == "stock"]
    cond = (
        (s.stage_num == 2)
        & ((s.mrs > 0) | (s.mrs_cross_wks <= cross_weeks))
        & (s.rs_rank >= min_rank)
        & (s.pct_above_ma30w <= max_ext)
        & (s.pct_from_52w_high >= -max_off_high)
    )
    return s[cond].sort_values("rs_rank", ascending=False)


def big_moves(close: pd.DataFrame, days=400, thresh=0.30) -> pd.DataFrame:
    """One-day moves larger than 30% in recent data: often a demerger or other corporate action
    that the price history is not adjusted for, so the RS readings for that stock need a check."""
    r = close.iloc[-days:].pct_change(fill_method=None)
    m = r.where(r.abs() > thresh).stack().dropna()
    out = m.rename("one_day_move_pct").mul(100).round(1).reset_index()
    out.columns = ["date", "symbol", "one_day_move_pct"]
    return out


def series_for(close: pd.DataFrame, symbol: str) -> pd.DataFrame:
    wk = weekly(close[[symbol, BENCH]] if symbol != BENCH else close[[BENCH]])
    out = pd.DataFrame({"close": wk[symbol]})
    out["ma30w"] = wk[symbol].rolling(30, min_periods=30).mean()
    if symbol != BENCH:
        out["mrs"] = mansfield(wk)[symbol]
    st, _, _ = stage_frame(wk[[symbol]])
    out["stage"] = st[symbol]
    return out
