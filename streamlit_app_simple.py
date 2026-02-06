import streamlit as st
import pandas as pd
import numpy as np
from datetime import datetime
import plotly.express as px
import plotly.graph_objects as go

# ============================================================
# PAGE CONFIG
# ============================================================

st.set_page_config(
    page_title="Real-Time Crypto Microstructure Dashboard",
    page_icon="📊",
    layout="wide",
)

# ============================================================
# BINANCE DARK THEME (CSS)
# ============================================================

st.markdown(
    """

<div style="text-align:left; padding-bottom:10px;">
        <img src="https://upload.wikimedia.org/wikipedia/commons/1/12/Binance_logo.svg"
             width="180">
</div>

<style>

/* ============================= */
/* INPUT TEXT VISIBILITY FIX     */
/* ============================= */

/* Text inside input boxes */
input, textarea {
    color: #EAEAEA !important;          /* Visible text */
    background-color: #1E1E1E !important;
}

/* Placeholder text */
input::placeholder, textarea::placeholder {
    color: #9AA0A6 !important;           /* Soft gray */
    opacity: 1 !important;
}

/* Streamlit BaseWeb input wrapper */
div[data-baseweb="input"] input {
    color: #EAEAEA !important;
}

/* When focused */
input:focus, textarea:focus {
    border-color: #3B82F6 !important;    /* Blue highlight */
    box-shadow: 0 0 0 1px #3B82F6 !important;
}

/* Disabled inputs */
input:disabled {
    color: #777 !important;
    background-color: #2A2A2A !important;
}



/* ---- REMOVE STREAMLIT WHITE TOP BAR ---- */
header[data-testid="stHeader"] {
    background: rgba(0,0,0,0) !important;
    height: 0px !important;
}

/* Remove extra top padding Streamlit adds */
.stApp {
    padding-top: 0px !important;
    margin-top: 0px !important;
}

/* Also remove footer (optional, cleaner look) */
footer {
    visibility: hidden;
    height: 0px;
}

/* Prevent iframe gap on some browsers */
iframe {
    border: none !important;
}


:root{
  --bg:#0b0e11;
  --panel:#161a1e;
  --panel2:#1e2329;
  --border:#2b3139;
  --text:#eaecef;
  --muted:#b7bdc6;
  --muted2:#848e9c;
  --yellow:#f0b90b;
  --green:#0ecb81;
  --red:#f6465d;
  --orange:#ff8a00;
  --blue:#1e90ff;
}

body { background: var(--bg) !important; }
.stApp { background: var(--bg) !important; color: var(--text) !important; }

section[data-testid="stSidebar"]{
  background: var(--panel) !important;
  border-right: 1px solid var(--border);
}
section[data-testid="stSidebar"] *{ color: var(--text) !important; }

* { font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Arial; }
h1,h2,h3 { color: var(--text) !important; letter-spacing: 0.4px; }
p,li,span,div { color: var(--text) !important; }
small, .stCaption, label { color: var(--muted) !important; }

/* KPI cards */
div[data-testid="stVerticalBlock"] > div:has(> div[data-testid="stMetric"]) {
  background: var(--panel2);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 14px 14px 6px 14px;
}

/* Tabs */
.stTabs [data-baseweb="tab"]{
  background: transparent;
  border-bottom: 2px solid transparent;
  color: var(--muted);
  padding: 10px 12px;
}
.stTabs [aria-selected="true"]{
  border-bottom: 2px solid var(--yellow) !important;
  color: var(--text) !important;
}

/* ===== Selectbox / dropdown dark theme (fix white-on-white) ===== */
div[data-baseweb="select"] > div {
  background-color: var(--panel2) !important;
  border: 1px solid var(--border) !important;
  color: var(--text) !important;
}
div[data-baseweb="select"] span { color: var(--text) !important; }
div[data-baseweb="select"] input { color: var(--text) !important; }

/* Dropdown menu */
div[data-baseweb="popover"] {
  background-color: var(--panel2) !important;
  border: 1px solid var(--border) !important;
}
ul[role="listbox"] { background-color: var(--panel2) !important; }
li[role="option"] {
  color: var(--text) !important;
  background-color: var(--panel2) !important;
}
li[role="option"]:hover { background-color: #2b3139 !important; }
</style>
""",
    unsafe_allow_html=True,
)

# ============================================================
# AUTO REFRESH
# ============================================================

