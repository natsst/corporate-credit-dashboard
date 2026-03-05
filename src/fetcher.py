"""
fetcher.py — Yahoo Finance data fetcher for Corporate Credit Analysis.

Retrieves the last 3 fiscal years of income statement, balance sheet, and
cash flow data for a given ticker using yfinance.  All field extraction is
defensive: missing fields produce None values and a user-facing warning
instead of crashing the application.
"""

import yfinance as yf
import pandas as pd
import numpy as np
from typing import Optional


# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------

def _safe_get(df: Optional[pd.DataFrame], field: str) -> Optional[pd.Series]:
    """
    Retrieve a row from a financial statement DataFrame by field name.

    Returns None (instead of raising KeyError) when:
    - The DataFrame is None or empty
    - The requested field does not exist in the index
    """
    if df is None or df.empty:
        return None
    if field in df.index:
        return df.loc[field]
    return None


def _try_fields(df: Optional[pd.DataFrame], *fields: str) -> Optional[pd.Series]:
    """
    Try multiple field names in order and return the first hit.
    Useful because yfinance field names can vary across regions / versions.
    """
    for field in fields:
        result = _safe_get(df, field)
        if result is not None:
            return result
    return None


# ---------------------------------------------------------------------------
# Main fetch function
# ---------------------------------------------------------------------------

