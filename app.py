"""
app.py — Corporate Credit Analysis Dashboard (Streamlit entry point).

Launch with:
    streamlit run app.py

Architecture
------------
1. Sidebar      — ticker inputs + "Run Analysis" trigger
2. Data layer   — fetcher → ratios / peers / stress (all computed on demand)
3. Display layer — 4 tabs: Financials / Credit Ratios / Peer Benchmark / Credit Memo
4. Export layer  — openpyxl workbook with one sheet per analytical section
"""

import io
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import streamlit as st
from openpyxl import Workbook
from openpyxl.styles import (
    Alignment, Border, Font, PatternFill, Side
)
from openpyxl.utils import get_column_letter

from src.fetcher import fetch_ticker_data
from src.ratios  import compute_ratios, format_ratio, RATIO_FORMAT
from src.peers   import (
    build_formatted_peer_table,
    build_peer_table,
    build_signal_table,
    traffic_light,
    BENCHMARK_RATIOS,
    THRESHOLDS,
)
from src.stress  import run_stress_test, stress_chart_data


# ── Page configuration ────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Corporate Credit Analysis",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Minimal global CSS: tighten metric cards, fix emoji column width
st.markdown(
    """
    <style>
    div[data-testid="metric-container"] { background:#f8f9fa; border-radius:6px; padding:8px; }
    thead tr th { background-color: #1f3864 !important; color: white !important; }
    </style>
    """,
    unsafe_allow_html=True,
)


# ── Sidebar ───────────────────────────────────────────────────────────────────

st.sidebar.image(
    "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4f/BNP_Paribas.svg/200px-BNP_Paribas.svg.png",
    width=140,
)
st.sidebar.title("Credit Analysis Tool")
st.sidebar.markdown("---")

main_ticker: str = st.sidebar.text_input(
    "Main Company Ticker",
    value="SW",
    help="Yahoo Finance ticker symbol (e.g. SW, PKG, 7203.T)",
).strip().upper()

peers_raw: str = st.sidebar.text_input(
    "Peer Tickers (comma-separated)",
    value="IP,MNDI.L,PKG,SLGN",
    help="Separate multiple tickers with commas",
)
peer_tickers: list[str] = [t.strip().upper() for t in peers_raw.split(",") if t.strip()]

st.sidebar.markdown("---")
run_button: bool = st.sidebar.button("🚀  Run Analysis", use_container_width=True)

st.sidebar.markdown(
    """
    ---
    **Data:** Yahoo Finance via `yfinance`
    **Coverage:** Last 3 reported fiscal years
    **Ratios:** Investment-grade credit thresholds
    """
)


# ── Main title ────────────────────────────────────────────────────────────────

st.title("📊 Corporate Credit Analysis Dashboard")
st.caption(
    f"Main company: **{main_ticker}** · Peers: {', '.join(peer_tickers)}"
)

if not run_button:
    st.info(
        "Configure the tickers in the sidebar and click **🚀 Run Analysis** to begin.\n\n"
        "All data is fetched live from Yahoo Finance — no static files required."
    )
    st.stop()


# ═════════════════════════════════════════════════════════════════════════════
# DATA FETCHING
# ═════════════════════════════════════════════════════════════════════════════

total_tickers = 1 + len(peer_tickers)

with st.spinner("Fetching financial data from Yahoo Finance…"):
    progress_bar = st.progress(0, text=f"Fetching {main_ticker}…")

    main_data: dict = fetch_ticker_data(main_ticker)
    progress_bar.progress(
        int(100 / total_tickers),
        text=f"✓ {main_ticker} — fetching peers…",
    )

    peers_data: list[dict] = []
    for idx, peer in enumerate(peer_tickers, start=1):
        progress_bar.progress(
            int((idx + 1) * 100 / total_tickers),
            text=f"Fetching {peer}…",
        )
        peers_data.append(fetch_ticker_data(peer))

    progress_bar.empty()

# ── Aggregate warnings ────────────────────────────────────────────────────────
all_warnings: list[str] = main_data["warnings"][:]
for pd_ in peers_data:
    all_warnings.extend(pd_["warnings"])

if all_warnings:
    with st.expander(f"⚠️  Data warnings ({len(all_warnings)})", expanded=False):
        for w in all_warnings:
            st.warning(w, icon="⚠️")