try:
    from streamlit_autorefresh import st_autorefresh
    st_autorefresh(interval=5_000, key="refresh_5s")
except Exception:
    pass

# ============================================================
# HELPERS
# ============================================================

def safe_load_parquet(path: str, label: str) -> pd.DataFrame:
    try:
        return pd.read_parquet(path)
    except Exception as e:
        st.error(f"Failed to load **{label}**")
        st.code(str(e))
        st.caption(f"Path: {path}")
        st.stop()

def normalize_ts(series: pd.Series) -> pd.Series:
    if np.issubdtype(series.dtype, np.datetime64):
        return pd.to_datetime(series)

    if np.issubdtype(series.dtype, np.number):
        s = series.astype("float64")
        if s.dropna().empty:
            return pd.to_datetime(series, errors="coerce")
        sample = float(s.dropna().iloc[-1])
        unit = "ms" if sample > 1e12 else "s"
        return pd.to_datetime(series, unit=unit, errors="coerce")

    return pd.to_datetime(series, errors="coerce")

def dedupe_cols(cols):
    return list(dict.fromkeys(cols))

def classify_regime(vol: float, trades: float) -> str:
    """
    Heuristic regime labels based on your plotted features.
    If your data scale differs, tune thresholds slightly.
    """
    if pd.isna(vol) or pd.isna(trades):
        return "Stable Market"

    # calm
    if vol < 0.01 and trades >= 15:
        return "Stable Market"

    # mild variability
    if 0.01 <= vol < 0.05:
        return "Transition"

    # stress
    if vol >= 0.05 and trades >= 30:
        return "High-Volatility Event"

    if vol >= 0.05 and trades < 30:
        return "Low-Liquidity Shock"

    return "Stable Market"

def signal_from_prob(p: float, bull_thr: float, bear_thr: float) -> str:
    if p >= bull_thr:
        return "BULLISH"
    if p <= bear_thr:
        return "BEARISH"
    return "NEUTRAL"

def pick_thresholds_by_regime(regime: str):
    # Optional: stricter thresholds in stress regimes
    if regime in ("High-Volatility Event", "Low-Liquidity Shock"):
        return 0.65, 0.35
    if regime == "Transition":
        return 0.62, 0.38
    return 0.58, 0.42

def dark_plotly_table(df: pd.DataFrame, title: str, height: int = 420):
    header_fill = "#1e2329"
    cell_fill = "#0b0e11"
    border = "#2b3139"
    text = "#eaecef"
    muted = "#b7bdc6"

    fig = go.Figure(
        data=[
            go.Table(
                header=dict(
                    values=[f"<b>{c}</b>" for c in df.columns],
                    fill_color=header_fill,
                    line_color=border,
                    font=dict(color=text, size=12),
                    align="left",
                    height=32,
                ),
                cells=dict(
                    values=[df[c].tolist() for c in df.columns],
                    fill_color=cell_fill,
                    line_color=border,
                    font=dict(color=muted, size=11),
                    align="left",
                    height=26,
                ),
            )
        ]
    )
    fig.update_layout(
        title=title,
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=10, t=45, b=10),
        height=height,
    )
    st.plotly_chart(fig, width="stretch")


def interpret_box(options: dict, key: str):
    choice = st.selectbox("How to interpret", list(options.keys()), key=key)
    st.info(options[choice])

# ============================================================
# SIDEBAR
# ============================================================

st.sidebar.markdown("## ⚙️ Controls")

DEFAULT_BASE = "/home/osbdet/notebooks/Group Project II"
BASE = st.sidebar.text_input("Base folder (parquet location)", value=DEFAULT_BASE)

cluster_path = f"{BASE}/cluster_stats.parquet"
pred_path = f"{BASE}/price_direction_BTCUSDT.parquet"

st.sidebar.markdown("---")
st.sidebar.markdown("### ML Signal Settings")

smoothing_window = st.sidebar.slider("Smoothing window (trades)", 10, 200, 50, 10)
use_regime_aware = st.sidebar.toggle("Regime-aware thresholds", value=False)

bull_thr_manual = st.sidebar.slider("Bullish threshold", 0.50, 0.90, 0.60, 0.05)
bear_thr_manual = st.sidebar.slider("Bearish threshold", 0.10, 0.50, 0.40, 0.05)

# ============================================================
# HEADER
# ============================================================

