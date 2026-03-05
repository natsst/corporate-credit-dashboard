"""
ratios.py — Credit and financial ratio engine.

Computes all ratios for every available fiscal year from a fetcher data dict.
All computations are pure functions with no side-effects; the result is a
tidy DataFrame (ratios × years) ready for display or further processing.

Ratio catalogue
---------------
Leverage
  Net Debt / EBITDA     — Primary leverage gauge; < 2x considered conservative
                          for investment-grade issuers (S&P / Moody's reference)

Coverage
  Interest Coverage     — EBIT / Interest Expense; stress-tests debt-service
                          capacity; < 2x signals material refinancing risk

Liquidity
  Current Ratio         — Current Assets / Current Liabilities; < 1x means
                          near-term liabilities exceed liquid assets
  Quick Ratio           — (Current Assets − Inventory) / Current Liabilities;
                          more conservative view excluding illiquid inventory

Solvency
  Debt / Equity         — Proportion of financing from creditors vs shareholders

Cash Flow
  FCF                   — CFO − CapEx; true cash generation after maintenance
                          and growth capex
  FCF Yield             — FCF / Market Cap; investor return on a cash basis

Profitability
  EBITDA Margin         — EBITDA / Revenue; operating efficiency before D&A
  Gross Margin          — Gross Profit / Revenue; pricing power & cost structure
"""