# ── Pre-compute all analytical outputs ───────────────────────────────────────
main_ratios: pd.DataFrame   = compute_ratios(main_data)
stress_df:   pd.DataFrame   = run_stress_test(main_data)
peer_fmt_df: pd.DataFrame   = build_formatted_peer_table(main_data, peers_data)
peer_raw_df: pd.DataFrame   = build_peer_table(main_data, peers_data)
signal_df:   pd.DataFrame   = build_signal_table(main_data, peers_data)


# ═════════════════════════════════════════════════════════════════════════════
# EXCEL EXPORT HELPER  (defined before tabs so the button can call it)
# ═════════════════════════════════════════════════════════════════════════════

# Reusable style constants
_HEADER_FILL   = PatternFill("solid", fgColor="1F3864")
_HEADER_FONT   = Font(bold=True, color="FFFFFF", size=11)
_SUBHEAD_FILL  = PatternFill("solid", fgColor="D6E4F0")
_SUBHEAD_FONT  = Font(bold=True, color="1F3864", size=10)
_BORDER_SIDE   = Side(style="thin", color="BFBFBF")
_THIN_BORDER   = Border(
    left=_BORDER_SIDE, right=_BORDER_SIDE,
    top=_BORDER_SIDE,  bottom=_BORDER_SIDE,
)
_GREEN_FILL  = PatternFill("solid", fgColor="C6EFCE")
_YELLOW_FILL = PatternFill("solid", fgColor="FFEB9C")
_RED_FILL    = PatternFill("solid", fgColor="FFC7CE")
_CENTER      = Alignment(horizontal="center", vertical="center", wrap_text=True)
_LEFT        = Alignment(horizontal="left",   vertical="center")


def _write_header(ws, row: int, col: int, text: str, span: int = 1) -> None:
    """Write a dark-blue header cell (optionally merged across *span* columns)."""
    cell = ws.cell(row=row, column=col, value=text)
    cell.font      = _HEADER_FONT
    cell.fill      = _HEADER_FILL
    cell.alignment = _CENTER
    cell.border    = _THIN_BORDER
    if span > 1:
        ws.merge_cells(
            start_row=row, start_column=col,
            end_row=row,   end_column=col + span - 1,
        )


def _write_subheader(ws, row: int, col: int, text: str) -> None:
    """Write a light-blue subheader cell."""
    cell = ws.cell(row=row, column=col, value=text)
    cell.font      = _SUBHEAD_FONT
    cell.fill      = _SUBHEAD_FILL
    cell.alignment = _CENTER
    cell.border    = _THIN_BORDER


def _write_cell(ws, row: int, col: int, value, number_fmt: str = "General") -> None:
    """Write a plain data cell with a thin border."""
    cell = ws.cell(row=row, column=col, value=value)
    cell.border       = _THIN_BORDER
    cell.alignment    = _CENTER
    cell.number_format = number_fmt


def _autofit(ws, min_width: int = 10, max_width: int = 40) -> None:
    """Set each column width to the maximum content length (approximate)."""
    for col_cells in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col_cells[0].column)
        for cell in col_cells:
            try:
                cell_len = len(str(cell.value)) if cell.value is not None else 0
                max_len = max(max_len, cell_len)
            except Exception:
                pass
        ws.column_dimensions[col_letter].width = min(max(max_len + 2, min_width), max_width)


def _signal_fill(light: str) -> PatternFill:
    """Map a traffic-light emoji to an openpyxl fill colour."""
    return {"🟢": _GREEN_FILL, "🟡": _YELLOW_FILL, "🔴": _RED_FILL}.get(light, PatternFill())


def _safe_float(v) -> float | None:
    """Return a Python float or None — safe for openpyxl cell values."""
    try:
        f = float(v)
        return None if not np.isfinite(f) else f
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------

