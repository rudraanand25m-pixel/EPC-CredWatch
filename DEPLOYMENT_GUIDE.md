# EPC CredWatch 3.0 — Public Demo Deployment

## Before you publish

This is an academic demonstration product. ECRI is a provisional screening index, not a probability of default, external rating, or lending decision. The public demo is read-only: manual refresh is disabled so an anonymous visitor cannot repeatedly trigger the NSE fetch endpoint. The connector performs its normal automatic refresh at startup and every 15 minutes while the service is running.

## Option A — Free public demo (no hosting charge)

1. Create a **private** GitHub repository named `epc-credwatch`.
2. Extract this ZIP and upload the contents of this folder to the repository root. The root must contain `app.py`, `data.json`, `requirements.txt`, `render.yaml`, and `static/`.
3. Sign in to Render and choose **New → Blueprint**.
4. Connect the GitHub repository and deploy using `render.yaml`.
5. Wait for the deployment to become **Live**. Render assigns the public `onrender.com` URL.
6. Open the URL and verify `/api/health`, the portfolio cockpit, company analysis, decision board and live disclosures.

Free-service limitations: Render free web services spin down after 15 minutes without inbound traffic and can take about a minute to wake up. Their local filesystem is ephemeral, so SQLite event history is not durable across spin-downs, restarts or redeploys. The curated company dataset remains in `data.json`; on startup, the app fetches the NSE feed again. For a class demonstration, open the URL a minute or two before presenting it.

## Option B — Always-on demo with persistent event history (paid hosting)

Use `render.paid.yaml` as the Blueprint file instead of `render.yaml` (or temporarily make it the repository's `render.yaml`). It selects Render's `starter` plan and attaches a 1 GB persistent disk at `/var/data`, with SQLite stored at `/var/data/credwatch.db`. Paid compute and disk charges apply; confirm current pricing in Render before deploying.

## Public-mode safeguards

- `CREDWATCH_ALLOW_MANUAL_REFRESH=false` hides manual refresh buttons and rejects `POST /api/refresh` with HTTP 403.
- Read-only dashboard APIs remain public so the professor can explore the product.
- No credentials or secrets are required in the repository.
- Do not commit `.env`, local database files, or personal information.

## Final verification checklist

- [ ] Render deployment status is Live.
- [ ] `/api/health` returns a successful source status after initial sync.
- [ ] `/api/data` returns six companies.
- [ ] Company selector updates company-specific ECRI and evidence.
- [ ] Decision Board changes by borrower and facility structure.
- [ ] Manual refresh is hidden in public mode and `POST /api/refresh` is blocked.
- [ ] Source links open the original filings.
- [ ] Share the actual Render URL only after these checks pass.


## Version 4.0 deployment verification
After the 4.0 commit is pushed, confirm that the service deploys the latest main-branch commit. The new dashboard requires the `risk_engine.py` module and the `openpyxl` dependency (already included in `requirements.txt`). Verify:
1. `GET /api/early-warning` returns an EWPI portfolio report.
2. `GET /api/early-warning/export.xlsx` downloads the five-sheet EWS snapshot.
3. The Early Warning Centre and its links render after a hard browser refresh.
4. GitHub Actions reports a successful Python unit-test and frontend JavaScript syntax-check run.

Financial statements remain curated research inputs; only the NSE RSS connector is automatically polled.


## Version 4.0 — Early Warning Intelligence
The 4.0 release adds `risk_engine.py`, the Portfolio Early Warning Centre, the EWPI API and a generated five-sheet EWS workbook export. Keep `risk_engine.py` at the repository root alongside `app.py`. The new API routes are documented in `README.md`. GitHub Actions checks Python compilation, unit / integration tests and frontend JavaScript syntax.