st.markdown("## Real-Time Crypto Microstructure Dashboard")
st.caption(
    f"Last refreshed: **{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}**  •  Auto-refresh every ~5 seconds"
)

# ============================================================
# LOAD DATA
# ============================================================

cluster_df = safe_load_parquet(cluster_path, "cluster_stats.parquet")
pred_df = safe_load_parquet(pred_path, "price_direction_BTCUSDT.parquet")

# ============================================================
# CLUSTER DF: CLEAN + REGIME
# ============================================================

for c in ["price_volatility", "num_trades"]:
    if c not in cluster_df.columns:
        st.error(f"cluster_stats.parquet missing column: {c}")
        st.stop()

cluster_df["price_volatility"] = pd.to_numeric(cluster_df["price_volatility"], errors="coerce")
cluster_df["num_trades"] = pd.to_numeric(cluster_df["num_trades"], errors="coerce")

if "window_start" in cluster_df.columns:
    cluster_df["window_start"] = normalize_ts(cluster_df["window_start"])
    cluster_df = cluster_df.sort_values("window_start")

# If regime missing OR not informative, recompute
if "regime" in cluster_df.columns:
    cluster_df["regime"] = (
        cluster_df["regime"]
        .astype(str)
        .str.strip()
        .replace({"nan": np.nan, "None": np.nan, "": np.nan})
    )

need_recompute = ("regime" not in cluster_df.columns) or (
    "regime" in cluster_df.columns and cluster_df["regime"].dropna().nunique() <= 1
)
if need_recompute:
    cluster_df["regime"] = cluster_df.apply(
        lambda r: classify_regime(r.get("price_volatility"), r.get("num_trades")),
        axis=1,
    )

# ============================================================
# PRED DF: CLEAN + SMOOTH + SIGNAL
# ============================================================

if "prob_up" not in pred_df.columns:
    if "probability" in pred_df.columns:
        pred_df["prob_up"] = pred_df["probability"].apply(
            lambda v: float(v[1]) if hasattr(v, "__len__") and len(v) > 1 else np.nan
        )
    else:
        st.error("Inference parquet must contain 'prob_up' (or 'probability').")
        st.stop()

if "event_time" in pred_df.columns:
    pred_df["event_ts"] = normalize_ts(pred_df["event_time"])
elif "event_ts" in pred_df.columns:
    pred_df["event_ts"] = normalize_ts(pred_df["event_ts"])
else:
    st.error("Inference parquet missing time column: expected event_time (or event_ts).")
    st.stop()

pred_df["prob_up"] = pd.to_numeric(pred_df["prob_up"], errors="coerce")
if "price" in pred_df.columns:
    pred_df["price"] = pd.to_numeric(pred_df["price"], errors="coerce")

pred_df = pred_df.sort_values("event_ts")

pred_df["prob_up_smooth"] = pred_df["prob_up"].rolling(smoothing_window, min_periods=1).mean()

# Thresholds (manual or regime-aware)
bull_thr = bull_thr_manual
bear_thr = bear_thr_manual
last_regime = None

if use_regime_aware and not cluster_df.empty:
    last_regime = str(cluster_df["regime"].iloc[-1])
    bull_thr, bear_thr = pick_thresholds_by_regime(last_regime)

pred_df["signal"] = pred_df["prob_up_smooth"].apply(lambda p: signal_from_prob(p, bull_thr, bear_thr))

# ============================================================
# TOP KPIs — regime distribution
# ============================================================

regime_share = cluster_df["regime"].value_counts(normalize=True)

stable = float(regime_share.get("Stable Market", 0.0))
transition = float(regime_share.get("Transition", 0.0))
high_vol = float(regime_share.get("High-Volatility Event", 0.0))
low_liq = float(regime_share.get("Low-Liquidity Shock", 0.0))

colA, colB, colC, colD = st.columns(4)
colA.metric("Stable Market", f"{stable:.1%}")
colB.metric("Transition", f"{transition:.1%}")
colC.metric("High-Volatility", f"{high_vol:.1%}")
colD.metric("Low-Liquidity", f"{low_liq:.1%}")

# ============================================================
# TABS
# ============================================================

tab1, tab2 = st.tabs(["🧩 Regime Map (Microstructure)", "📈 BTC Bias (GBT)"])

# ============================================================
# TAB 1 — REGIMES
# ============================================================