def generate_excel(
    main_ticker: str,
    main_data:   dict,
    main_ratios: pd.DataFrame,
    peers_data:  list[dict],
    peer_raw_df: pd.DataFrame,
    stress_df:   pd.DataFrame,
) -> bytes:
    """
    Build a multi-sheet Excel Credit Memo workbook.

    Sheets
    ------
    1. Summary      — company metadata + key ratios + traffic lights
    2. Financials   — 3-year income / balance-sheet / cash-flow line items
    3. Credit Ratios — full ratio history (3 years)
    4. Peer Benchmark — ratio comparison table with coloured cells
    5. Stress Test  — scenario analysis table

    Returns
    -------
    bytes — raw .xlsx content suitable for st.download_button()
    """
    wb  = Workbook()
    info = main_data.get("info", {})
    years = main_data.get("years", [])

    # ── Sheet 1: Summary ────────────────────────────────────────────────────
    ws1 = wb.active
    ws1.title = "Summary"

    _write_header(ws1, 1, 1, f"Credit Memo — {main_ticker}", span=4)
    ws1.row_dimensions[1].height = 22

    meta = [
        ("Company",    info.get("longName", main_ticker)),
        ("Ticker",     main_ticker),
        ("Sector",     info.get("sector",   "N/A")),
        ("Industry",   info.get("industry", "N/A")),
        ("Country",    info.get("country",  "N/A")),
        ("Exchange",   info.get("exchange", "N/A")),
        ("Currency",   info.get("currency", "N/A")),
        ("Market Cap", f"${main_data['market_cap']/1e9:.1f}B"
                       if main_data.get("market_cap") else "N/A"),
    ]
    for r_off, (label, val) in enumerate(meta, start=2):
        _write_subheader(ws1, r_off, 1, label)
        _write_cell(ws1, r_off, 2, val)

    # Key ratios block
    _write_header(ws1, 11, 1, "Key Credit Ratios — Most Recent Year", span=4)
    _write_subheader(ws1, 12, 1, "Ratio")
    _write_subheader(ws1, 12, 2, "Value")
    _write_subheader(ws1, 12, 3, "Signal")
    _write_subheader(ws1, 12, 4, "Year")

    summary_ratios = [
        "Net Debt / EBITDA", "Interest Coverage", "Current Ratio",
        "FCF Yield", "EBITDA Margin", "Gross Margin", "Debt / Equity",
    ]

    r = 13
    if not main_ratios.empty:
        most_recent_col = main_ratios.columns[0]
        for ratio in summary_ratios:
            if ratio not in main_ratios.index:
                continue
            raw_val = main_ratios.loc[ratio, most_recent_col]
            scalar  = _safe_float(raw_val)
            light   = traffic_light(ratio, scalar)
            fmt_val = format_ratio(ratio, scalar)

            _write_cell(ws1, r, 1, ratio)
            ws1.cell(r, 1).alignment = _LEFT
            _write_cell(ws1, r, 2, fmt_val)
            cell_sig = ws1.cell(r, 3, light)
            cell_sig.fill      = _signal_fill(light)
            cell_sig.border    = _THIN_BORDER
            cell_sig.alignment = _CENTER
            _write_cell(ws1, r, 4, most_recent_col)
            r += 1

    ws1.freeze_panes = "A2"
    _autofit(ws1)

    # ── Sheet 2: Financials ──────────────────────────────────────────────────
    ws2 = wb.create_sheet("Financials")
    _write_header(ws2, 1, 1, f"Financials — {main_ticker}", span=1 + len(years))
    _write_subheader(ws2, 2, 1, "Line Item ($M)")
    for c, yr in enumerate(years, start=2):
        _write_subheader(ws2, 2, c, yr)

    fin_items = [
        ("Revenue",           main_data["revenue"]),
        ("Gross Profit",      main_data["gross_profit"]),
        ("EBITDA",            main_data["ebitda"]),
        ("EBIT",              main_data["ebit"]),
        ("Net Income",        main_data["net_income"]),
        ("Operating CF",      main_data["cfo"]),
        ("CapEx",             main_data["capex"]),
        ("Total Debt",        main_data["total_debt"]),
        ("Cash",              main_data["cash"]),
        ("Net Debt",          main_data["net_debt"]),
        ("Current Assets",    main_data["current_assets"]),
        ("Current Liabilities", main_data["current_liabilities"]),
    ]

    for r_off, (label, series) in enumerate(fin_items, start=3):
        _write_cell(ws2, r_off, 1, label)
        ws2.cell(r_off, 1).alignment = _LEFT
        for c, _ in enumerate(years, start=2):
            val = None
            if series is not None:
                try:
                    v = series.iloc[c - 2]
                    val = None if pd.isna(v) else round(float(v) / 1e6, 1)
                except (IndexError, TypeError):
                    pass
            _write_cell(ws2, r_off, c, val, "#,##0.0")

    ws2.freeze_panes = "B3"
    _autofit(ws2)

    # ── Sheet 3: Credit Ratios ───────────────────────────────────────────────
    ws3 = wb.create_sheet("Credit Ratios")
    _write_header(ws3, 1, 1, f"Credit Ratios — {main_ticker}", span=1 + len(years))
    _write_subheader(ws3, 2, 1, "Ratio")
    for c, yr in enumerate(years, start=2):
        _write_subheader(ws3, 2, c, yr)

    if not main_ratios.empty:
        for r_off, ratio in enumerate(main_ratios.index, start=3):
            _write_cell(ws3, r_off, 1, ratio)
            ws3.cell(r_off, 1).alignment = _LEFT
            for c, yr in enumerate(main_ratios.columns, start=2):
                raw = main_ratios.loc[ratio, yr]
                scalar = _safe_float(raw)
                _write_cell(ws3, r_off, c, scalar, "0.00")

    ws3.freeze_panes = "B3"
    _autofit(ws3)

    # ── Sheet 4: Peer Benchmark ──────────────────────────────────────────────
    ws4 = wb.create_sheet("Peer Benchmark")
    n_ratios = len(BENCHMARK_RATIOS)
    _write_header(ws4, 1, 1, "Peer Benchmark — Most Recent Fiscal Year",
                  span=1 + n_ratios)
    _write_subheader(ws4, 2, 1, "Company")
    for c, ratio in enumerate(BENCHMARK_RATIOS, start=2):
        _write_subheader(ws4, 2, c, ratio)

    if not peer_raw_df.empty:
        for r_off, (ticker_name, row_series) in enumerate(peer_raw_df.iterrows(), start=3):
            _write_cell(ws4, r_off, 1, ticker_name)
            ws4.cell(r_off, 1).alignment = _LEFT
            for c, ratio in enumerate(BENCHMARK_RATIOS, start=2):
                val    = row_series.get(ratio, np.nan)
                scalar = _safe_float(val)
                light  = traffic_light(ratio, scalar)
                cell   = ws4.cell(r_off, c, scalar)
                cell.number_format = "0.00"
                cell.border        = _THIN_BORDER
                cell.alignment     = _CENTER
                if light in ("🟢", "🟡", "🔴"):
                    cell.fill = _signal_fill(light)

        # Median row
        med_row = peer_raw_df.shape[0] + 3
        ws4.cell(med_row, 1, "Median").font = Font(bold=True)
        ws4.cell(med_row, 1).border    = _THIN_BORDER
        ws4.cell(med_row, 1).alignment = _LEFT
        for c, ratio in enumerate(BENCHMARK_RATIOS, start=2):
            col_vals = peer_raw_df[ratio].dropna()
            med_val  = float(col_vals.median()) if not col_vals.empty else None
            light    = traffic_light(ratio, med_val)
            cell     = ws4.cell(med_row, c, med_val)
            cell.font          = Font(bold=True)
            cell.number_format = "0.00"
            cell.border        = _THIN_BORDER
            cell.alignment     = _CENTER
            if light in ("🟢", "🟡", "🔴"):
                cell.fill = _signal_fill(light)

    ws4.freeze_panes = "B3"
    _autofit(ws4)

    # ── Sheet 5: Stress Test ─────────────────────────────────────────────────
    ws5 = wb.create_sheet("Stress Test")
    stress_cols = list(stress_df.columns)
    _write_header(ws5, 1, 1, f"Stress Test — {main_ticker}",
                  span=1 + len(stress_cols))
    _write_subheader(ws5, 2, 1, "Scenario")
    for c, col in enumerate(stress_cols, start=2):
        _write_subheader(ws5, 2, c, col)

    scenario_fills = {
        "Base Case":       PatternFill("solid", fgColor="FFFFFF"),
        "Downside":        PatternFill("solid", fgColor="FFEB9C"),
        "Severe Downside": PatternFill("solid", fgColor="FFC7CE"),
    }

    for r_off, (scenario, row_series) in enumerate(stress_df.iterrows(), start=3):
        fill = scenario_fills.get(scenario, PatternFill())
        label_cell          = ws5.cell(r_off, 1, scenario)
        label_cell.font     = Font(bold=True)
        label_cell.fill     = fill
        label_cell.border   = _THIN_BORDER
        label_cell.alignment = _LEFT
        for c, col in enumerate(stress_cols, start=2):
            val  = row_series.get(col)
            val  = None if (isinstance(val, float) and not np.isfinite(val)) else val
            cell = ws5.cell(r_off, c, val)
            cell.fill      = fill
            cell.border    = _THIN_BORDER
            cell.alignment = _CENTER
            if isinstance(val, (int, float)) and val is not None:
                cell.number_format = "0.00"

    ws5.freeze_panes = "B3"
    _autofit(ws5)

    # ── Serialise to bytes ───────────────────────────────────────────────────
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()


