"""
peers.py — Peer benchmark table with traffic-light credit scoring.

Computes the same ratio suite as ratios.py for the main company and each peer
(most-recent fiscal year only), then applies a colour-coded signal based on
investment-grade credit thresholds.

Traffic-light convention
------------------------
🟢  Green  — ratio sits in a range associated with strong/investment-grade credit
🟡  Yellow — moderate; warrants monitoring but not immediately distressed
🔴  Red    — weak; consistent with sub-investment-grade or stressed credit
⚪  White  — data unavailable for this company / ratio

Thresholds are calibrated against published S&P Global / Moody's sector
guidance for packaging and industrials, and are configurable via THRESHOLDS.
"""

import numpy as np
import pandas as pd
from typing import Optional

from src.ratios import compute_ratios, format_ratio


# ---------------------------------------------------------------------------
# Threshold definitions
# ---------------------------------------------------------------------------

# Each entry maps a ratio name to a pair of callables:
#   "green"  → True if the value qualifies for a green signal
#   "yellow" → True if the value qualifies for a yellow signal
#   (implicitly red if neither green nor yellow is True)
THRESHOLDS: dict[str, dict] = {
    "Net Debt / EBITDA": {
        "green":  lambda x: x < 2.0,
        "yellow": lambda x: 2.0 <= x <= 4.0,
        # Red: x > 4.0
    },
    "Interest Coverage": {
        "green":  lambda x: x > 4.0,
        "yellow": lambda x: 2.0 <= x <= 4.0,
        # Red: x < 2.0
    },
    "Current Ratio": {
        "green":  lambda x: x > 1.5,
        "yellow": lambda x: 1.0 <= x <= 1.5,
        # Red: x < 1.0
    },
    "FCF Yield": {
        "green":  lambda x: x > 0.05,
        "yellow": lambda x: 0.02 <= x <= 0.05,
        # Red: x < 0.02
    },
    "EBITDA Margin": {
        "green":  lambda x: x > 0.20,
        "yellow": lambda x: 0.10 <= x <= 0.20,
        # Red: x < 0.10
    },
}

# Ordered list of ratios shown in the peer benchmark tab
BENCHMARK_RATIOS: list[str] = list(THRESHOLDS.keys())


# ---------------------------------------------------------------------------
# Traffic-light helper
# ---------------------------------------------------------------------------

def traffic_light(ratio_name: str, value: Optional[float]) -> str:
    """
    Return an emoji signal for *value* given the thresholds of *ratio_name*.

    Parameters
    ----------
    ratio_name : str           — must be a key in THRESHOLDS
    value      : float | None  — raw (unformatted) ratio value

    Returns
    -------
    str — one of 🟢 🟡 🔴 ⚪
    """
    if value is None or (isinstance(value, float) and not np.isfinite(value)):
        return "⚪"

    thresholds = THRESHOLDS.get(ratio_name)
    if thresholds is None:
        return ""   # No threshold defined for this ratio → no signal

    try:
        if thresholds["green"](value):
            return "🟢"
        elif thresholds["yellow"](value):
            return "🟡"
        else:
            return "🔴"
    except Exception:
        return "⚪"


# ---------------------------------------------------------------------------
# Raw peer table (numeric values only)
# ---------------------------------------------------------------------------

def build_peer_table(main_data: dict, peers_data: list[dict]) -> pd.DataFrame:
    """
    Build a numeric comparison table for the most-recent fiscal year.

    Parameters
    ----------
    main_data  : dict        — fetcher output for the main company
    peers_data : list[dict]  — fetcher outputs for each peer

    Returns
    -------
    pd.DataFrame
        Index   = ticker symbols (main company first)
        Columns = BENCHMARK_RATIOS
        Values  = raw floats (NaN where data is unavailable)
    """
    records: list[dict] = []

    for company_data in [main_data] + peers_data:
        ticker = company_data["ticker"]
        ratios_df = compute_ratios(company_data)

        row: dict = {"Company": ticker}

        if ratios_df.empty:
            for ratio in BENCHMARK_RATIOS:
                row[ratio] = np.nan
        else:
            # iloc[:, 0] = most-recent fiscal year column
            most_recent: pd.Series = ratios_df.iloc[:, 0]
            for ratio in BENCHMARK_RATIOS:
                row[ratio] = most_recent.get(ratio, np.nan)

        records.append(row)

    if not records:
        return pd.DataFrame()

    return pd.DataFrame(records).set_index("Company")