with tab1:
    st.markdown("### Market Regime Classification")
    st.caption("Each point is a microstructure cluster from windowed trade behavior.")

    interpret_box(
        {
            "What does this map show?": (
                "• **X** = microstructure volatility (avg |Δprice|)\n"
                "• **Y** = trade intensity (number of trades)\n\n"
                "Clusters far right = larger micro-price swings.\n"
                "Clusters high up = lots of activity.\n"
                "Outliers often correspond to stress events."
            ),
            "What should I look out for?": (
                "Look for **new outliers** (far-right or very high).\n"
                "If **High-Vol** or **Low-Liq** become frequent, signals tend to get noisier.\n"
                "If **Stable** dominates, signals are usually more consistent."
            ),
        },
        key="interpret_regime",
    )

    plot_cluster = cluster_df.copy()
    regime_order = ["Stable Market", "Transition", "Low-Liquidity Shock", "High-Volatility Event"]

    size_col = "total_volume" if "total_volume" in plot_cluster.columns else None

    fig = px.scatter(
        plot_cluster,
        x="price_volatility",
        y="num_trades",
        color="regime",
        category_orders={"regime": regime_order},
        size=size_col,
        size_max=22,
        hover_data=[c for c in ["cluster_id", "avg_price", "total_volume"] if c in plot_cluster.columns],
        title="Market Regime Map",
    )

    # Bigger markers even if no size mapping
    fig.update_traces(marker=dict(size=12, opacity=0.9), selector=dict(mode="markers"))

    fig.update_layout(
        height=520,
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        legend_title_text="Regime",
        xaxis_title="Microstructure Volatility (avg |Δprice|)",
        yaxis_title="Number of Trades",
        margin=dict(l=20, r=20, t=60, b=20),
        font=dict(color="white"),
    )
    st.plotly_chart(fig, width="stretch")

    st.markdown("### Cluster Summary")

    view = st.selectbox(
        "Cluster view",
        [
            "All (most recent)",
            "Top volatility",
            "Top trades",
            "Top volume",
            "Stress only (High-Vol + Low-Liq)",
        ],
        index=0,
        key="cluster_view",
    )

    df_show = cluster_df.copy()
    if view == "All (most recent)":
        df_show = df_show.tail(200)
    elif view == "Top volatility":
        df_show = df_show.sort_values("price_volatility", ascending=False).head(50)
    elif view == "Top trades":
        df_show = df_show.sort_values("num_trades", ascending=False).head(50)
    elif view == "Top volume" and "total_volume" in df_show.columns:
        df_show = df_show.sort_values("total_volume", ascending=False).head(50)
    elif view == "Stress only (High-Vol + Low-Liq)":
        df_show = df_show[df_show["regime"].isin(["High-Volatility Event", "Low-Liquidity Shock"])].tail(200)

    cols = [c for c in ["cluster_id", "num_trades", "avg_price", "price_volatility", "total_volume", "regime"] if c in df_show.columns]
    df_show = df_show[cols]

    dark_plotly_table(df_show, title=f"Cluster Summary — {view}", height=420)

# ============================================================
# TAB 2 — MLlib (GBT)
# ============================================================

