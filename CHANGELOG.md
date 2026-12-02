# EPC CredWatch 2.1 — Changelog

- Replaced the basic V1 landing dashboard with a multi-module credit intelligence workspace.
- Added portfolio cockpit with ECRI ranking, risk distribution infographic, risk heatmap, PAT-versus-CFO chart, priority alerts and decision matrix.
- Added six detailed company profiles with FY22–FY26 trend charts, FY26 CFO bridge, EPC working-capital anatomy, H1 FY27 pulse, rating tracker, forensic flags and source lineage.
- Added ratio dashboard and five-year financial statement explorer.
- Added earnings-quality diagnostics: CFO/PAT, working-capital movement / pre-working-capital cash, contract asset and receivable concentration, exceptional gain / PBT, receivable release / CFO and CFO / EBITDA.
- Added weighted ECRI contribution table so each score can be traced to component risk scores and weights.
- Corrected peer benchmarking to show actual disclosed contract-assets/revenue percentages rather than internal risk-ladder scores; NCC's standalone scope is explicitly flagged.
- Added Stress & Scenario Lab for cash conversion, collection delay, contract assets, leverage, margin and forensic event sensitivity.
- Added company-specific AI investigation prompt pack for second-pass analysis in ChatGPT / Claude, with source URLs and scope caveats.
- Retained the NSE RSS connector and live disclosure page.
- Added a consolidated underlying data and calculation workbook and included the three supporting research workbooks.


## Version 3.0 – Credit Decision Intelligence
- Replaced the basic Credit Decisions landing page with an interactive Credit Decision Board.
- Added borrower, exposure action, facility type, repayment source, security / cash-flow control and requested amount inputs.
- Added separate ECRI and evidence-confidence meters plus risk, evidence, forensic and structure gates.
- Added conditional posture, conditions precedent, monitoring triggers, missing evidence checklist and exportable decision memo.
- Added direct navigation from each Company Analysis profile to the Decision Board.
- Clarified that facility sizing is not determined without cash-flow forecasts, lender exposure, project economics, collateral / borrowing-base and lender risk appetite.
- Corrected KEC FY26 order book to ₹36,267 Cr (order book plus L1 >₹40,000 Cr) and FY26 net debt including acceptances to ₹6,722 Cr.
- Added KEC trade acceptances of ₹2,120.73 Cr to the EPC working-capital anatomy and workbook.
- Replaced the magnitude-only KEC cash-flow bars with a cumulative waterfall and separated revenue / PAT chart scales.
- Updated application version to 3.0.0.


## 4.0.0 — Portfolio Early-Warning Intelligence
- Added EWPI v1.0: financial warning signals (maximum 70 points) plus live NSE event signals (maximum 30 points).
- Added issuer-level early-warning rankings, source-linked financial signals and a unified analyst action queue.
- Added event-age decay and category-level event deduplication; repeated notices remain visible without being double-counted.
- Added downloadable EWS Excel report with portfolio summary, issuer ranking, analyst queue, signal detail and methodology.
- Added unit tests and GitHub Actions quality checks.
- Preserved ECRI as a separate baseline model; EWPI does not modify ECRI or represent PD.

- Frontend: added dedicated Portfolio Early Warning Centre, portfolio cockpit snapshot, decision-board linkage, analyst action queue and EWS workbook download.
- Version metadata updated to 4.0.
