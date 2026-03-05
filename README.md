# Corporate Credit Analysis Dashboard

A fully dynamic, live-data credit analysis tool built in Python and Streamlit.
Type any company ticker, select peers — all financials are fetched automatically via Yahoo Finance and every ratio is computed on the fly.  No static CSV files, no manual data entry.

---

## Quick Start

```bash
# 1. Clone / navigate to the project folder
cd credit-python-project

# 2. Create and activate a virtual environment (recommended)
python -m venv .venv
source .venv/bin/activate        # macOS / Linux
.venv\Scripts\activate           # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Launch the dashboard
streamlit run app.py
```

Open your browser at **http://localhost:8501**, enter a ticker (default: `SW`) and peer tickers (default: `IP, MNDI.L, PKG, SLGN`), then click **Run Analysis**.

---

## Project Structure

```
credit-python-project/
├── app.py              # Streamlit UI + Excel export engine
├── src/
│   ├── __init__.py
│   ├── fetcher.py      # Yahoo Finance data retrieval layer
│   ├── ratios.py       # Credit & financial ratio computation
│   ├── peers.py        # Peer benchmark + traffic-light scoring
│   └── stress.py       # Stress-test scenario analysis
├── reports/            # Output folder (Excel memos land here)
├── requirements.txt
└── README.md
```

---

## Features

| Feature | Detail |
|---|---|
| **Live data** | 3 fiscal years of income statement, balance sheet & cash flow via `yfinance` |
| **Ratio engine** | 9 credit ratios computed per year (leverage, coverage, liquidity, cash flow, profitability) |
| **Peer benchmark** | Side-by-side comparison with traffic-light signals and a peer median row |
| **Stress testing** | Base / Downside (−15% EBITDA) / Severe Downside (−30% EBITDA) scenarios |
| **Credit Memo** | One-page scorecard with signal summary and scenario bar charts |
| **Excel export** | 5-sheet workbook: Summary, Financials, Credit Ratios, Peer Benchmark, Stress Test |

---

## Ratio Catalogue & Credit Relevance

### Leverage

**Net Debt / EBITDA**
The most widely cited leverage metric in corporate credit.  Measures how many years of operating cash earnings (before D&A and financing costs) would be needed to repay all net financial debt.
- `< 2.0x` → Conservative; consistent with A/BBB-rated issuers
- `2.0–4.0x` → Moderate; typical BB/BBB range depending on sector
- `> 4.0x` → High; associated with leveraged / sub-investment-grade profiles

