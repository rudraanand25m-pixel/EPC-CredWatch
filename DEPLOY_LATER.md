# EPC CredWatch 4.0 — Publication Verification Gate

The 4.0 feature build is committed to the main branch and its automated GitHub Actions checks have passed. Complete the following live / human checks before presenting or submitting the deployed application.

## Required live checks
1. Confirm Render has deployed the latest main-branch commit.
2. Open the dashboard and hard-refresh the browser.
3. Verify all navigation sections: Portfolio Cockpit, Company Analysis, Peer Benchmarking, Forensic Lab, Credit Decision Board, Early Warning Centre, Stress & Scenario Lab, Live Disclosures and Methodology & Data.
4. Confirm `GET /api/early-warning` returns six issuer records.
5. Download `GET /api/early-warning/export.xlsx` and verify the five worksheets open in Excel.
6. Check original filing links and the last successful NSE sync timestamp.
7. Confirm the Decision Board shows the selected issuer's EWPI overlay while ECRI remains separate.
8. Test the Stress Lab at zero shock and with at least one non-zero scenario.
9. Check desktop and mobile layouts.

## Data and governance checks
- Reconcile the Afcons contract-asset classification, PNC receivable-note difference and NCC standalone-versus-consolidated borrower scope before any real credit use.
- Keep financial statements labelled as curated baseline data; the NSE RSS connector does not automatically refresh financial statements or ratings.
- Verify legal matters against current court / regulator status, including stays, appeals and subsequent orders.
- Do not describe ECRI or EWPI as a probability of default, external rating or lending decision.
- Do not infer fraud from key audit matters or an event category.
- Confirm missing values remain unavailable rather than being treated as zero.

## Hosting limitations
The free Render configuration uses SQLite under `/tmp`, which is ephemeral and may reset after a restart or spin-down. It also disables anonymous manual refresh. The NSE connector fetches on startup and polls every 15 minutes while the service is running. Use the paid persistent-disk blueprint only if persistence is required and after checking current Render pricing.

**Automated tests passed; live Render deployment and browser verification are separate manual gates.**
