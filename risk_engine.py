from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any


def _num(value: Any) -> float | None:
    try:
        return None if value is None or value == "" else float(value)
    except (TypeError, ValueError):
        return None


def _pct_change(current: Any, previous: Any) -> float | None:
    c, p = _num(current), _num(previous)
    return None if c is None or p in (None, 0) else (c / p - 1) * 100


def _year(row: dict[str, Any]) -> int:
    match = re.search(r"(\d{2})$", str(row.get("year", "")))
    return int(match.group(1)) if match else 0


def _source(company: dict[str, Any], kind: str = "history") -> tuple[str | None, str]:
    urls = company.get("source_urls") or {}
    if kind == "rating":
        return (company.get("rating") or {}).get("url") or urls.get("rating"), "Credit rating rationale"
    if kind == "h1":
        return urls.get("h1_fy27") or urls.get("audited_fy26") or urls.get("epc_disclosure"), "H1 FY27 issuer / rating disclosure"
    if kind == "epc":
        return (company.get("epc_disclosures") or {}).get("url") or urls.get("epc_disclosure") or urls.get("audited_fy26"), "Annual report / EPC disclosure note"
    history = company.get("history") or []
    return (history[-1].get("source") if history else None) or urls.get("working_capital_history") or urls.get("screener_history"), "FY22–FY26 historical financial series"


def _add(out: list[dict[str, Any]], key: str, domain: str, severity: str, points: int,
         title: str, detail: str, action: str, url: str | None, source: str,
         metric: str | None = None, scope_note: str | None = None) -> None:
    out.append({
        "key": key, "domain": domain, "severity": severity, "points": points,
        "title": title, "detail": detail, "action": action,
        "source_url": url, "source_label": source, "metric": metric, "scope_note": scope_note,
    })


