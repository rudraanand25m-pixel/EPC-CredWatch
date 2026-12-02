# EPC CredWatch 3.0 — Integrated Credit Decision Intelligence

## Product purpose
An AI-assisted financial statement analysis, forensic monitoring and credit decision-support product for a credit analyst assessing listed EPC contractors. It is designed to help the analyst decide whether to proceed to appraisal, require enhanced due diligence, structure exposure with project-level controls, or escalate to a special credit committee. It does not automatically approve or reject credit.

## Modules
1. **Portfolio cockpit** — ECRI ranking, risk distribution, component heatmap, earnings-vs-cash infographic, priority alerts and portfolio decision matrix.
2. **Company analysis** — five-year revenue/PAT/CFO trends, FY26 cash-flow bridge, EPC contract-balance anatomy, H1 FY27 pulse, rating tracker, forensic flags, analyst action plan, ratio dashboard and five-year financial statement explorer.
3. **Peer benchmarking** — compare ECRI, revenue, PAT, CFO, CFO/EBITDA, actual contract-assets/revenue ratio, working-capital days, debt/equity and order book. NCC's contract-assets/revenue ratio uses a standalone numerator and standalone revenue and is clearly flagged.
4. **Forensic lab** — evidence-backed audit, legal, working-capital, earnings-quality and scope-reconciliation triggers. Flags are not fraud conclusions.
5. **Credit decision board** — interactive borrower / facility decision workspace, risk and evidence meters, structure-fit assessment, decision gates, conditions precedent, monitoring triggers, facility-sizing evidence checklist and exportable decision memo.
6. **Stress & scenario lab** — user-controlled sensitivity shocks for cash conversion, collection delay, contract assets, leverage, margins and new forensic events; recalculates ECRI components and total.
7. **Live disclosures & credit impact overlay** — NSE Corporate Announcements RSS connector, event classification, SQLite storage, 15-minute polling, source timestamps, borrower ECRI context and transparent rule-based analyst review priorities. The live overlay never automatically changes the baseline ECRI.
8. **AI investigation prompt pack** — company-specific, source-grounded context that an analyst can copy into ChatGPT / Claude for a second-pass review; no automatic remote LLM transmission.
9. **Methodology & data** — ECRI weights, score bands, thresholds, confidence, source lineage, AI workflow and limitations.

## ECRI v0.9 model status
ECRI is a provisional, explainable 0–100 screening index; higher means higher screening risk. Weights: cash conversion 30%, EPC working capital 25%, leverage/external validation 20%, profitability/resilience 10%, forensic/event risk 15%. It is not a probability of default, external rating, calibrated score or automated lending decision.

Evidence confidence is separate from risk. Low confidence means the analyst should obtain more evidence before relying on the score. Company-specific overrides and known scope/reconciliation issues are disclosed in the company pages.

## Data status and guardrails
- FY22–FY26 historical consolidated series is rounded secondary-source screening data; it is not a substitute for line-by-line audited statements.
- FY26 and H1 FY27 metrics are curated from annual reports, audited results, issuer presentations and public rating rationales where available.
- Missing values are shown as unavailable, not zero. Standalone and consolidated scopes are separated.
- NCC's borrower-versus-group CFO reversal is explicitly flagged. PNC's high CFO is not treated as clean recurring cash conversion because of the large receivable release and exceptional gain. Afcons and PNC note-level reconciliation gaps remain visible.
- The contract-assets/revenue peer comparison now shows actual disclosed percentages, not the internal risk-ladder scores. NCC uses standalone borrower scope; other companies use consolidated scope.
- KAMs are areas of significant audit attention, not proof of fraud. Contingent liabilities are not automatically payable losses. Legal events must be checked for stays, appeals and later orders.
- The NSE RSS connector is live-capable and was successfully verified on the user's Windows installation in V1. V2.1 must be run locally to verify its own first sync. Financial statements and ratings remain curated research baselines; XBRL/rating auto-extraction is not yet implemented.
- Stress Lab is a transparent sensitivity overlay, not a forecast.

## Windows run instructions
1. Extract the ZIP into a folder such as `C:\EPC_CredWatch_V2`.
2. Install Python 3.10+ and enable Add Python to PATH.
3. Double-click `run_windows.bat`.
4. Keep the terminal open and visit `http://127.0.0.1:8000`.

## API endpoints
- `GET /api/data` — curated company dataset and ECRI output.
- `GET /api/companies` — issuer summary and scores.
- `GET /api/company/{symbol}` — full company detail.
- `GET /api/events` — live NSE RSS events with optional company, search and severity filters.
- `GET /api/health` — last refresh status and provenance.
- `POST /api/refresh` — manual feed refresh.
- `GET /api/config` — product configuration.

## Next gates before publication
1. Reconcile every ECRI input to original annual-report pages and close open data-quality items.
2. Add automated NSE XBRL extraction for new quarterly/annual results.
3. Add rating-agency and issuer IR document monitors.
4. Add protected refresh/admin controls and persistent cloud database.
5. Test calculations, scenario sensitivity, mobile layout, source links and deployment behaviour.


## Version 3.0 – Credit Decision Intelligence

Version 3.0 adds an interactive Credit Decision Board designed for a bank / project-finance credit analyst. It allows the analyst to select a borrower, define the credit action (new exposure, renewal, enhancement or annual review), choose a facility type, repayment source and security / cash-flow control, and optionally enter a requested facility amount.

The board displays:
- A provisional ECRI risk meter and a separate evidence-confidence meter.
- Risk, evidence, forensic and facility-structure gates.
- A borrower-specific suggested credit pathway.
- Conditions before credit action, early-warning triggers and evidence required to size a facility.
- An exportable decision-board memo and direct links to the full borrower analysis.

Important guardrails:
- The requested amount is user-entered only. The prototype does not calculate a sanctioned limit or approved exposure.
- Facility structure can improve control design but does not reduce ECRI.
- ECRI is not a probability of default, external rating or automated approve / decline decision.
- Evidence gaps reduce confidence and trigger reconciliation; missing values are not treated as zero.
- Credit recommendations require human review and verification of borrower identity, project cash flows, lender conduct, collateral and policy limits.

Additional V3.0 data / visual upgrades:
- KEC FY26 secured order book corrected to ₹36,267 crore; order book plus L1 is shown separately as exceeding ₹40,000 crore.
- KEC FY26 net debt including acceptances populated at ₹6,722 crore, with underlying net debt excluding acceptances ₹4,601 crore and acceptances ₹2,120.73 crore disclosed separately.
- KEC EPC working-capital anatomy now includes trade acceptances.
- KEC financial trajectory uses separate revenue and PAT scales.
- KEC cash-flow bridge is rendered as a cumulative waterfall rather than magnitude-only bars.
- Underlying workbook adds Decision_Board_Logic and Facility_Sizing_Guardrails worksheets.

Run locally on Windows:
1. Extract the ZIP.
2. Double-click `run_windows.bat`.
3. Open `http://127.0.0.1:8000`.


## Version 3.1 – Live Credit Impact Overlay

Each portfolio-matched NSE event now carries a transparent rule-based analyst triage assessment: review priority, direction, rationale and suggested analyst action. The event is linked to the issuer's curated ECRI baseline, evidence confidence and existing decision posture. The review-priority metric is not a calibrated risk score, probability of default or automatic ECRI adjustment. Analysts must inspect the original exchange filing and independently assess materiality.
