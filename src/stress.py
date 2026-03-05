"""
stress.py — Stress-test engine for corporate credit analysis.

Applies predefined macroeconomic shocks to the most-recent fiscal year's
financials and recomputes the two key credit ratios most sensitive to
earnings deterioration:

    1. Net Debt / EBITDA  — leverage anchor; rises sharply when EBITDA falls
    2. Interest Coverage  — debt-service capacity; falls when EBIT contracts

Scenario grid
-------------
┌─────────────────┬───────────────┬────────────────┐
│ Scenario        │ EBITDA shock  │ Revenue shock  │
├─────────────────┼───────────────┼────────────────┤
│ Base Case       │     0 %       │     0 %        │
│ Downside        │   −15 %       │   −10 %        │
│ Severe Downside │   −30 %       │   −20 %        │
└─────────────────┴───────────────┴────────────────┘

Methodology notes
-----------------
- Net Debt is treated as a balance-sheet constant across scenarios.
  In practice short-term cash burn could increase it, making this
  a conservative (optimistic) assumption on the leverage side.
- EBIT is shocked by the same percentage as EBITDA (i.e. D&A is
  assumed fixed), which is a common simplification in credit stress work.
- Interest Expense is held constant (fixed-rate debt assumption),
  consistent with a static capital structure stress test.
"""

import numpy as np
import pandas as pd
from typing import Optional


# ---------------------------------------------------------------------------
# Scenario definitions
# ---------------------------------------------------------------------------

SCENARIOS: dict[str, dict[str, float]] = {
    "Base Case":       {"ebitda_shock": 0.00,  "revenue_shock": 0.00},
    "Downside":        {"ebitda_shock": -0.15, "revenue_shock": -0.10},
    "Severe Downside": {"ebitda_shock": -0.30, "revenue_shock": -0.20},
}


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _safe_div(a: Optional[float], b: Optional[float]) -> Optional[float]:
    """Safe division; returns None on zero denominator or missing inputs."""
    try:
        if a is None or b is None:
            return None
        fa, fb = float(a), float(b)
        if fb == 0.0 or not np.isfinite(fa) or not np.isfinite(fb):
            return None
        result = fa / fb
        return result if np.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def _latest(series: Optional[pd.Series]) -> Optional[float]:
    """
    Extract the most-recent (first column) scalar value from a Series.
    Returns None for missing or NaN values.
    """
    if series is None:
        return None
    try:
        v = series.iloc[0]
        return None if pd.isna(v) else float(v)
    except (IndexError, TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Main stress-test function
# ---------------------------------------------------------------------------

def run_stress_test(data: dict) -> pd.DataFrame:
    """
    Apply all stress scenarios to the most-recent fiscal year and return
    a summary DataFrame.

    Parameters
    ----------
    data : dict
        Output of fetcher.fetch_ticker_data().

    Returns
    -------
    pd.DataFrame
        Index   = scenario names
        Columns = [
            "EBITDA Shock", "Revenue Shock",
            "Base EBITDA ($M)", "Stressed EBITDA ($M)",
            "Base Revenue ($M)", "Stressed Revenue ($M)",
            "Net Debt ($M)",
            "Net Debt / EBITDA", "Interest Coverage",
            "ND/EBITDA Δ vs Base", "Coverage Δ vs Base",
        ]
        All monetary values are in millions (USD).
        Ratio values are raw floats; None becomes NaN for pandas compatibility.
    """
    # Extract most-recent base values
    base_ebitda  = _latest(data["ebitda"])
    base_revenue = _latest(data["revenue"])
    base_nd      = _latest(data["net_debt"])
    base_ebit    = _latest(data["ebit"])
    base_ie      = _latest(data["interest_expense"])

    # Compute base-case ratios (used to calculate delta columns)
    base_nd_ebitda = _safe_div(base_nd, base_ebitda)
    base_int_cov   = _safe_div(base_ebit, base_ie)

    records: list[dict] = []

    for scenario_name, shocks in SCENARIOS.items():
        es = shocks["ebitda_shock"]   # EBITDA shock factor  (e.g. -0.15)
        rs = shocks["revenue_shock"]  # Revenue shock factor (e.g. -0.10)

        # Apply multiplicative shocks to EBITDA and Revenue
        stressed_ebitda  = (base_ebitda  * (1 + es)) if base_ebitda  is not None else None
        stressed_revenue = (base_revenue * (1 + rs)) if base_revenue is not None else None

        # EBIT is shocked proportionally to EBITDA (D&A treated as fixed)
        stressed_ebit = (base_ebit * (1 + es)) if base_ebit is not None else None

        # Net Debt and Interest Expense are held constant (static balance sheet)
        stressed_nd = base_nd
        stressed_ie = base_ie

        # Recompute key credit ratios under stress
        nd_ebitda    = _safe_div(stressed_nd, stressed_ebitda)
        int_coverage = _safe_div(stressed_ebit, stressed_ie)

        # Delta vs Base Case (to highlight deterioration magnitude)
        delta_nd_ebitda = (
            (nd_ebitda - base_nd_ebitda)
            if (nd_ebitda is not None and base_nd_ebitda is not None)
            else None
        )
        delta_coverage = (
            (int_coverage - base_int_cov)
            if (int_coverage is not None and base_int_cov is not None)
            else None
        )

        def _m(v: Optional[float]) -> Optional[float]:
            """Convert raw value to millions, rounded to 1 dp."""
            return round(v / 1e6, 1) if v is not None else None

        def _r(v: Optional[float], dp: int = 2) -> Optional[float]:
            """Round a ratio to *dp* decimal places; None-safe."""
            return round(v, dp) if v is not None else None

        records.append({
            "Scenario":              scenario_name,
            "EBITDA Shock":          f"{es:+.0%}",
            "Revenue Shock":         f"{rs:+.0%}",
            "Base EBITDA ($M)":      _m(base_ebitda),
            "Stressed EBITDA ($M)":  _m(stressed_ebitda),
            "Base Revenue ($M)":     _m(base_revenue),
            "Stressed Revenue ($M)": _m(stressed_revenue),
            "Net Debt ($M)":         _m(stressed_nd),
            "Net Debt / EBITDA":     _r(nd_ebitda),
            "ND/EBITDA Δ vs Base":   _r(delta_nd_ebitda),
            "Interest Coverage":     _r(int_coverage),
            "Coverage Δ vs Base":    _r(delta_coverage),
        })

    df = pd.DataFrame(records).set_index("Scenario")

    # Replace Python None with np.nan for pandas/openpyxl compatibility
    return df.where(df.notna(), other=np.nan)


# ---------------------------------------------------------------------------
# Convenience: extract chart-ready series
# ---------------------------------------------------------------------------

def stress_chart_data(stress_df: pd.DataFrame) -> tuple[list, list, list]:
    """
    Return (scenarios, nd_ebitda_values, int_coverage_values) for plotting.

    Parameters
    ----------
    stress_df : pd.DataFrame — output of run_stress_test()

    Returns
    -------
    tuple of three lists, safe for matplotlib bar/line charts.
    """
    scenarios   = stress_df.index.tolist()
    nd_values   = stress_df["Net Debt / EBITDA"].tolist()
    cov_values  = stress_df["Interest Coverage"].tolist()
    return scenarios, nd_values, cov_values