def assess_financial_warnings(company: dict[str, Any]) -> dict[str, Any]:
    """Rules-based financial warning signals from the curated baseline; no PD calibration."""
    history = sorted(company.get("history") or [], key=_year)
    h1, quality = company.get("h1") or {}, company.get("quality_signals") or {}
    rating, epc = company.get("rating") or {}, company.get("epc_disclosures") or {}
    signals: list[dict[str, Any]] = []
    hist_url, hist_src = _source(company)
    h1_url, h1_src = _source(company, "h1")
    rating_url, rating_src = _source(company, "rating")
    epc_url, epc_src = _source(company, "epc")
    latest = history[-1] if history else {}
    prior = history[-2] if len(history) > 1 else {}
    base = history[-3] if len(history) > 2 else (history[0] if history else {})

    cfo, pat = _num(latest.get("cfo")), _num(latest.get("pat"))
    if cfo is not None and cfo < 0:
        _add(signals, "negative_cfo", "Cash conversion", "high", 15, "Negative operating cash flow",
             f"{latest.get('year', 'Latest FY')} operating cash flow was ₹{abs(cfo):,.2f} crore negative despite reported earnings.",
             "Obtain the cash-flow bridge, receivable ageing, contract-asset certification, retention balances and project-wise collection plan.",
             hist_url, hist_src, f"CFO ₹{cfo:,.2f} Cr")
        prev_cfo = _num(prior.get("cfo"))
        if prev_cfo is not None and prev_cfo < 0:
            _add(signals, "consecutive_negative_cfo", "Cash conversion", "high", 6, "Consecutive years of negative operating cash flow",
                 f"Operating cash flow was negative in both {prior.get('year')} and {latest.get('year')}.",
                 "Escalate to a cash-conversion review and obtain monthly collections, project-wise cash flow and lender utilisation data.",
                 hist_url, hist_src, f"{prior.get('year')} and {latest.get('year')}")

    if cfo is not None and pat is not None and pat > 0:
        ratio = cfo / pat
        if ratio < 0:
            _add(signals, "cfo_pat_negative", "Earnings quality", "high", 12, "Cash flow is negative against positive reported PAT",
                 f"CFO / PAT is {ratio:.2f}x: reported profit is not converting into operating cash.",
                 "Reconcile profit to cash and test the quality, ageing and recoverability of unbilled revenue, contract assets and receivables.",
                 hist_url, hist_src, f"CFO / PAT {ratio:.2f}x")
        elif ratio < 0.5:
            _add(signals, "cfo_pat_low", "Earnings quality", "medium", 8, "Weak cash conversion of reported earnings",
                 f"CFO / PAT is {ratio:.2f}x, below the 0.50x screening threshold.",
                 "Review the cash-flow bridge and working-capital movements; distinguish recurring operating cash from timing-related releases.",
                 hist_url, hist_src, f"CFO / PAT {ratio:.2f}x")

    rev_change = _pct_change(latest.get("revenue"), prior.get("revenue"))
    if rev_change is not None and rev_change <= -5:
        _add(signals, "revenue_contraction", "Business performance", "medium", 6, "Year-on-year revenue contraction",
             f"Revenue declined {abs(rev_change):.1f}% from {prior.get('year')} to {latest.get('year')}.",
             "Review order execution, project completion, new order inflows, customer concentration and conversion of order book into billed revenue.",
             hist_url, hist_src, f"Revenue change {rev_change:.1f}%")

    pat_change = _pct_change(latest.get("pat"), prior.get("pat"))
    if pat_change is not None and pat_change <= -15:
        _add(signals, "pat_contraction", "Profitability", "medium", 8, "Material year-on-year PAT decline",
             f"PAT declined {abs(pat_change):.1f}% from {prior.get('year')} to {latest.get('year')}.",
             "Separate core operating performance from exceptional items, tax effects, finance costs and project-level margin movements.",
             hist_url, hist_src, f"PAT change {pat_change:.1f}%")

    margin, prior_margin = _num(latest.get("operating_margin")), _num(prior.get("operating_margin"))
    if margin is not None and prior_margin is not None and margin - prior_margin <= -2:
        delta = margin - prior_margin
        _add(signals, "margin_compression", "Profitability", "medium", 6, "Operating margin compression",
             f"Operating margin declined {abs(delta):.2f} percentage points year on year.",
             "Review project mix, cost overruns, subcontractor costs, claims, commodity exposure and execution slippages.",
             hist_url, hist_src, f"Margin change {delta:.2f} pp")

    wc, base_wc = _num(latest.get("working_capital_days")), _num(base.get("working_capital_days"))
    if wc is not None and base_wc is not None:
        delta = wc - base_wc
        if delta >= 30:
            _add(signals, "working_capital_deterioration", "Working capital", "high", 12, "Working-capital days have deteriorated",
                 f"Historical working-capital days increased from {base_wc:.0f} in {base.get('year')} to {wc:.0f} in {latest.get('year')} (+{delta:.0f} days).",
                 "Obtain debtor ageing, unbilled revenue, retention, inventory, payable ageing and project certification milestones; set borrower-specific collection triggers.",
                 hist_url, hist_src, f"Working-capital days +{delta:.0f}",
                 "Historical series metric; do not compare with company / rating-agency NWC measures unless definitions match.")
        elif delta >= 15:
            _add(signals, "working_capital_watch", "Working capital", "medium", 8, "Working-capital days are trending upward",
                 f"Historical working-capital days increased by {delta:.0f} days between {base.get('year')} and {latest.get('year')}.",
                 "Track receivable ageing, unbilled revenue, retention and project billing milestones at the next review.",
                 hist_url, hist_src, f"Working-capital days +{delta:.0f}",
                 "Historical series metric; do not compare with company / rating-agency NWC measures unless definitions match.")

    debtor, base_debtor = _num(latest.get("debtor_days")), _num(base.get("debtor_days"))
    if debtor is not None and base_debtor is not None and debtor - base_debtor >= 25:
        delta = debtor - base_debtor
        _add(signals, "debtor_days_deterioration", "Working capital", "high", 8, "Debtor days have increased materially",
             f"Debtor days increased from {base_debtor:.0f} in {base.get('year')} to {debtor:.0f} in {latest.get('year')} (+{delta:.0f} days).",
             "Request customer-wise ageing, disputed balances, unbilled-to-billed conversion and subsequent receipt evidence.",
             hist_url, hist_src, f"Debtor days +{delta:.0f}")

    debt, equity = _num(latest.get("borrowings")), _num(latest.get("total_equity"))
    base_debt, base_equity = _num(base.get("borrowings")), _num(base.get("total_equity"))
    de = debt / equity if debt is not None and equity not in (None, 0) else None
    base_de = base_debt / base_equity if base_debt is not None and base_equity not in (None, 0) else None
    if de is not None and base_de is not None and base_de > 0:
        growth = (de / base_de - 1) * 100
        if growth >= 25 and de >= 0.5:
            _add(signals, "leverage_increase", "Leverage", "medium", 6, "Gross borrowings-to-equity has increased",
                 f"Historical gross borrowings / equity increased from {base_de:.2f}x to {de:.2f}x (+{growth:.0f}%).",
                 "Reconcile gross debt, acceptances, leases and restricted cash; obtain lender-wise maturity, security, covenant and utilisation schedules.",
                 hist_url, hist_src, f"Gross borrowings / equity {de:.2f}x",
                 "Historical gross borrowings / equity; not the same as company-reported net debt.")

    release = _num(quality.get("receivable_release_cfo_pct"))
    if release is not None and release >= 70:
        _add(signals, "oneoff_receivable_release", "Earnings quality", "high", 8, "Reported CFO is heavily supported by receivable release",
             f"Receivable release represents {release:.1f}% of reported CFO; recurring cash generation needs separate validation.",
             "Reconcile the receivable release to balance-sheet movements, actual bank receipts, factoring / assignment and the prior-period receivable base.",
             hist_url, hist_src, f"Receivable release / CFO {release:.1f}%", quality.get("scope_note"))

    exceptional = _num(quality.get("exceptional_gain_pbt_pct"))
    if exceptional is not None and exceptional >= 25:
        _add(signals, "exceptional_gain", "Earnings quality", "medium", 6, "Reported PBT includes a material exceptional gain",
             f"Exceptional gain equals {exceptional:.1f}% of reported PBT; normalised earnings may be materially lower.",
             "Reconcile the exceptional item to the audited note and calculate recurring PBT, PAT, CFO and debt-service capacity without the one-off gain.",
             hist_url, hist_src, f"Exceptional gain / PBT {exceptional:.1f}%")

    concentration = _num(quality.get("asset_concentration_pct"))
    if concentration is not None and concentration >= 65:
        _add(signals, "contract_asset_concentration", "Working capital", "high", 6, "Contract assets / receivables are highly concentrated in the asset base",
             f"The disclosed contract-asset / receivable concentration indicator is {concentration:.1f}%.",
             "Validate certification, billing milestones, customer acceptance, retention and subsequent cash receipts; reconcile numerator and denominator scope.",
             epc_url, epc_src, f"Asset concentration {concentration:.1f}%", quality.get("scope_note"))

    h1_cfo = _num(h1.get("cfo"))
    if h1_cfo is not None and h1_cfo < 0:
        _add(signals, "h1_negative_cfo", "Interim performance", "high", 8, "Negative H1 FY27 operating cash flow",
             f"H1 FY27 reported operating cash flow was ₹{abs(h1_cfo):,.2f} crore negative.",
             "Obtain H1 cash-flow details and subsequent receipts; reconcile the movement in receivables, contract assets, retention and advances.",
             h1_url, h1_src, f"H1 FY27 CFO ₹{h1_cfo:,.2f} Cr", h1.get("scope_caveat"))

    h1_text = " ".join(str(h1.get(k) or "") for k in ("working_capital", "scope_caveat"))
    nwc_match = re.search(r"NWC\s+(\d+(?:\.\d+)?)\s+days", h1_text, re.IGNORECASE)
    if nwc_match and float(nwc_match.group(1)) >= 140:
        days = float(nwc_match.group(1))
        _add(signals, "h1_high_company_nwc", "Working capital", "medium", 0, "High company / agency working-capital metric requires reconciliation",
             f"The H1 FY27 narrative reports NWC of {days:.0f} days. This is not directly compared with the historical-series working-capital-days metric.",
             "Confirm the company / rating-agency NWC definition, period, denominator and scope; reconcile it to the historical series before using it in trend analysis.",
             h1_url, h1_src, f"Reported NWC {days:.0f} days",
             "Definition / scope watch only; contributes zero EWS points.")

    pat_decline = re.search(r"PAT declined\s+(\d+(?:\.\d+)?)%", str(h1.get("scope_caveat") or ""), re.IGNORECASE)
    if pat_decline and float(pat_decline.group(1)) >= 5:
        decline = float(pat_decline.group(1))
        _add(signals, "h1_pat_decline", "Interim performance", "low", 3, "H1 FY27 PAT declined year on year",
             f"The interim disclosure notes a {decline:.1f}% year-on-year PAT decline.",
             "Review the quarterly bridge for operating margin, finance cost, exceptional items and tax; check whether the movement persists.",
             h1_url, h1_src, f"H1 PAT change -{decline:.1f}%", h1.get("scope_caveat"))

    rating_text = f"{rating.get('long_term', '')} {rating.get('commentary', '')}".lower()
    if "negative" in rating_text or "watch" in rating_text:
        _add(signals, "negative_rating_outlook", "External rating", "medium", 8, "External rating outlook / watch requires monitoring",
             f"{rating.get('agency', 'Rating agency')} reports {rating.get('long_term', 'a negative outlook / watch')}.",
             "Read the latest rationale, verify affected instruments and facility coverage, and track the stated rating sensitivities and triggers.",
             rating_url, rating_src, str(rating.get("long_term") or ""))

    wc_metric = str(company.get("working_capital_metric") or "")
    debtor_match = re.search(r"(?:debtors|receivables)[^0-9]{0,30}(\d+(?:\.\d+)?)\s*days", wc_metric, re.IGNORECASE)
    if debtor_match and float(debtor_match.group(1)) >= 180:
        days = float(debtor_match.group(1))
        _add(signals, "agency_debtor_days_high", "Working capital", "medium", 6, "Rating-agency debtor / unbilled-revenue metric is elevated",
             f"The company-specific working-capital note references {days:.0f} debtor days including unbilled revenue. It is not assumed to be identical to the historical-series debtor-days measure.",
             "Reconcile the agency definition and obtain customer-wise ageing, billed / unbilled split, certification status and subsequent receipts.",
             rating_url, rating_src, f"Agency debtor days {days:.0f}",
             "Separate agency / company metric; not directly compared with historical-series debtor days.")

    epc_note = str(epc.get("note") or "")
    scope_note = str(quality.get("scope_note") or "")
    if re.search(r"reconcil|standalone.{0,30}consolidated|consolidated.{0,30}standalone", epc_note + " " + scope_note, re.IGNORECASE):
        _add(signals, "scope_reconciliation", "Data quality", "medium", 0, "Borrower / group scope or note reconciliation is unresolved",
             "Source notes identify a scope or reconciliation issue. Affected figures should not be combined until the borrower perimeter and note definitions are confirmed.",
             "Confirm the legal borrower and reporting perimeter; reconcile standalone and consolidated statements and annual-report notes before relying on ratios.",
             epc_url, epc_src, "Scope / note reconciliation", "Evidence-quality watch only; contributes zero EWS points.")

    raw_points = sum(s["points"] for s in signals)
    signals.sort(key=lambda s: (s["points"], s["severity"] == "high"), reverse=True)
    return {
        "financial_points": min(70, raw_points),
        "financial_points_raw": raw_points,
        "financial_cap_applied": raw_points > 70,
        "signals": signals,
    }


