"""RS Rank and Stage dashboard for Nifty indices and NSE 500 stocks.

Run:  streamlit run app.py
"""
import io
import os

import altair as alt
import pandas as pd
import streamlit as st

import rs
import upload

HERE = os.path.dirname(os.path.abspath(__file__))
DISCLAIMER = ("Investment in securities market are subject to market risks. "
              "Please consult with a SEBI Registered Investment Advisor before investing.")
QUAD_COLORS = {"Leading": "#2e7d32", "Weakening": "#f9a825", "Improving": "#1565c0", "Lagging": "#c62828"}
STAGE_COLORS = {"Stage 1 (basing)": "#90a4ae", "Stage 2 (advancing)": "#2e7d32",
                "Stage 3 (topping)": "#f9a825", "Stage 4 (declining)": "#c62828"}

st.set_page_config(page_title="RS Rank and Stage", layout="wide")


DATA_FILE = os.path.join(HERE, "data", "daily_close.csv.gz")
UPLOAD_HELP = """Drop in one or more files and every table and chart recalculates. No login is needed.

- NSE equity bhavcopy (the daily CM bhavcopy, CSV or ZIP) for stock closes
- NSE index closing file (ind_close_all_DDMMYYYY.csv) for Nifty 50 and the sector indices
- or your own CSV with columns date, symbol, close, or a table with dates down the side and symbols across

Upload the index file for every day you add, because RS needs the Nifty 50 close."""


@st.cache_data
def read_base(mtime):
    close = pd.read_csv(DATA_FILE, index_col=0, parse_dates=True)
    meta = pd.read_csv(os.path.join(HERE, "data", "meta.csv"))
    return close, meta


@st.cache_data
def compute(key, _close, meta):
    return rs.snapshot(_close, meta), rs.big_moves(_close)


@st.cache_data
def as_gzip_csv(key, _close):
    buf = io.BytesIO()
    _close.to_csv(buf, compression={"method": "gzip", "mtime": 0}, float_format="%.4f")
    return buf.getvalue()


base_close, meta = read_base(os.path.getmtime(DATA_FILE))
close, key = base_close, f"base-{os.path.getmtime(DATA_FILE)}"

with st.sidebar:
    st.header("Update prices")
    st.caption(UPLOAD_HELP)
    files = st.file_uploader("Price files", type=["csv", "gz", "zip", "txt"], accept_multiple_files=True)
    if files:
        sig = tuple((f.name, f.size) for f in files)
        if st.session_state.get("upload_sig") != (key, sig):
            new, report = upload.read_uploads([(f.name, f.getvalue()) for f in files], set(meta.symbol))
            merged, notes = upload.merge(base_close, new, rs.BENCH)
            st.session_state.update(upload_sig=(key, sig), merged=merged, report=report + notes)
        close, key = st.session_state.merged, f"upload-{hash((key, sig))}"
        for line in st.session_state.report:
            st.write("- " + line)
        if st.button("Save as the dashboard's data", type="primary",
                     help="Keeps the uploaded prices after you close the app. The old file is kept as a backup."):
            if os.path.exists(DATA_FILE):
                os.replace(DATA_FILE, DATA_FILE.replace(".csv.gz", ".backup.csv.gz"))
            with open(DATA_FILE, "wb") as fh:
                fh.write(as_gzip_csv(key, close))
            st.session_state.pop("upload_sig", None)
            st.cache_data.clear()
            st.success("Saved. You can remove the uploaded files now.")
    st.download_button("Download all prices", as_gzip_csv(key, close),
                       file_name=f"daily_close_{close.index[-1]:%Y%m%d}.csv.gz",
                       help="A copy of every close the dashboard is using. Upload it again later to pick up where you left off.")

snap, moves = compute(key, close, meta)
asof = close.index[-1]
idx = snap[snap.kind != "stock"].copy()
stk = snap[snap.kind == "stock"].copy()
flagged = set(moves.symbol)

# ---------- header ----------
st.title("RS Rank and Stage: Nifty indices and NSE 500")
st.caption(f"Data as of **{asof:%d %b %Y}** (daily closes). "
           f"{len(stk)} Nifty 500 stocks and {len(idx)} Nifty indices. "
           "Mansfield RS is measured against Nifty 50.")
st.warning(DISCLAIMER)

