# EPC CredWatch 4.0 — Final Submission Checklist

## Repository and application
- [ ] GitHub main branch is at the latest commit.
- [ ] GitHub Actions quality checks pass.
- [ ] Render deployment is Live and uses the latest main-branch commit.
- [ ] Dashboard opens and all navigation sections load.
- [ ] Browser hard refresh completed after deployment.

## Functional checks
- [ ] Portfolio cockpit loads the six issuer baseline.
- [ ] Company analysis and peer benchmarking render.
- [ ] Forensic lab loads evidence flags and source links.
- [ ] Credit Decision Board changes with selected issuer and displays the EWS overlay.
- [ ] Stress & Scenario Lab recalculates when inputs change and reset works.
- [ ] Live Disclosures loads stored NSE events and original filing links.
- [ ] Early Warning Centre loads issuer rankings and the unified action queue.
- [ ] EWS Excel export downloads and opens with all five worksheets.
- [ ] Methodology & Data explains ECRI, EWPI, data lineage and limitations.

## Data and governance checks
- [ ] Verify the displayed research cut-off and latest NSE sync timestamp.
- [ ] Confirm financial baseline is labelled curated, not automatically refreshed.
- [ ] Confirm live event triage does not alter ECRI.
- [ ] Confirm missing data is shown as unavailable, not zero.
- [ ] Confirm standalone / consolidated scope notes remain visible.
- [ ] Open a sample original filing and verify its source URL.
- [ ] Review the EWS export and ensure it is a snapshot, not a sanctioned-credit recommendation.

## Final presentation
- [ ] Use the deployed URL for the demonstration.
- [ ] Keep the README, EWPI methodology and underlying workbook in the submission folder.
- [ ] Include screenshots of the Portfolio Cockpit, Company Analysis, Credit Decision Board, Live Disclosures and Early Warning Centre.
- [ ] State clearly that ECRI and EWPI are provisional analyst tools and not calibrated PD models.

**Important:** A GitHub commit does not by itself confirm that Render has deployed the latest code. Verify the deployment status and live app before submitting.
