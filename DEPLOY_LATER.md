# Publication gate — do not deploy this version yet

This build is intentionally prepared for local product testing first. Publish only after the following checks are completed:

1. Verify all six companies' FY26 figures and key ECRI inputs against the original annual-report / audited-result pages.
2. Resolve or explicitly retain the Afcons contract-asset classification reconciliation, PNC receivable-note reconciliation, and NCC standalone-versus-consolidated scope mismatch.
3. Confirm the current V3.0 instance successfully fetches the NSE RSS feed on the user's Windows machine.
4. Test every dashboard tab, company selector, filter, memo export and AI investigation prompt-copy action.
5. Test Stress Lab with baseline and non-zero scenarios; verify that zero-shock output equals the baseline ECRI.
6. Add authentication / rate limiting for manual refresh, persistent database storage and safe environment configuration for public hosting.
7. Test mobile and desktop layouts and confirm that no local secrets or personal data are in the repository.

The V3.0 product is a decision-support prototype. ECRI is not a probability of default, external rating, statistically calibrated model or automated lending decision.


Version 3.0 adds an interactive decision board. It remains local-first; do not publish until the validation and security checks above are completed.