nifty = snap.loc[rs.BENCH]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Nifty 50", f"{nifty.close:,.2f}", f"{nifty.chg_1w_pct:+.2f}% this week")
c2.metric("Nifty 50 stage", nifty.stage or "n/a",
          f"30-week average {nifty.ma30w_slope_pct:+.2f}% over 4 weeks", delta_color="off")
share2 = (stk.stage_num == 2).mean() * 100
share4 = (stk.stage_num == 4).mean() * 100
c3.metric("NSE 500 in Stage 2", f"{share2:.0f}%", f"{share4:.0f}% in Stage 4", delta_color="off")
c4.metric("NSE 500 with RS above 0", f"{(stk.mrs > 0).mean() * 100:.0f}%",
          f"{(stk.rs_rank >= 80).sum()} stocks with RS Rank 80+", delta_color="off")
if nifty.stage_num == 4:
    st.error("Nifty 50 is in Stage 4. The weekly routine says: plan no new buys this week.")

tab_idx, tab_stk, tab_short, tab_chart, tab_method = st.tabs(
    ["Nifty indices", "NSE 500 stocks", "Weekly shortlist", "Chart", "How it's calculated"])


COLCFG = {
    "rs_rank": st.column_config.ProgressColumn("RS Rank", min_value=1, max_value=99, format="%d"),
    "mrs": st.column_config.NumberColumn("Mansfield RS", format="%.1f"),
    "mrs_chg_4w": st.column_config.NumberColumn("RS change 4w", format="%+.1f"),
    "quadrant": "RS quadrant",
    "stage": "Stage",
    "weeks_in_stage": st.column_config.NumberColumn("Weeks in stage", format="%d"),
    "close": st.column_config.NumberColumn("Close", format="%.2f"),
    "chg_1w_pct": st.column_config.NumberColumn("1w %", format="%+.1f"),
    "ret_3m_pct": st.column_config.NumberColumn("3m %", format="%+.1f"),
    "ret_12m_pct": st.column_config.NumberColumn("12m %", format="%+.1f"),
    "pct_above_ma30w": st.column_config.NumberColumn("% vs 30w avg", format="%+.1f"),
    "ma30w_slope_pct": st.column_config.NumberColumn("30w avg slope 4w %", format="%+.2f"),
    "pct_from_52w_high": st.column_config.NumberColumn("% from 52w high", format="%+.1f"),
    "mrs_cross_wks": st.column_config.NumberColumn("Weeks since RS crossed 0", format="%d"),
    "industry": "Industry",
    "name": "Name",
    "note": "Note",
}


def notes(df):
    out = []
    for sym, row in df.iterrows():
        n = []
        if row.get("rank_periods", 4) < 4:
            n.append("Partial RS Rank (under 12 months of data)")
        if sym in flagged:
            n.append("Big one-day move: check for a corporate action")
        out.append("; ".join(n))
    return pd.Series(out, index=df.index, dtype=str)


# ---------- indices ----------
with tab_idx:
    st.subheader("Sector and broad indices against Nifty 50")
    st.caption("Weekly routine step 2: focus on the 3 or 4 sectors with RS above 0 and rising (Leading).")
    left, right = st.columns([3, 2])
    with left:
        show = idx.sort_values("rs_rank", ascending=False)
        st.dataframe(show[["name", "kind", "rs_rank", "mrs", "mrs_chg_4w", "quadrant", "stage", "weeks_in_stage",
                           "pct_above_ma30w", "ret_3m_pct", "ret_12m_pct"]],
                     column_config={**COLCFG, "kind": "Type"}, width="stretch", height=600)
    with right:
        q = idx.dropna(subset=["mrs"]).reset_index()
        base = alt.Chart(q).encode(
            x=alt.X("mrs:Q", title="Mansfield RS (above 0 = beating Nifty 50)"),
            y=alt.Y("mrs_chg_4w:Q", title="Change in RS over 4 weeks"),
        )
        pts = base.mark_circle(size=90).encode(
            color=alt.Color("quadrant:N", scale=alt.Scale(domain=list(QUAD_COLORS), range=list(QUAD_COLORS.values())),
                            legend=alt.Legend(orient="bottom", title=None)),
            tooltip=["name", alt.Tooltip("mrs:Q", format=".1f"), alt.Tooltip("mrs_chg_4w:Q", format="+.1f"),
                     "stage", alt.Tooltip("rs_rank:Q", format=".0f")])
        labels = base.mark_text(align="left", dx=6, fontSize=10).encode(text="name:N")
        rules = alt.Chart(pd.DataFrame({"v": [0]})).mark_rule(color="#888")
        st.altair_chart(pts + labels + rules.encode(x="v:Q") + rules.encode(y="v:Q"),
                        width="stretch")
        st.caption("Top right Leading, bottom right Weakening, top left Improving, bottom left Lagging.")