def _event_points(event: dict[str, Any], now: datetime) -> tuple[int, int | None]:
    impact = event.get("credit_impact") or {}
    direction = str(impact.get("direction") or "")
    priority = _num(impact.get("review_priority")) or 0
    if direction == "Potentially positive":
        base = 0
    elif direction == "Potentially adverse":
        base = 20 if priority >= 90 else 17 if priority >= 80 else 13
    elif direction == "Governance watch":
        base = 9
    elif direction == "Financial review":
        base = 10
    elif direction == "Monitor":
        base = 5
    elif direction == "Commercial review":
        base = 4
    elif direction == "Routine monitoring":
        base = 2
    else:
        base = 2 if priority > 0 else 0

    stamp = event.get("published_at") or event.get("fetched_at")
    try:
        event_date = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        if event_date.tzinfo is None:
            event_date = event_date.replace(tzinfo=timezone.utc)
        age = max(0, (now - event_date.astimezone(timezone.utc)).days)
        factor = 1.0 if age <= 30 else 0.75 if age <= 90 else 0.5 if age <= 180 else 0.25
    except (TypeError, ValueError):
        age, factor = None, 0.5
    return round(base * factor), age


def build_early_warning_report(
    data: dict[str, Any],
    events: list[dict[str, Any]] | None = None,
    health: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Combine financial warning signals and NSE disclosures into a transparent queue."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    events, health = events or [], health or {}
    companies, queue = [], []

    for issuer in data.get("companies", []):
        symbol = issuer.get("symbol", "")
        financial = assess_financial_warnings(issuer)
        linked = [e for e in events if symbol in (e.get("company_symbols") or [])]
        grouped: dict[str, list[dict[str, Any]]] = {}
        event_rows = []
        for event in linked:
            candidate, age = _event_points(event, now)
            row = {
                "id": event.get("id"), "title": event.get("title") or "NSE disclosure",
                "category": event.get("category") or "Other disclosure", "severity": event.get("severity") or "low",
                "published_at": event.get("published_at"), "fetched_at": event.get("fetched_at"),
                "url": event.get("url"), "impact": event.get("credit_impact") or {},
                "points_candidate": candidate, "age_days": age, "score_contribution": 0,
                "company_symbol": symbol, "counted_in_ews": False,
            }
            event_rows.append(row)
            grouped.setdefault(row["category"], []).append(row)

        # Deduplicate same-category events; allocate the 30-point cap transparently.
        counted = []
        for rows in grouped.values():
            rows.sort(key=lambda x: (x["points_candidate"], x["published_at"] or ""), reverse=True)
            if rows:
                counted.append(rows[0])
        counted.sort(key=lambda x: x["points_candidate"], reverse=True)
        event_raw = sum(x["points_candidate"] for x in counted)
        remaining = 30
        for row in counted:
            row["score_contribution"] = min(row["points_candidate"], remaining)
            row["counted_in_ews"] = row["score_contribution"] > 0
            remaining -= row["score_contribution"]
        for row in event_rows:
            if not row["score_contribution"] and row["points_candidate"]:
                row["deduplication_note"] = "Same disclosure category or event cap; displayed but not double-counted in EWS."
        event_points = min(30, event_raw)

        total = min(100, financial["financial_points"] + event_points)
        band = "High" if total >= 60 else "Elevated" if total >= 40 else "Watch" if total >= 20 else "Routine"
        recommendation = {
            "High": "Immediate analyst review: validate cash conversion, working-capital funding, lender conduct and material event status; consider pausing incremental unsecured exposure until key evidence gaps are resolved.",
            "Elevated": "Enhanced monitoring: obtain updated receivable ageing, project cash-flow and covenant evidence; review facility controls and collection milestones.",
            "Watch": "Targeted follow-up: monitor the named indicators and verify source definitions before changing exposure.",
            "Routine": "Routine monitoring: maintain periodic review and verify primary source documents.",
        }[band]
        score = issuer.get("score") or {}
        decision = issuer.get("decision") or {}
        companies.append({
            "symbol": symbol, "name": issuer.get("name", symbol), "ews_score": total, "band": band,
            "financial_points": financial["financial_points"], "financial_points_raw": financial["financial_points_raw"],
            "financial_cap_applied": financial["financial_cap_applied"], "event_points": event_points,
            "event_points_raw": event_raw, "ecri": score.get("total"), "ecri_band": score.get("band"),
            "evidence_confidence": score.get("confidence"), "evidence_confidence_label": score.get("confidence_label"),
            "baseline_decision_posture": decision.get("action") if isinstance(decision, dict) else decision,
            "signal_count": sum(1 for s in financial["signals"] if s["points"] > 0) + len(linked),
            "financial_signals": financial["signals"],
            "events": sorted(event_rows, key=lambda x: (x["published_at"] or x["fetched_at"] or ""), reverse=True),
            "recommendation": recommendation, "data_as_of": data.get("as_of"),
        })
        for signal in financial["signals"]:
            queue.append({
                "symbol": symbol, "company": issuer.get("name", symbol), "type": "Financial signal",
                "domain": signal["domain"], "severity": signal["severity"], "title": signal["title"],
                "detail": signal["detail"], "action": signal["action"], "points": signal["points"],
                "source_url": signal["source_url"], "source_label": signal["source_label"],
                "scope_note": signal["scope_note"], "published_at": None,
            })
        for event in event_rows:
            impact = event["impact"]
            queue.append({
                "symbol": symbol, "company": issuer.get("name", symbol), "type": "NSE disclosure",
                "domain": event["category"], "severity": event["severity"], "title": event["title"],
                "detail": impact.get("rationale") or "Review the original NSE filing before reaching a credit conclusion.",
                "action": impact.get("analyst_action") or "Open and review the original filing.",
                "points": event["score_contribution"], "review_priority": impact.get("review_priority"),
                "source_url": event["url"], "source_label": "NSE original filing",
                "scope_note": event.get("deduplication_note"),
                "published_at": event["published_at"] or event["fetched_at"],
            })

    companies.sort(key=lambda x: (x["ews_score"], x["ecri"] or 0), reverse=True)
    queue.sort(key=lambda x: (x["points"], x.get("review_priority") or 0), reverse=True)
    summary = {
        "issuer_count": len(companies),
        "high_count": sum(c["band"] == "High" for c in companies),
        "elevated_count": sum(c["band"] == "Elevated" for c in companies),
        "watch_count": sum(c["band"] == "Watch" for c in companies),
        "routine_count": sum(c["band"] == "Routine" for c in companies),
        "mean_ews": round(sum(c["ews_score"] for c in companies) / len(companies), 1) if companies else 0,
        "nse_event_count": len(events), "action_queue_count": len(queue),
        "data_as_of": data.get("as_of"), "last_nse_sync": health.get("last_success_at"),
        "nse_status": health.get("status", "not_checked"),
    }
    return {
        "model": {
            "name": "EPC Early Warning Priority Index (EWPI) v1.0",
            "type": "Transparent, rules-based analyst triage overlay",
            "financial_component_cap": 70, "event_component_cap": 30,
            "bands": [{"min": 0, "max": 19, "label": "Routine"}, {"min": 20, "max": 39, "label": "Watch"},
                      {"min": 40, "max": 59, "label": "Elevated"}, {"min": 60, "max": 100, "label": "High"}],
            "guardrail": "EWPI is a prioritisation aid, not a probability of default, external rating, forecast, credit approval or lending recommendation. It does not modify ECRI.",
            "financial_data_status": "Curated FY22–FY26 historical series and H1 FY27 issuer / rating disclosures; financial statements are not automatically refreshed by the NSE RSS connector.",
            "event_data_status": "Portfolio-matched NSE public RSS announcements; automatically polled by the application while the server is running.",
            "deduplication": "Only the highest-scoring event in each disclosure category per issuer contributes to the event component; duplicates remain visible in the action queue.",
            "scope_rule": "Standalone, consolidated, company and rating-agency measures are not combined unless definitions and reporting perimeter match. Scope and reconciliation issues are zero-point evidence alerts.",
        },
        "summary": summary, "companies": companies, "action_queue": queue,
    }