# ═════════════════════════════════════════════════════════════════════════════
# TABS
# ═════════════════════════════════════════════════════════════════════════════

tab1, tab2, tab3, tab4 = st.tabs([
    "📋  Financials",
    "📈  Credit Ratios",
    "🏢  Peer Benchmark",
    "📝  Credit Memo",
])


# ─────────────────────────────────────────────────────────────────────────────
# TAB 1 — FINANCIALS
# ─────────────────────────────────────────────────────────────────────────────
with tab1:
    info  = main_data.get("info", {})
    years = main_data.get("years", [])

    st.subheader(f"Financial Summary — {main_ticker}")

    # Metadata strip
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Company",   info.get("longName",  main_ticker))
    c2.metric("Sector",    info.get("sector",    "N/A"))
    c3.metric("Industry",  info.get("industry",  "N/A"))
    mc = main_data.get("market_cap")
    c4.metric("Market Cap", f"${mc/1e9:.1f}B" if mc else "N/A")

    st.markdown("---")

    # ── Financial statement table ──────────────────────────────────────────
    def _fmt_b(series, i: int) -> str:
        """Format a single value as $B with 2 decimal places."""
        if series is None:
            return "N/A"
        try:
            v = series.iloc[i]
            return "N/A" if pd.isna(v) else f"${float(v)/1e9:.2f}B"
        except (IndexError, TypeError):
            return "N/A"

    fin_labels = {
        "Revenue":             main_data["revenue"],
        "Gross Profit":        main_data["gross_profit"],
        "EBITDA":              main_data["ebitda"],
        "EBIT":                main_data["ebit"],
        "Net Income":          main_data["net_income"],
        "Operating CF (CFO)":  main_data["cfo"],
        "CapEx":               main_data["capex"],
        "Total Debt":          main_data["total_debt"],
        "Cash":                main_data["cash"],
        "Net Debt":            main_data["net_debt"],
        "Current Assets":      main_data["current_assets"],
        "Current Liabilities": main_data["current_liabilities"],
    }

    fin_rows = {
        label: {years[i]: _fmt_b(series, i) for i in range(len(years))}
        for label, series in fin_labels.items()
    }
    fin_df = pd.DataFrame(fin_rows).T
    st.dataframe(fin_df, use_container_width=True)

    # ── Revenue & EBITDA bar chart ─────────────────────────────────────────
    if main_data["revenue"] is not None and not main_data["revenue"].isna().all():
        st.markdown("#### Revenue & EBITDA Trend")
        rev_vals = [
            float(v) / 1e9 if not pd.isna(v) else 0.0
            for v in main_data["revenue"].values
        ]
        ebitda_vals = []
        if main_data["ebitda"] is not None:
            ebitda_vals = [
                float(v) / 1e9 if not pd.isna(v) else 0.0
                for v in main_data["ebitda"].values
            ]

        x = np.arange(len(years))
        width = 0.35
        fig, ax = plt.subplots(figsize=(8, 3.5))
        ax.bar(x - width / 2, rev_vals,    width, label="Revenue ($B)",  color="#1f3864", alpha=0.85)
        if ebitda_vals:
            ax.bar(x + width / 2, ebitda_vals, width, label="EBITDA ($B)",   color="#2e75b6", alpha=0.85)
        ax.set_xticks(x)
        ax.set_xticklabels(years)
        ax.set_ylabel("USD Billion")
        ax.legend(fontsize=9)
        ax.grid(axis="y", alpha=0.3, linestyle="--")
        ax.spines[["top", "right"]].set_visible(False)
        plt.tight_layout()
        st.pyplot(fig)
        plt.close(fig)