# ---------------------------------------------------------------------------
# Formatted peer table (display-ready strings with traffic lights)
# ---------------------------------------------------------------------------

def build_formatted_peer_table(
    main_data: dict,
    peers_data: list[dict],
) -> pd.DataFrame:
    """
    Build a human-readable peer benchmark table with traffic-light signals
    embedded alongside each formatted value.

    A **Median** row is appended at the bottom for quick relative positioning.

    Parameters
    ----------
    main_data  : dict        — fetcher output for the main company
    peers_data : list[dict]  — fetcher outputs for each peer

    Returns
    -------
    pd.DataFrame
        Index   = ticker symbols + "Median"
        Columns = BENCHMARK_RATIOS
        Values  = strings such as "🟢 1.85x" or "⚪ N/A"
    """
    # First build the raw numeric table (reused for median computation)
    raw: pd.DataFrame = build_peer_table(main_data, peers_data)

    if raw.empty:
        return pd.DataFrame()

    # ------------------------------------------------------------------
    # Format each cell: signal emoji + formatted number
    # ------------------------------------------------------------------
    formatted_rows: list[dict] = []

    for ticker, series in raw.iterrows():
        row: dict = {}
        for ratio in BENCHMARK_RATIOS:
            val = series.get(ratio, np.nan)
            scalar = None if (isinstance(val, float) and not np.isfinite(val)) else val
            light  = traffic_light(ratio, scalar)
            text   = format_ratio(ratio, scalar)
            row[ratio] = f"{light} {text}"
        formatted_rows.append({"Company": ticker, **row})

    formatted_df = pd.DataFrame(formatted_rows).set_index("Company")

    # ------------------------------------------------------------------
    # Append Median row
    # ------------------------------------------------------------------
    median_row: dict = {}
    for ratio in BENCHMARK_RATIOS:
        col_vals = raw[ratio].dropna()
        if col_vals.empty:
            median_row[ratio] = "⚪ N/A"
        else:
            med     = float(col_vals.median())
            light   = traffic_light(ratio, med)
            text    = format_ratio(ratio, med)
            median_row[ratio] = f"{light} {text}"

    median_df = pd.DataFrame([median_row], index=["── Median ──"])
    return pd.concat([formatted_df, median_df])


# ---------------------------------------------------------------------------
# Signal-only table (used for Credit Memo and Excel export)
# ---------------------------------------------------------------------------

def build_signal_table(main_data: dict, peers_data: list[dict]) -> pd.DataFrame:
    """
    Return a table of raw traffic-light signals (emoji only, no values).

    Useful for a compact scorecard view in the Credit Memo tab.

    Returns
    -------
    pd.DataFrame
        Index   = ticker symbols
        Columns = BENCHMARK_RATIOS
        Values  = emoji strings
    """
    raw = build_peer_table(main_data, peers_data)

    if raw.empty:
        return pd.DataFrame()

    signal_rows: list[dict] = []
    for ticker, series in raw.iterrows():
        row: dict = {}
        for ratio in BENCHMARK_RATIOS:
            val    = series.get(ratio, np.nan)
            scalar = None if (isinstance(val, float) and not np.isfinite(val)) else val
            row[ratio] = traffic_light(ratio, scalar)
        signal_rows.append({"Company": ticker, **row})

    return pd.DataFrame(signal_rows).set_index("Company")
