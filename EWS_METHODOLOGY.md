# EPC CredWatch — Early Warning Priority Index (EWPI) v1.0

## Purpose
EWPI is a transparent rules-based analyst prioritisation overlay for six listed EPC contractors. It combines financial warning signals from the curated FY22–FY26 / H1 FY27 baseline with current portfolio-matched NSE corporate announcements.

EWPI is not a probability of default, forecast, external rating, credit approval, lending recommendation or substitute for analyst judgement. It does not modify the separate ECRI v0.9 baseline.

## Architecture
- Financial component: maximum 70 points.
- Current NSE event component: maximum 30 points.
- Total: 0–100, calculated as `min(100, min(70, financial points) + min(30, event points))`.
- Bands: Routine 0–19; Watch 20–39; Elevated 40–59; High 60–100.

## Financial signal rules
The engine evaluates available observations only. Missing values are not treated as zero.

| Signal | Trigger | Points |
|---|---|---:|
| Negative operating cash flow | Latest annual CFO below zero | 15 |
| Consecutive negative CFO | Latest two annual CFO values below zero | 6 |
| Negative CFO / PAT | CFO/PAT below zero while PAT is positive | 12 |
| Weak CFO / PAT | CFO/PAT below 0.50x and non-negative | 8 |
| Revenue contraction | Latest annual revenue falls at least 5% year on year | 6 |
| PAT contraction | Latest annual PAT falls at least 15% year on year | 8 |
| Operating margin compression | Falls at least 2 percentage points year on year | 6 |
| Working-capital deterioration | Historical working-capital days increase at least 30 days versus two years earlier | 12 |
| Working-capital watch | Increase of 15–29 days versus two years earlier | 8 |
| Debtor-days deterioration | Historical debtor days increase at least 25 days versus two years earlier | 8 |
| Leverage increase | Gross borrowings / equity increases at least 25% and latest ratio is at least 0.50x | 6 |
| Receivable-release dependence | Receivable release is at least 70% of reported CFO | 8 |
| Exceptional gain | Exceptional gain is at least 25% of reported PBT | 6 |
| Asset concentration | Disclosed contract-asset / receivable concentration indicator is at least 65% | 6 |
| H1 negative CFO | H1 FY27 CFO is reported below zero | 8 |
| H1 PAT decline | Interim disclosure explicitly states PAT declined at least 5% year on year | 3 |
| Negative rating outlook / watch | Latest rating text includes negative outlook or watch | 8 |
| Agency debtor days | Separate agency/company debtor-days measure is at least 180 days | 6 |

Financial points are capped at 70. Some additional indicators are shown as zero-point evidence alerts where their definitions or reporting perimeter are not comparable.

## Live event rules
The event component uses the credit-impact direction and review priority assigned to the NSE announcement. Potentially adverse events receive the highest base contribution; governance, financial-review and routine events receive lower contributions. Event contribution decays with age: full within 30 days, 75% within 90 days, 50% within 180 days and 25% thereafter.

Event base points are: potentially adverse priority ≥90 = 20; priority ≥80 = 17; other potentially adverse = 13; financial review = 10; governance watch = 9; monitor = 5; commercial review = 4; routine monitoring = 2; potentially positive = 0. Event-age multipliers are 1.00 through 30 days, 0.75 through 90 days, 0.50 through 180 days and 0.25 thereafter; an undated event uses 0.50 pending verification. Only the highest-scoring event in each disclosure category per issuer contributes to EWPI. Other events remain visible in the analyst queue but are not double-counted. The event component is capped at 30.

## Data scope and guardrails
- Historical FY22–FY26 financial series is a curated, rounded secondary-source panel.
- FY26 and H1 FY27 metrics are curated from issuer filings, annual reports, presentations and rating rationales where available.
- The NSE RSS connector is automatically polled every 15 minutes while the server is running.
- Financial statements and rating data are not automatically refreshed by the RSS connector. EWPI recalculates from the current curated baseline when requested.
- Standalone, consolidated, company and rating-agency metrics are not compared unless definitions and reporting perimeters match.
- Scope and reconciliation alerts are displayed with zero points.
- A high EWPI indicates higher analyst review priority, not a quantified default likelihood.
- All original filings and material financial facts require human verification before any credit action.

## API and export
- `GET /api/early-warning` returns the full portfolio report.
- `GET /api/early-warning/export.xlsx` creates a snapshot workbook with Portfolio Summary, Company EWS, Analyst Action Queue, Signal Detail and Methodology & Limits sheets.