# ─────────────────────────────────────────────────────────────────────────────
# TAB 2 — CREDIT RATIOS
# ─────────────────────────────────────────────────────────────────────────────
with tab2:
    st.subheader(f"Credit Ratios — {main_ticker} (3-Year History)")

    if main_ratios.empty:
        st.error("No ratio data available — check warnings above.")
    else:
        years_cols = list(main_ratios.columns)

        # Build a human-readable display table
        display_rows = []
        for ratio in main_ratios.index:
            row = {"Ratio": ratio}
            for yr in years_cols:
                raw = main_ratios.loc[ratio, yr]
                row[yr] = format_ratio(ratio, _safe_float(raw))
            display_rows.append(row)

        display_df = pd.DataFrame(display_rows).set_index("Ratio")
        st.dataframe(display_df, use_container_width=True)

        st.markdown("---")
        st.markdown("#### Key Ratios Trend")

        # Net Debt / EBITDA + Interest Coverage side-by-side charts
        try:
            nd_row  = main_ratios.loc["Net Debt / EBITDA"]
            cov_row = main_ratios.loc["Interest Coverage"]

            nd_vals  = [_safe_float(v) for v in nd_row.values]
            cov_vals = [_safe_float(v) for v in cov_row.values]

            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 3.5))

            # Panel 1: Net Debt / EBITDA
            ax1.plot(years_cols, nd_vals, marker="o", color="#c00000",
                     linewidth=2.5, markersize=7, zorder=3)
            ax1.fill_between(years_cols, nd_vals,
                             alpha=0.12, color="#c00000")
            ax1.axhline(2.0, color="#70ad47", linestyle="--",
                        linewidth=1.2, label="Green threshold (2.0x)")
            ax1.axhline(4.0, color="#c00000", linestyle="--",
                        linewidth=1.2, label="Red threshold (4.0x)")
            ax1.set_title("Net Debt / EBITDA", fontweight="bold")
            ax1.set_ylabel("x")
            ax1.legend(fontsize=7)
            ax1.grid(alpha=0.25, linestyle="--")
            ax1.spines[["top", "right"]].set_visible(False)
            for x, y in zip(years_cols, nd_vals):
                if y is not None:
                    ax1.annotate(f"{y:.2f}x", (x, y),
                                 textcoords="offset points", xytext=(0, 8),
                                 ha="center", fontsize=8)

            # Panel 2: Interest Coverage
            ax2.plot(years_cols, cov_vals, marker="o", color="#2e75b6",
                     linewidth=2.5, markersize=7, zorder=3)
            ax2.fill_between(years_cols, cov_vals,
                             alpha=0.12, color="#2e75b6")
            ax2.axhline(4.0, color="#70ad47", linestyle="--",
                        linewidth=1.2, label="Green threshold (4.0x)")
            ax2.axhline(2.0, color="#c00000", linestyle="--",
                        linewidth=1.2, label="Red threshold (2.0x)")
            ax2.set_title("Interest Coverage (EBIT / Interest Exp.)", fontweight="bold")
            ax2.set_ylabel("x")
            ax2.legend(fontsize=7)
            ax2.grid(alpha=0.25, linestyle="--")
            ax2.spines[["top", "right"]].set_visible(False)
            for x, y in zip(years_cols, cov_vals):
                if y is not None:
                    ax2.annotate(f"{y:.2f}x", (x, y),
                                 textcoords="offset points", xytext=(0, 8),
                                 ha="center", fontsize=8)

            plt.tight_layout()
            st.pyplot(fig)
            plt.close(fig)

        except (KeyError, Exception):
            st.info("Trend chart not available for one or more ratios.")


