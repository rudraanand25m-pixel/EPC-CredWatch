# Publish EPC CredWatch 4.0 using GitHub + Render

## 1. Create the GitHub repository
- Sign in to GitHub.
- Click **New repository**.
- Name it `epc-credwatch`.
- Choose **Private** for an academic project unless you intentionally want the source code public.
- Create the repository. Do not initialise it with another README, licence or .gitignore because this folder already contains those files.

## 2. Upload this project's files
- Extract the GitHub-ready ZIP on your computer.
- Open the extracted `EPC_CredWatch_GitHub_Repo` folder.
- In the GitHub repository, choose **Add file → Upload files**.
- Upload the *contents* of the folder, not the outer folder itself.
- Confirm that `app.py`, `risk_engine.py`, `data.json`, `requirements.txt`, `render.yaml`, `static/index.html`, `tests/`, `scripts/` and `.github/workflows/` are visible in the repository.
- Commit the files to the `main` branch.

## 3. Deploy on Render
- Sign in to Render and connect your GitHub account if prompted.
- Choose **New → Blueprint**.
- Select the `epc-credwatch` repository.
- Render should detect the root-level `render.yaml`.
- Review the service settings and choose **Apply** / **Deploy**.
- Wait until the service status is **Live**. Render will assign a public `onrender.com` URL.

## 4. Verify before sharing
Replace `<your-render-url>` with the actual URL assigned by Render:
- `<your-render-url>/` — dashboard opens.
- `<your-render-url>/api/health` — health endpoint responds.
- `<your-render-url>/api/early-warning` — six-company EWPI report responds.
- `<your-render-url>/api/early-warning/export.xlsx` — five-sheet EWS workbook downloads.
- `<your-render-url>/api/data` — six-company dataset responds.
- Test company selector, peer benchmarking, forensic lab, credit decision board, Early Warning Centre, Stress Lab, Live Disclosures and EWS Excel export.
- Confirm the public demo does not expose a manual refresh action.

## Important hosting note
The included `render.yaml` uses Render's free plan and stores the SQLite event history under `/tmp`, which is ephemeral. The curated company dataset is included in `data.json`; the live NSE feed is fetched again after startup. Event history may reset after a restart or spin-down. For persistent event history, use `render.paid.yaml` as the Blueprint file and check Render's current service and disk pricing before applying it.

## Security / repository note
The demo is configured read-only for anonymous visitors (`CREDWATCH_ALLOW_MANUAL_REFRESH=false`). Do not commit `.env`, credentials, personal data or local database files. A private GitHub repository can still be connected to Render after authorising Render's GitHub access.