# ---------- stocks ----------
with tab_stk:
    st.subheader("NSE 500 stocks: RS Rank and Stage")
    f1, f2, f3, f4 = st.columns([2, 2, 2, 1])
    stages = f1.multiselect("Stage", list(STAGE_COLORS), default=[])
    quads = f2.multiselect("RS quadrant", list(QUAD_COLORS), default=[])
    inds = f3.multiselect("Industry", sorted(stk.industry.dropna().unique()), default=[])
    min_rank = f4.number_input("Min RS Rank", 1, 99, 1)
    search = st.text_input("Find a symbol", "").strip().upper()
    v = stk.copy()
    if stages:
        v = v[v.stage.isin(stages)]
    if quads:
        v = v[v.quadrant.isin(quads)]
    if inds:
        v = v[v.industry.isin(inds)]
    v = v[v.rs_rank.fillna(0) >= min_rank]
    if search:
        v = v[v.index.str.contains(search, regex=False)]
    v["note"] = notes(v)
    st.caption(f"{len(v)} stocks shown")
    st.dataframe(v.sort_values("rs_rank", ascending=False)[
        ["industry", "close", "rs_rank", "mrs", "mrs_chg_4w", "quadrant", "stage", "weeks_in_stage",
         "pct_above_ma30w", "pct_from_52w_high", "ret_3m_pct", "ret_12m_pct", "note"]],
        column_config=COLCFG, width="stretch", height=560)
    st.download_button("Download this table (CSV)", v.to_csv().encode(), f"nse500_rs_stage_{asof:%Y%m%d}.csv")

    a, b = st.columns(2)
    with a:
        sc = stk.stage.value_counts().rename_axis("stage").reset_index(name="stocks")
        st.altair_chart(alt.Chart(sc).mark_bar().encode(
            x=alt.X("stocks:Q", title="Stocks"), y=alt.Y("stage:N", title=None, sort=list(STAGE_COLORS)),
            color=alt.Color("stage:N", scale=alt.Scale(domain=list(STAGE_COLORS), range=list(STAGE_COLORS.values())),
                            legend=None), tooltip=["stage", "stocks"]).properties(title="Stocks by stage", height=220),
            width="stretch")
    with b:
        g = stk.groupby("industry").agg(stocks=("rs_rank", "size"), median_rs_rank=("rs_rank", "median"),
                                        pct_stage2=("stage_num", lambda s: (s == 2).mean() * 100)).reset_index()
        g = g.sort_values("median_rs_rank", ascending=False)
        st.markdown("**Industries by median RS Rank**")
        st.dataframe(g, hide_index=True, width="stretch", height=260, column_config={
            "industry": "Industry", "stocks": "Stocks",
            "median_rs_rank": st.column_config.NumberColumn("Median RS Rank", format="%.0f"),
            "pct_stage2": st.column_config.NumberColumn("% in Stage 2", format="%.0f%%")})

# ---------- shortlist ----------
with tab_short:
    st.subheader("Weekly shortlist from the class routine")
    st.caption("Step 3: price above a rising 30-week average (Stage 2), RS above 0 or a cross above 0 in the "
               "last 4 weeks, RS Rank 80+. Step 4 and the entry rules: within 15% of the 52-week high and "
               "no more than 15% above the 30-week average. Then open each chart and pick the best 5 to 10.")
    s1, s2, s3 = st.columns(3)
    mr = s1.slider("Min RS Rank", 50, 99, 80)
    ext = s2.slider("Max % above 30-week average", 5, 40, 15)
    off = s3.slider("Max % below 52-week high", 5, 40, 15)
    sl = rs.shortlist(snap, min_rank=mr, max_ext=ext, max_off_high=off)
    sl = sl.assign(note=notes(sl))
    if nifty.stage_num == 4:
        st.error("Nifty 50 is in Stage 4, so the routine plans no new buys this week.")
    st.caption(f"{len(sl)} stocks pass. Leading sector indices this week: "
               + ", ".join(idx[(idx.quadrant == "Leading") & (idx.kind == "sector")]
                           .sort_values("rs_rank", ascending=False).name) )
    st.dataframe(sl[["industry", "close", "rs_rank", "mrs", "mrs_cross_wks", "quadrant", "stage", "weeks_in_stage",
                     "pct_above_ma30w", "pct_from_52w_high", "note"]],
                 column_config=COLCFG, width="stretch", height=520)
    st.caption("Educational screen, not a recommendation. " + DISCLAIMER)