# ─────────────────────────────────────────────────────────────────────────────
# TAB 3 — PEER BENCHMARK
# ─────────────────────────────────────────────────────────────────────────────
with tab3:
    st.subheader("Peer Benchmark — Most Recent Fiscal Year")

    if peer_fmt_df.empty:
        st.warning("Peer data unavailable. Verify peer tickers in the sidebar.")
    else:
        st.dataframe(peer_fmt_df, use_container_width=True)

        st.markdown("---")
        col_l, col_r = st.columns([1, 2])

        with col_l:
            st.markdown("**Traffic Light Legend**")
            st.markdown(
                "🟢 &nbsp;Strong / Investment-Grade  \n"
                "🟡 &nbsp;Moderate / Watch  \n"
                "🔴 &nbsp;Weak / Distressed  \n"
                "⚪ &nbsp;Data unavailable"
            )

        with col_r:
            st.markdown("**Threshold Reference**")
            thresh_df = pd.DataFrame({
                "Ratio":     list(THRESHOLDS.keys()),
                "🟢 Green":  ["< 2.0x", "> 4.0x", "> 1.5x", "> 5%",  "> 20%"],
                "🟡 Yellow": ["2–4x",   "2–4x",   "1–1.5x", "2–5%",  "10–20%"],
                "🔴 Red":    ["> 4.0x", "< 2.0x", "< 1.0x", "< 2%",  "< 10%"],
            }).set_index("Ratio")
            st.table(thresh_df)

        # Radar / bar comparison for EBITDA Margin & Net Debt/EBITDA
        if not peer_raw_df.empty:
            st.markdown("---")
            st.markdown("#### Visual Comparison")

            fig, axes = plt.subplots(1, 2, figsize=(12, 4))
            tickers   = peer_raw_df.index.tolist()
            colors    = plt.cm.tab10(np.linspace(0, 0.7, len(tickers)))  # type: ignore[attr-defined]

            for ax, ratio, title, threshold_g, threshold_r in [
                (axes[0], "Net Debt / EBITDA",  "Net Debt / EBITDA",  2.0, 4.0),
                (axes[1], "EBITDA Margin",       "EBITDA Margin (%)",  0.20, 0.10),
            ]:
                vals = [
                    _safe_float(peer_raw_df.loc[t, ratio])
                    if ratio in peer_raw_df.columns else None
                    for t in tickers
                ]
                display_vals = [v if v is not None else 0.0 for v in vals]
                bars = ax.bar(tickers, display_vals, color=colors, alpha=0.85)

                ax.axhline(threshold_g, color="#70ad47", linestyle="--",
                           linewidth=1.2, label=f"Green ({threshold_g})")
                ax.axhline(threshold_r, color="#c00000", linestyle="--",
                           linewidth=1.2, label=f"Red ({threshold_r})")

                if ratio == "EBITDA Margin":
                    ax.yaxis.set_major_formatter(
                        plt.FuncFormatter(lambda y, _: f"{y:.0%}")
                    )
                else:
                    ax.yaxis.set_major_formatter(
                        plt.FuncFormatter(lambda y, _: f"{y:.1f}x")
                    )

                ax.set_title(title, fontweight="bold")
                ax.legend(fontsize=7)
                ax.grid(axis="y", alpha=0.25, linestyle="--")
                ax.spines[["top", "right"]].set_visible(False)
                ax.tick_params(axis="x", rotation=30)

                for bar, v in zip(bars, vals):
                    if v is not None:
                        lbl = f"{v:.1%}" if ratio == "EBITDA Margin" else f"{v:.2f}x"
                        ax.text(
                            bar.get_x() + bar.get_width() / 2,
                            bar.get_height() + 0.01 * max(display_vals or [1]),
                            lbl, ha="center", va="bottom", fontsize=7,
                        )

            plt.tight_layout()
            st.pyplot(fig)
            plt.close(fig)