with tab2:
    st.markdown("### BTC Price Direction Model (GBT)")
    st.caption(
        "The model outputs **P(next trade is UP)**. We smooth probabilities to reduce microstructure noise. "
        "Signals are mapped to **BULLISH / BEARISH / NEUTRAL**."
    )

    # Dynamic KPIs
    tail_n = 200
    recent = pred_df.dropna(subset=["prob_up_smooth"]).tail(tail_n)

    latest_prob = float(recent["prob_up_smooth"].iloc[-1]) if not recent.empty else np.nan
    latest_signal = str(recent["signal"].iloc[-1]) if not recent.empty else "N/A"

    sig_dist = recent["signal"].value_counts(normalize=True) if not recent.empty else pd.Series(dtype=float)
    bull_share = float(sig_dist.get("BULLISH", 0.0))
    bear_share = float(sig_dist.get("BEARISH", 0.0))
    neut_share = float(sig_dist.get("NEUTRAL", 0.0))

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Latest P(UP) smoothed", f"{latest_prob:.3f}" if np.isfinite(latest_prob) else "N/A")
    c2.metric("Latest Signal", latest_signal)
    c3.metric(f"BULLISH (last {tail_n})", f"{bull_share:.1%}")
    c4.metric(f"BEARISH (last {tail_n})", f"{bear_share:.1%}")

    st.caption(
        f"Thresholds in use: Bullish ≥ **{bull_thr:.2f}**, Bearish ≤ **{bear_thr:.2f}**"
        + (f" • regime-aware ON (last regime: {last_regime})" if use_regime_aware else " • manual")
    )

    interpret_box(
        {
            "How to read signals": (
                "• **BULLISH**: model strongly believes next trade direction is UP.\n"
                "• **BEARISH**: model strongly believes next trade direction is DOWN.\n"
                "• **NEUTRAL**: probability is not extreme → avoid overtrading."
            ),
            "How to tune thresholds": (
                "Higher Bullish threshold → fewer but stronger bullish signals.\n"
                "Lower Bearish threshold → fewer but stronger bearish signals.\n"
                "If you see too many NEUTRAL, loosen thresholds slightly."
            ),
        },
        key="interpret_mllib",
    )

    # ============================================================
    # Graph 1 — BTC Price (separate)
    # ============================================================

    st.markdown("### BTC Price (Latest Window)")
    price_df = pred_df.sort_values("event_ts").dropna(subset=["event_ts"]).tail(600).copy()

    if "price" in price_df.columns and price_df["price"].notna().any():
        figP = go.Figure()
        figP.add_trace(go.Scatter(
            x=price_df["event_ts"],
            y=price_df["price"],
            mode="lines",
            name="BTC Price",
            line=dict(width=2, color="#eaecef"),
        ))
        figP.update_layout(
            height=360,
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            margin=dict(l=20, r=20, t=40, b=20),
            xaxis_title="Time",
            yaxis_title="Price",
            font=dict(color="white"),
            yaxis=dict(gridcolor="rgba(255,255,255,0.12)"),
        )
        st.plotly_chart(figP, width="stretch")
    else:
        st.info("Price chart needs `price` in the inference parquet output.")

    # ============================================================
    # Graph 2 — P(UP) smoothed (separate)
    # ============================================================

    st.markdown("### Model Bias: P(UP) Smoothed (Latest Window)")
    prob_df = pred_df.sort_values("event_ts").dropna(subset=["event_ts", "prob_up_smooth"]).tail(600).copy()

    figU = go.Figure()
    figU.add_trace(go.Scatter(
        x=prob_df["event_ts"],
        y=prob_df["prob_up_smooth"],
        mode="lines",
        name="P(UP) smoothed",
        line=dict(width=3, color="#f0b90b"),  # Binance yellow
    ))

    # thresholds
    figU.add_hline(
        y=bull_thr,
        line_dash="dash",
        line_color="rgba(255,255,255,0.55)",
        annotation_text="Bullish thr",
        annotation_font_color="white",
        opacity=0.8,
    )
    figU.add_hline(
        y=bear_thr,
        line_dash="dash",
        line_color="rgba(255,255,255,0.55)",
        annotation_text="Bearish thr",
        annotation_font_color="white",
        opacity=0.8,
    )

    figU.update_layout(
        height=360,
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=20, r=20, t=40, b=20),
        xaxis_title="Time",
        yaxis_title="P(UP)",
        yaxis=dict(range=[0, 1], gridcolor="rgba(255,255,255,0.12)"),
        font=dict(color="white"),
        legend=dict(orientation="h", font=dict(color="white")),
    )
    st.plotly_chart(figU, width="stretch")

    # ============================================================
    # Dark table — Latest model signals (Plotly)
    # ============================================================

    st.markdown("### Latest Model Signals (Dark Table)")

    base_cols = ["event_ts", "prob_up", "prob_up_smooth", "signal"]
    if "price" in pred_df.columns:
        base_cols = ["event_ts", "price"] + base_cols

    table_cols = dedupe_cols([c for c in base_cols if c in pred_df.columns])
    df_sig = pred_df.tail(200)[table_cols].copy()

    # Make it nicer
    if "event_ts" in df_sig.columns:
        df_sig["event_ts"] = df_sig["event_ts"].dt.strftime("%Y-%m-%d %H:%M:%S")
    for c in ["prob_up", "prob_up_smooth"]:
        if c in df_sig.columns:
            df_sig[c] = df_sig[c].astype(float).round(4)
    if "price" in df_sig.columns:
        df_sig["price"] = pd.to_numeric(df_sig["price"], errors="coerce").round(2)

    dark_plotly_table(df_sig, title="Latest Model Signals", height=520)