import pandas as pd
import numpy as np
from typing import Optional


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _safe_div(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
    """
    Divide two scalars with full guard-railing:
    - Returns None if either input is None
    - Returns None if denominator is zero or NaN
    - Returns None if result would be NaN/Inf
    """
    try:
        if numerator is None or denominator is None:
            return None
        n = float(numerator)
        d = float(denominator)
        if d == 0.0 or not np.isfinite(d) or not np.isfinite(n):
            return None
        result = n / d
        return result if np.isfinite(result) else None
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Core computation
# ---------------------------------------------------------------------------

def compute_ratios(data: dict) -> pd.DataFrame:
    """
    Compute the full ratio suite for all fiscal years in *data*.

    Parameters
    ----------
    data : dict
        Output of fetcher.fetch_ticker_data().

    Returns
    -------
    pd.DataFrame
        Shape: (n_ratios, n_years).
        Columns = year strings (most-recent first).
        Index   = ratio names.
        All values are raw floats (percentages as decimals, multiples as-is).
        Missing values are represented as np.nan, never None, for downstream
        compatibility with pandas / openpyxl.
    """
    years: list[str] = data.get("years", [])
    if not years:
        return pd.DataFrame()

    # ------------------------------------------------------------------
    # Helper: extract the scalar at position *i* from a Series
    # ------------------------------------------------------------------
    def _val(series: Optional[pd.Series], i: int) -> Optional[float]:
        """Return a scalar float from a Series at column position i."""
        if series is None:
            return None
        try:
            v = series.iloc[i]
            return None if pd.isna(v) else float(v)
        except (IndexError, TypeError, ValueError):
            return None

    # ------------------------------------------------------------------
    # Iterate over fiscal years and compute each ratio
    # ------------------------------------------------------------------
    columns: dict[str, dict] = {}

    for i, year in enumerate(years):

        ebitda  = _val(data["ebitda"],            i)
        ebit    = _val(data["ebit"],              i)
        ie      = _val(data["interest_expense"],  i)
        nd      = _val(data["net_debt"],          i)
        ca      = _val(data["current_assets"],    i)
        cl      = _val(data["current_liabilities"], i)
        inv     = _val(data["inventory"],         i)
        cfo     = _val(data["cfo"],               i)
        capex   = _val(data["capex"],             i)
        rev     = _val(data["revenue"],           i)
        gp      = _val(data["gross_profit"],      i)
        eq      = _val(data["equity"],            i)
        td      = _val(data["total_debt"],        i)
        mc      = data.get("market_cap")          # scalar — same for all years

        col: dict[str, Optional[float]] = {}

        # ── Leverage ──────────────────────────────────────────────────────
        # Net Debt / EBITDA: the single most-watched leverage metric in
        # leveraged-finance and investment-grade credit.  A rising trend
        # indicates increasing financial risk or M&A activity.
        col["Net Debt / EBITDA"] = _safe_div(nd, ebitda)

        # ── Coverage ──────────────────────────────────────────────────────
        # Interest Coverage (EBIT / Interest Expense): measures how many
        # times earnings cover annual interest obligations.  Covenants
        # typically set a floor at 3–4x for IG issuers.
        col["Interest Coverage"] = _safe_div(ebit, ie)

        # ── Liquidity ─────────────────────────────────────────────────────
        # Current Ratio: broad liquidity cushion.
        col["Current Ratio"] = _safe_div(ca, cl)

        # Quick Ratio: strips out inventory (least liquid current asset),
        # giving a more conservative picture of near-term solvency.
        quick_assets: Optional[float] = (
            (ca - inv) if (ca is not None and inv is not None) else ca
        )
        col["Quick Ratio"] = _safe_div(quick_assets, cl)

        # ── Solvency ──────────────────────────────────────────────────────
        # Debt / Equity: capital structure leverage from a book-value lens.
        # High ratios signal heavy reliance on debt financing.
        col["Debt / Equity"] = _safe_div(td, eq)

        # ── Cash Flow ─────────────────────────────────────────────────────
        # Free Cash Flow = CFO − CapEx: the residual cash available for
        # debt repayment, dividends, and buybacks after sustaining operations.
        if cfo is not None and capex is not None:
            fcf: Optional[float] = cfo - capex
        elif cfo is not None:
            fcf = cfo          # CapEx missing; use CFO as a floor estimate
        else:
            fcf = None
        col["FCF"] = fcf

        # FCF Yield = FCF / Market Cap: equity-market-based cash return.
        # Useful for cross-sector comparisons on a per-share equivalent basis.
        col["FCF Yield"] = _safe_div(fcf, mc)

        # ── Profitability ─────────────────────────────────────────────────
        # EBITDA Margin: operating cash profitability before D&A and financing.
        # High margins provide a larger buffer against revenue shocks.
        col["EBITDA Margin"] = _safe_div(ebitda, rev)

        # Gross Margin: reveals pricing power and production cost efficiency.
        # Declining gross margins can be an early warning of competitive pressure.
        col["Gross Margin"] = _safe_div(gp, rev)

        # Store as np.nan (not None) for pandas compatibility
        columns[year] = {
            k: (np.nan if v is None else v) for k, v in col.items()
        }

    # Build DataFrame: ratios as rows, years as columns
    df = pd.DataFrame(columns)   # Shape: (n_ratios, n_years)
    return df


# ---------------------------------------------------------------------------
# Formatting helper (used by app.py and peers.py)
# ---------------------------------------------------------------------------

# Maps ratio name → (format_string, is_percentage)
RATIO_FORMAT: dict[str, tuple[str, bool]] = {
    "Net Debt / EBITDA": ("{:.2f}x",  False),
    "Interest Coverage":  ("{:.2f}x",  False),
    "Current Ratio":      ("{:.2f}x",  False),
    "Quick Ratio":        ("{:.2f}x",  False),
    "Debt / Equity":      ("{:.2f}x",  False),
    "FCF":                ("${:,.0f}", False),   # raw dollar amount
    "FCF Yield":          ("{:.1%}",   True),
    "EBITDA Margin":      ("{:.1%}",   True),
    "Gross Margin":       ("{:.1%}",   True),
}


def format_ratio(name: str, value: Optional[float]) -> str:
    """
    Return a human-readable string for a ratio value.

    Parameters
    ----------
    name  : str           — ratio name (must be a key in RATIO_FORMAT)
    value : float | None  — raw ratio value

    Returns
    -------
    str — formatted string, or "N/A" for missing data
    """
    if value is None or (isinstance(value, float) and not np.isfinite(value)):
        return "N/A"
    fmt, _ = RATIO_FORMAT.get(name, ("{:.2f}", False))
    try:
        return fmt.format(value)
    except (ValueError, TypeError):
        return "N/A"
