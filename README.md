# EPC CredWatch 4.0 — Integrated EPC Credit & Early-Warning Intelligence

## Product purpose
EPC CredWatch is an AI-assisted financial statement analysis, forensic monitoring and credit decision-support prototype for a bank / project-finance analyst assessing listed EPC contractors. It helps prioritise investigation, identify cash-conversion and working-capital pressure, review exchange disclosures, structure due diligence and document analyst actions. It does not approve or decline credit.

## Application modules
1. **Portfolio cockpit** — ECRI ranking, risk distribution, component heatmap, earnings-vs-cash analysis and portfolio decision matrix.
2. **Company analysis** — FY22–FY26 trends, FY26 cash-flow bridge, EPC contract-balance anatomy, H1 FY27 pulse, rating tracker, forensic flags and source links.
3. **Peer benchmarking** — ECRI, revenue, PAT, CFO, cash conversion, contract-assets/revenue, working-capital days, debt/equity and order book with scope notes.
4. **Forensic lab** — evidence-backed audit, legal, working-capital, earnings-quality and scope-reconciliation triggers. Flags are not fraud conclusions.
5. **Credit decision board** — borrower / facility decision workspace, evidence gates, structure-fit assessment, conditions precedent, monitoring triggers and exportable memo.
6. **Stress & scenario lab** — user-controlled sensitivities for cash conversion, collection delay, contract assets, leverage, margins and forensic events.
7. **Live disclosures** — NSE public RSS connector, event classification, SQLite storage, 15-minute polling, source timestamps and original filing links.
8. **Live credit impact overlay** — transparent event triage with review priority, rationale and analyst action; never changes ECRI.
9. **Portfolio early-warning centre** — combines financial deterioration signals with current NSE events into an issuer-level priority score and unified analyst action queue.
10. **EWS Excel export** — downloadable portfolio summary, company EWS ranking, full analyst action queue, signal detail and methodology / limitations.
11. **AI investigation prompt pack** — company-specific source-grounded context for a second-pass review in ChatGPT / Claude; no automatic remote LLM transmission.
12. **Methodology & data** — ECRI and EWPI definitions, thresholds, source lineage, AI workflow and limitations.

## Models and governance

### ECRI v0.9
ECRI is a provisional, explainable 0–100 screening index; higher means higher screening risk. Weights: cash conversion 30%, EPC working capital 25%, leverage / external validation 20%, profitability / resilience 10%, forensic / event risk 15%. It is not a probability of default, external rating, calibrated score or automated lending decision.

### EWPI v1.0 — Portfolio Early Warning Priority Index
EWPI is a separate transparent rules-based analyst prioritisation overlay:
- Financial warning component: up to 70 points.
- Current NSE event component: up to 30 points.
- Bands: Routine 0–19; Watch 20–39; Elevated 40–59; High 60–100.
- Financial signals include negative CFO, weak CFO/PAT, revenue or PAT contraction, margin compression, deterioration in historical working-capital / debtor days, leverage increase, exceptional gains, receivable-release dependence, interim cash-flow deterioration and negative rating outlook / watch.
- Event signals use the live disclosure category, credit-impact triage and event age. Potentially adverse events score 13–20 base points; governance watch 9; financial review 10; monitor 5; commercial review 4; routine monitoring 2; potentially positive events 0. Age multipliers are 1.00 / 0.75 / 0.50 / 0.25 across 30 / 90 / 180-day thresholds. Only the highest-scoring event in each category per issuer contributes; repeated events remain visible but are not double-counted.
- Standalone, consolidated, company and rating-agency measures are not combined unless their definitions and reporting perimeter match. Scope and reconciliation issues are shown as zero-point evidence alerts.
- EWPI does not modify ECRI and is not a probability of default, forecast, external rating or lending recommendation.

## Data status and limitations
- FY22–FY26 historical financial series is rounded secondary-source screening data; it is not a substitute for line-by-line audited statements.
- FY26 and H1 FY27 metrics are curated from annual reports, audited results, issuer presentations and public rating rationales where available.
- Financial statements and rating metrics are **not automatically refreshed** by the NSE RSS connector. EWPI recalculates from the current curated baseline whenever the endpoint is requested.
- The NSE RSS connector is live-capable and polls every 15 minutes while the server is running. Event data is only as complete as the public feed and portfolio name matching.
- Missing values remain unavailable, not zero. Standalone and consolidated scopes are separated.
- NCC has a material standalone-versus-consolidated CFO reversal; PNC has a large receivable release and exceptional gain; Afcons and PNC have note-level reconciliation gaps. These are surfaced as evidence-review items.
- Contract assets / revenue peer comparison uses disclosed values. NCC uses standalone borrower scope; other issuers use the stated consolidated scope.
- KAMs are areas of significant audit attention, not proof of fraud. Contingent liabilities are not automatically payable losses. Legal events must be checked for stays, appeals and later orders.
- EWPI thresholds are analyst triage rules and have not been calibrated to observed defaults. Review priority is not a probability of default.
- Human review is mandatory for source interpretation, material numeric facts, borrower identity, legal status, reporting perimeter and any actual credit action.

## Run locally on Windows
1. Extract the repository ZIP into a folder such as `C:\EPC_CredWatch`.
2. Install Python 3.10+ and enable Add Python to PATH.
3. Double-click `run_windows.bat`.
4. Keep the terminal open and visit `http://127.0.0.1:8000`.

## API endpoints
- `GET /` — dashboard.
- `GET /api/data` — curated company dataset and ECRI output.
- `GET /api/companies` — issuer summary and scores.
- `GET /api/company/{symbol}` — full company detail.
- `GET /api/events` — NSE RSS events with company, search and severity filters.
- `GET /api/early-warning` — portfolio EWPI, issuer signals and analyst action queue.
- `GET /api/early-warning/export.xlsx` — downloadable EWS Excel snapshot.
- `GET /api/health` — last NSE refresh status and provenance.
- `POST /api/refresh` — manual NSE feed refresh.
- `GET /api/config` — product configuration and model status.

## Submission checklist
See `EWS_METHODOLOGY.md` for the full EWPI trigger rules and `SUBMISSION_CHECKLIST.md` for the final verification sequence.

## Automated quality checks
The GitHub Actions workflow compiles the backend, runs EWS unit and application-integration tests, validates the six-issuer API response, checks the five-sheet Excel export and checks dashboard JavaScript syntax on pushes and pull requests. Before submission, open the deployed app, hard-refresh the browser, check the Live Disclosures and Early Warning pages, export the EWS workbook and confirm the deployed commit matches the latest main-branch commit.