*Credit relevance:* Rising leverage is the single most common trigger for rating downgrades and covenant breaches.  It is the primary metric used by rating agencies (S&P, Moody's, Fitch) in their scorecard methodologies.

---

### Coverage

**Interest Coverage (EBIT / Interest Expense)**
Measures how many times a company's operating profit covers its annual interest obligations.  A coverage ratio below 2.0x indicates that any moderate earnings shock could cause the company to breach interest-payment capacity.
- `> 4.0x` → Comfortable; debt service is well-covered
- `2.0–4.0x` → Adequate; vulnerable to earnings deterioration
- `< 2.0x` → Distressed territory; refinancing risk is elevated

*Credit relevance:* Frequently embedded as a maintenance covenant in revolving credit facilities.  A sustained decline signals deteriorating debt-service capacity and often precedes credit-watch placement.

---

### Liquidity

**Current Ratio (Current Assets / Current Liabilities)**
Broad measure of near-term solvency.  A ratio below 1.0x means current liabilities exceed liquid assets — the company cannot theoretically meet all short-term obligations from existing liquid resources alone.
- `> 1.5x` → Strong liquidity buffer
- `1.0–1.5x` → Adequate but tight
- `< 1.0x` → Near-term liquidity risk

**Quick Ratio ((Current Assets − Inventory) / Current Liabilities)**
A more conservative liquidity test that excludes inventory, which may not be readily convertible to cash at book value — particularly relevant in manufacturing and packaging sectors.

*Credit relevance:* Liquidity ratios are a first-line defence assessment.  A deteriorating current ratio may signal upcoming need to draw on revolving credit facilities, increasing secured debt usage.

---

### Solvency

**Debt / Equity**
Book-value leverage from a balance-sheet structural perspective.  Indicates the proportion of the company financed by creditors versus shareholders.  A very high ratio reduces the equity cushion protecting debt holders from losses in a downside scenario.

*Credit relevance:* Used alongside Net Debt / EBITDA to assess capital structure resilience.  Useful when comparing companies with different D&A profiles that distort EBITDA-based metrics.

---

### Cash Flow

**Free Cash Flow (CFO − CapEx)**
The residual cash generated after maintaining and expanding the asset base.  This is the primary source of organic debt reduction.  Negative FCF over multiple years forces the company to rely on debt markets or asset disposals to fund itself.

**FCF Yield (FCF / Market Cap)**
Equity-market expression of cash return.  Allows cross-sector comparison on a per-share-equivalent basis.
- `> 5%` → Attractive; company generates meaningful cash relative to its market value
- `2–5%` → Moderate; common for large-cap industrials with high CapEx requirements
- `< 2%` → Low; may reflect heavy investment phase or structural cash-burn

*Credit relevance:* Sustained positive FCF is the most reliable indicator of voluntary debt deleveraging capacity and covenant headroom maintenance.

---

### Profitability

**EBITDA Margin (EBITDA / Revenue)**
Operating profitability before non-cash charges (D&A) and financing costs.  The margin level determines the downside buffer before leverage deteriorates to distressed levels.
- `> 20%` → High — consistent with pricing power and operational efficiency
- `10–20%` → Mid-range — typical for diversified packaging/industrial issuers
- `< 10%` → Thin — leaves little room to absorb cost inflation or volume declines

**Gross Margin (Gross Profit / Revenue)**
Measures raw pricing power and production cost structure, before SG&A and overheads.  A declining gross margin often signals rising input-cost pressure or intensifying competition — an early warning signal for forward EBITDA compression.

*Credit relevance:* Margins determine how quickly adverse revenue or cost shocks translate into leverage deterioration.  The stress-test module quantifies this directly.

---

## Stress Test Methodology

Three scenarios are applied to the most-recent fiscal year:

| Scenario | EBITDA Shock | Revenue Shock |
|---|---|---|
| Base Case | 0% | 0% |
| Downside | −15% | −10% |
| Severe Downside | −30% | −20% |

**Assumptions:**
- Net Debt is held constant (static balance sheet — no cash burn modelled)
- Interest Expense is held constant (fixed-rate debt structure assumed)
- EBIT is shocked by the same % as EBITDA (D&A treated as a fixed non-cash charge)

The output shows the resulting **Net Debt / EBITDA** and **Interest Coverage** under each scenario, plus the delta versus the Base Case — enabling rapid identification of how much earnings stress the capital structure can absorb before breaching typical covenant levels.

---

## Traffic-Light Thresholds

| Ratio | 🟢 Green | 🟡 Yellow | 🔴 Red |
|---|---|---|---|
| Net Debt / EBITDA | < 2.0x | 2.0x – 4.0x | > 4.0x |
| Interest Coverage | > 4.0x | 2.0x – 4.0x | < 2.0x |
| Current Ratio | > 1.5x | 1.0x – 1.5x | < 1.0x |
| FCF Yield | > 5% | 2% – 5% | < 2% |
| EBITDA Margin | > 20% | 10% – 20% | < 10% |

Thresholds are calibrated against S&P Global and Moody's published sector guidance for packaging and industrials.  They can be adjusted in `src/peers.py → THRESHOLDS`.

---

## Data Source & Limitations

- **Data source:** Yahoo Finance via the `yfinance` library (unofficial API)
- **Coverage:** Annual financials — last 3 reported fiscal years
- **Missing data:** Handled gracefully; a warning is displayed in the UI and the affected ratio shows `N/A`
- **Market Cap:** Point-in-time from `yfinance .info` — used for FCF Yield calculation
- **EBITDA:** Retrieved directly if available; otherwise reconstructed as `EBIT + D&A` from the cash flow statement
- **Currency:** Ratios are dimensionless (multiples / percentages) and therefore currency-neutral; monetary values are displayed in the reporting currency of the filing

---

## Dependencies

| Package | Purpose |
|---|---|
| `streamlit` | Web application framework |
| `yfinance` | Yahoo Finance data API |
| `pandas` | DataFrame manipulation |
| `numpy` | Numerical computation |
| `openpyxl` | Excel workbook generation |
| `matplotlib` | Chart rendering |

---

## Author

**Nathan SUSSET**

Built as a standalone demonstration of applied credit analysis tooling in Python.
Designed to reflect the analytical frameworks used in Corporate & Institutional Banking credit teams.