# ---------- chart ----------
with tab_chart:
    opts = [rs.BENCH] + sorted(idx.index.drop(rs.BENCH)) + sorted(stk.index)
    sym = st.selectbox("Index or stock", opts, index=opts.index("KOTAKBANK") if "KOTAKBANK" in opts else 0)
    yrs = st.radio("Period", [1, 2, 3, 5], index=1, horizontal=True, format_func=lambda y: f"{y} years")
    ser = rs.series_for(close, sym).dropna(subset=["close"])
    ser = ser[ser.index >= ser.index[-1] - pd.DateOffset(years=yrs)].reset_index(names="week")
    r = snap.loc[sym]
    st.markdown(f"**{r['name']}** · {r.stage or 'Stage n/a'} for {r.weeks_in_stage:.0f} weeks · "
                f"RS Rank {r.rs_rank:.0f} · Mansfield RS {r.mrs:+.1f} ({r.quadrant})"
                if sym != rs.BENCH else f"**Nifty 50** · {r.stage}")
    price = alt.Chart(ser).encode(x=alt.X("week:T", title=None))
    pl = price.mark_line(color="#263238").encode(y=alt.Y("close:Q", title="Weekly close", scale=alt.Scale(zero=False)),
                                                 tooltip=[alt.Tooltip("week:T"), alt.Tooltip("close:Q", format=",.2f")])
    ml = price.mark_line(color="#1565c0", strokeDash=[5, 3]).encode(y="ma30w:Q")
    st.altair_chart((pl + ml).properties(height=320, title="Weekly close and 30-week average (dashed)"),
                    width="stretch")
    if sym != rs.BENCH:
        m = ser.dropna(subset=["mrs"]).assign(side=lambda d: d.mrs.ge(0).map({True: "above 0", False: "below 0"}))
        bars = alt.Chart(m).mark_bar().encode(
            x=alt.X("week:T", title=None), y=alt.Y("mrs:Q", title="Mansfield RS"),
            color=alt.Color("side:N", scale=alt.Scale(domain=["above 0", "below 0"], range=["#2e7d32", "#c62828"]),
                            legend=None),
            tooltip=[alt.Tooltip("week:T"), alt.Tooltip("mrs:Q", format="+.1f")])
        st.altair_chart(bars.properties(height=200, title="Mansfield RS against Nifty 50"), width="stretch")
    if sym in flagged:
        st.warning("This series has a one-day move above 30% in the last 400 days: "
                   + ", ".join(f"{d:%d %b %Y} ({x:+.0f}%)" for d, x in
                               moves[moves.symbol == sym][["date", "one_day_move_pct"]].values)
                   + ". If that was a demerger or another corporate action, the readings may be off.")

# ---------- method ----------
with tab_method:
    st.markdown(rs.__doc__)
    st.markdown(f"""
**Data**: daily closes from 1 Jul 2021 to {asof:%d %b %Y}. The bundled history came from Zerodha Kite up to
11 Dec 2026; later days come from the files uploaded in the sidebar. The Nifty 500 list is NSE's
constituent file as of 13 Dec 2026; 491 of its 500 names are here. Three REITs and Sterlite
Technologies are not in Kite's NSE equity list, and four Vedanta demerger companies and Urban Company
have too little clean history. Stocks listed after mid-2025 were built from hourly candles, so their
closes before the last day can differ slightly from the official close.

**Refresh**: upload NSE's daily bhavcopy and index closing files in the sidebar (see README.md).
""")
    if len(moves):
        st.markdown("**Big one-day moves in the last 400 days** (check for demergers or other corporate actions):")
        st.dataframe(moves, hide_index=True)
    st.info(DISCLAIMER)

st.divider()
st.caption(DISCLAIMER)