def fetch_ticker_data(ticker: str) -> dict:
    """
    Fetch up to 3 fiscal years of financial data for a single ticker.

    Returns a dict with the following keys:

    Meta
    ----
    ticker        str            — normalised ticker symbol
    info          dict           — yfinance .info dict (company metadata)
    market_cap    float | None   — latest market capitalisation (USD)
    years         list[str]      — fiscal year labels, most-recent first
    warnings      list[str]      — non-fatal data-quality messages

    Income Statement
    ----------------
    revenue          pd.Series | None
    gross_profit     pd.Series | None
    ebitda           pd.Series | None   (computed if not directly available)
    ebit             pd.Series | None
    interest_expense pd.Series | None   (absolute value, always positive)
    net_income       pd.Series | None

    Balance Sheet
    -------------
    cash                pd.Series | None
    total_debt          pd.Series | None
    net_debt            pd.Series | None   (total_debt − cash)
    current_assets      pd.Series | None
    current_liabilities pd.Series | None
    inventory           pd.Series | None
    equity              pd.Series | None

    Cash Flow Statement
    -------------------
    cfo    pd.Series | None   — operating cash flow
    capex  pd.Series | None   — capital expenditure (absolute value, positive)
    """

    result: dict = {
        # Meta
        "ticker":       ticker,
        "info":         {},
        "market_cap":   None,
        "years":        [],
        "warnings":     [],
        # Income Statement
        "revenue":           None,
        "gross_profit":      None,
        "ebitda":            None,
        "ebit":              None,
        "interest_expense":  None,
        "net_income":        None,
        # Balance Sheet
        "cash":               None,
        "total_debt":         None,
        "net_debt":           None,
        "current_assets":     None,
        "current_liabilities": None,
        "inventory":          None,
        "equity":             None,
        # Cash Flow
        "cfo":   None,
        "capex": None,
    }

    def warn(msg: str) -> None:
        result["warnings"].append(msg)

    try:
        t = yf.Ticker(ticker)

        # ── Company metadata ────────────────────────────────────────────────
        info = t.info or {}
        result["info"]       = info
        result["market_cap"] = info.get("marketCap") or info.get("market_cap")

        # ── Pull annual financial statements ────────────────────────────────
        # yfinance returns columns = fiscal year-end dates, most recent first.
        inc = t.income_stmt    # Annual income statement
        bal = t.balance_sheet  # Annual balance sheet
        cf  = t.cashflow       # Annual cash flow statement

        # Limit to last 3 fiscal years to keep the analysis comparable
        if inc is not None and not inc.empty:
            inc = inc.iloc[:, :3]
        if bal is not None and not bal.empty:
            bal = bal.iloc[:, :3]
        if cf is not None and not cf.empty:
            cf = cf.iloc[:, :3]

        # Derive year labels from income statement column timestamps
        if inc is not None and not inc.empty:
            result["years"] = [str(col.year) for col in inc.columns]

        # ── Income Statement ────────────────────────────────────────────────

        # Revenue — top-line sales figure
        rev = _try_fields(inc, "Total Revenue", "Revenue")
        if rev is None:
            warn(f"[{ticker}] 'Total Revenue' not found in income statement.")
        result["revenue"] = rev

        # Gross Profit — revenue minus cost of goods sold
        gp = _try_fields(inc, "Gross Profit")
        result["gross_profit"] = gp

        # EBIT — Operating Income before interest and taxes
        ebit = _try_fields(inc, "Operating Income", "EBIT", "Ebit")
        if ebit is None:
            warn(f"[{ticker}] Operating Income / EBIT not found.")
        result["ebit"] = ebit

        # EBITDA — try direct field first; fall back to EBIT + D&A
        ebitda = _try_fields(inc, "EBITDA", "Ebitda")
        if ebitda is None or ebitda.isna().all():
            # Attempt to reconstruct: EBITDA = EBIT + Depreciation & Amortisation
            da = _try_fields(
                cf,
                "Depreciation And Amortization",
                "Depreciation Amortization Depletion",
                "Depreciation",
            )
            if da is not None and ebit is not None:
                # Re-index D&A to match EBIT's date index before adding
                da_aligned = da.reindex(ebit.index)
                ebitda = ebit + da_aligned.abs()
            else:
                warn(
                    f"[{ticker}] EBITDA not available and could not be computed "
                    f"(missing D&A or EBIT)."
                )
        result["ebitda"] = ebitda

        # Interest Expense — cost of debt financing (stored as absolute value)
        ie = _try_fields(inc, "Interest Expense", "Interest Expense Non Operating")
        if ie is None:
            warn(f"[{ticker}] 'Interest Expense' not found.")
        else:
            ie = ie.abs()  # yfinance sometimes returns this as negative
        result["interest_expense"] = ie

        # Net Income — bottom-line profit after all charges
        ni = _try_fields(inc, "Net Income", "Net Income Common Stockholders")
        if ni is None:
            warn(f"[{ticker}] 'Net Income' not found.")
        result["net_income"] = ni

        # ── Balance Sheet ───────────────────────────────────────────────────

        # Cash — most liquid asset, reduces effective debt burden
        cash = _try_fields(
            bal,
            "Cash And Cash Equivalents",
            "Cash Cash Equivalents And Short Term Investments",
            "Cash And Short Term Investments",
        )
        if cash is None:
            warn(f"[{ticker}] Cash position not found.")
        result["cash"] = cash

        # Total Debt — sum of all interest-bearing obligations
        total_debt = _try_fields(bal, "Total Debt")
        if total_debt is None:
            # Reconstruct from long-term + current portions
            ltd = _try_fields(bal, "Long Term Debt")
            cd  = _try_fields(bal, "Current Debt", "Short Term Debt")
            if ltd is not None or cd is not None:
                ltd = ltd if ltd is not None else pd.Series(0, index=(cd.index if cd is not None else []))
                cd  = cd  if cd  is not None else pd.Series(0, index=ltd.index)
                total_debt = ltd.fillna(0) + cd.reindex(ltd.index).fillna(0)
            else:
                warn(f"[{ticker}] 'Total Debt' not found and could not be reconstructed.")
        result["total_debt"] = total_debt

        # Net Debt = Total Debt − Cash  (key leverage anchor in credit analysis)
        if total_debt is not None and cash is not None:
            debt_aligned = total_debt.reindex(cash.index)
            result["net_debt"] = debt_aligned - cash
        else:
            warn(f"[{ticker}] Net Debt could not be computed (missing debt or cash).")

        # Current Assets / Liabilities — liquidity building blocks
        ca = _try_fields(bal, "Current Assets")
        if ca is None:
            warn(f"[{ticker}] 'Current Assets' not found.")
        result["current_assets"] = ca

        cl = _try_fields(bal, "Current Liabilities")
        if cl is None:
            warn(f"[{ticker}] 'Current Liabilities' not found.")
        result["current_liabilities"] = cl

        # Inventory — deducted in Quick Ratio to get a more conservative view
        result["inventory"] = _try_fields(bal, "Inventory")

        # Stockholders' Equity — used in Debt/Equity ratio
        eq = _try_fields(bal, "Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest")
        result["equity"] = eq

        # ── Cash Flow Statement ─────────────────────────────────────────────

        # Operating Cash Flow — cash generated by core operations
        cfo = _try_fields(cf, "Operating Cash Flow")
        if cfo is None:
            warn(f"[{ticker}] 'Operating Cash Flow' not found.")
        result["cfo"] = cfo

        # Capital Expenditure — investment in fixed assets (stored as absolute value)
        capex = _try_fields(cf, "Capital Expenditure", "Purchase Of Ppe", "Capital Expenditures")
        if capex is None:
            warn(f"[{ticker}] 'Capital Expenditure' not found.")
        else:
            capex = capex.abs()  # yfinance reports CapEx as negative cash outflow
        result["capex"] = capex

    except Exception as exc:
        # Catch-all: surface error as a warning rather than crashing the app
        result["warnings"].append(f"[{ticker}] Unhandled error during fetch: {exc}")

    return result