# ─────────────────────────────────────────────────────────────────────────────
# TAB 4 — CREDIT MEMO
# ─────────────────────────────────────────────────────────────────────────────
with tab4:
    info = main_data.get("info", {})
    st.subheader(f"Credit Memo — {main_ticker}")

    # Company header block
    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown(f"**Company:** {info.get('longName', main_ticker)}")
        st.markdown(f"**Ticker:** `{main_ticker}`")
        st.markdown(f"**Sector:** {info.get('sector', 'N/A')}")
        st.markdown(f"**Industry:** {info.get('industry', 'N/A')}")
    with col_b:
        mc = main_data.get("market_cap")
        st.markdown(f"**Market Cap:** {'${:.1f}B'.format(mc/1e9) if mc else 'N/A'}")
        st.markdown(f"**Country:** {info.get('country', 'N/A')}")
        st.markdown(f"**Exchange:** {info.get('exchange', 'N/A')}")
        st.markdown(f"**Currency:** {info.get('currency', 'USD')}")

    st.markdown("---")

    # ── Key ratio scorecard ────────────────────────────────────────────────
    st.markdown("#### Key Credit Ratios — Most Recent Year")

    if not main_ratios.empty:
        most_recent_col = main_ratios.columns[0]
        memo_ratios = [
            "Net Debt / EBITDA", "Interest Coverage", "Current Ratio",
            "Quick Ratio", "Debt / Equity", "FCF Yield",
            "EBITDA Margin", "Gross Margin",
        ]
        memo_rows = []
        for ratio in memo_ratios:
            if ratio not in main_ratios.index:
                continue
            raw    = main_ratios.loc[ratio, most_recent_col]
            scalar = _safe_float(raw)
            light  = traffic_light(ratio, scalar)
            memo_rows.append({
                "Signal": light,
                "Ratio":  ratio,
                "Value":  format_ratio(ratio, scalar),
                "Year":   most_recent_col,
            })

        memo_df = pd.DataFrame(memo_rows).set_index("Signal")
        st.dataframe(memo_df, use_container_width=True)
    else:
        st.warning("Ratio data unavailable.")

    st.markdown("---")

    # ── Stress test ────────────────────────────────────────────────────────
    st.markdown("#### Stress Test Scenarios")

    if stress_df.empty:
        st.warning("Stress test data unavailable.")
    else:
        # Display key columns only (keep the table compact)
        display_cols = [
            "EBITDA Shock", "Revenue Shock",
            "Stressed EBITDA ($M)", "Stressed Revenue ($M)",
            "Net Debt / EBITDA", "ND/EBITDA Δ vs Base",
            "Interest Coverage",  "Coverage Δ vs Base",
        ]
        display_cols = [c for c in display_cols if c in stress_df.columns]
        st.dataframe(stress_df[display_cols], use_container_width=True)

        # Scenario bar charts
        scenarios, nd_vals, cov_vals = stress_chart_data(stress_df)
        bar_colors = ["#70ad47", "#ffc000", "#c00000"]

        fig2, (bx1, bx2) = plt.subplots(1, 2, figsize=(11, 3.5))

        for ax, vals, title, g_line, r_line, unit in [
            (bx1, nd_vals,  "Net Debt / EBITDA",   2.0, 4.0, "x"),
            (bx2, cov_vals, "Interest Coverage",    4.0, 2.0, "x"),
        ]:
            safe_vals = [v if v is not None else 0.0 for v in vals]
            bars = ax.bar(scenarios, safe_vals, color=bar_colors, alpha=0.88, width=0.5)
            ax.axhline(g_line, color="#70ad47", linestyle="--", linewidth=1.3,
                       label=f"Green threshold ({g_line}{unit})")
            ax.axhline(r_line, color="#c00000", linestyle="--", linewidth=1.3,
                       label=f"Red threshold ({r_line}{unit})")
            ax.set_title(title, fontweight="bold")
            ax.set_ylabel(unit)
            ax.tick_params(axis="x", rotation=15)
            ax.legend(fontsize=7)
            ax.grid(axis="y", alpha=0.25, linestyle="--")
            ax.spines[["top", "right"]].set_visible(False)
            for bar, v in zip(bars, vals):
                if v is not None:
                    ax.text(
                        bar.get_x() + bar.get_width() / 2,
                        bar.get_height() + 0.03,
                        f"{v:.2f}{unit}", ha="center", va="bottom", fontsize=8,
                        fontweight="bold",
                    )

        plt.tight_layout()
        st.pyplot(fig2)
        plt.close(fig2)

    st.markdown("---")

    # ── Excel download ─────────────────────────────────────────────────────
    st.markdown("#### Export")

    with st.spinner("Generating Excel workbook…"):
        xlsx_bytes = generate_excel(
            main_ticker = main_ticker,
            main_data   = main_data,
            main_ratios = main_ratios,
            peers_data  = peers_data,
            peer_raw_df = peer_raw_df,
            stress_df   = stress_df,
        )

    st.download_button(
        label     = "📥  Download Credit Memo (Excel)",
        data      = xlsx_bytes,
        file_name = f"credit_memo_{main_ticker}.xlsx",
        mime      = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )
