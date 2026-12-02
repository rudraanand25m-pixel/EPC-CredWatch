from __future__ import annotations

import asyncio
import hashlib
import html
import json
import os
import re
import sqlite3
import threading
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET

import requests
from fastapi import FastAPI, Query, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.responses import StreamingResponse
from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from risk_engine import build_early_warning_report

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DATA_PATH = BASE_DIR / "data.json"
DB_PATH = Path(__import__("os").environ.get("CREDWATCH_DB_PATH", str(BASE_DIR / "credwatch.db")))
REFRESH_INTERVAL_SECONDS = 900
ALLOW_MANUAL_REFRESH = os.environ.get("CREDWATCH_ALLOW_MANUAL_REFRESH", "true").lower() == "true"
REQUEST_TIMEOUT_SECONDS = 25

FEEDS = [{
    "key": "nse_announcements",
    "name": "NSE Corporate Announcements RSS",
    "url": "https://nsearchives.nseindia.com/content/RSS/Online_announcements.xml",
}]

COMPANY_ALIASES = {
    "AFCONS": ["afcons infrastructure", "afcons infrastructure limited", "afcons"],
    "KPIL": ["kalpataru projects international", "kalpataru projects international limited", "kalpataru projects", "kpil"],
    "KEC": ["kec international", "kec international limited"],
    "NCC": ["ncc limited", "ncc ltd"],
    "PNCINFRA": ["pnc infratech", "pnc infratech limited"],
    "GPTINFRA": ["gpt infraprojects", "gpt infraprojects limited"],
}
REFRESH_LOCK = threading.Lock()


def load_data() -> dict[str, Any]:
    with DATA_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


DATA = load_data()
COMPANY_BY_SYMBOL = {c["symbol"]: c for c in DATA["companies"]}


class StripHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str):
        self.parts.append(data)

    def text(self) -> str:
        return re.sub(r"\s+", " ", " ".join(self.parts)).strip()


def strip_html(value: str | None) -> str:
    if not value:
        return ""
    parser = StripHTML()
    try:
        parser.feed(html.unescape(value))
        return parser.text()
    except Exception:
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(value))).strip()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_date(value: str | None) -> str | None:
    if not value:
        return None
    try:
        dt = parsedate_to_datetime(value.strip())
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat(timespec="seconds")
    except Exception:
        pass
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat(timespec="seconds")
    except Exception:
        return None


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def child_text(element: ET.Element, names: set[str]) -> str:
    for child in list(element):
        if local_name(child.tag) in names:
            return "".join(child.itertext()).strip()
    return ""


def entry_link(element: ET.Element) -> str:
    for child in list(element):
        if local_name(child.tag) == "link":
            href = child.attrib.get("href")
            if href:
                return href.strip()
            if child.text:
                return child.text.strip()
    return ""


def match_companies(text: str) -> list[str]:
    haystack = re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    found = []
    for symbol, aliases in COMPANY_ALIASES.items():
        for alias in aliases:
            needle = re.sub(r"[^a-z0-9]+", " ", alias.lower()).strip()
            if needle and re.search(r"(?<![a-z0-9])" + re.escape(needle) + r"(?![a-z0-9])", haystack):
                found.append(symbol)
                break
    return found


def classify_event(text: str) -> dict[str, str]:
    t = text.lower()
    rules = [
        ("Legal / regulatory", "critical", ["debar", "blacklist", "show cause", "termination", "arbitration", "guarantee invoked", "performance bank guarantee", "court order", "litigation"]),
        ("Rating action", "high", ["rating action", "rating rationale", "downgrade", "upgrade", "rating watch", "negative outlook", "reaffirmed", "credit rating"]),
        # Reserve high audit severity for substantive audit qualifications or auditor exits.
        # A generic reference to an auditor in a board/KMP/RTA change notice is not enough.
        ("Audit / governance", "high", ["key audit matter", "qualified opinion", "emphasis of matter", "resignation of auditor", "auditor resignation", "fraud", "related party", "adverse opinion", "disclaimer of opinion", "audit qualification", "material weakness"]),
        ("Board / management change", "medium", [
            "resignation of director", "resignation of kmp", "resignation of smp",
            "resignation of senior management", "change in directors", "change in director",
            "change in management", "change in kmp", "change in smp",
            "appointment of director", "appointment of kmp", "appointment of smp",
            "appointment of senior management", "cessation of director", "cessation of kmp",
            "change in auditor", "change of auditor", "appointment of auditor",
            "change in rta", "change of rta", "appointment of rta",
            "registrar and transfer agent",
        ]),
        ("Financial results", "medium", ["financial results", "quarter ended", "audited financial", "unaudited financial", "results for the"]),
        ("Order / project", "medium", ["letter of award", "loa", "order book", "contract awarded", "work order", "l1 bidder", "letter of acceptance", "project award"]),
        ("Board / corporate action", "low", ["board meeting", "dividend", "record date", "annual general meeting", "postal ballot"]),
    ]
    for category, severity, needles in rules:
        if any(n in t for n in needles):
            return {"category": category, "severity": severity}
    return {"category": "Other disclosure", "severity": "low"}


def assess_credit_impact(text: str, classification: dict[str, str]) -> dict[str, Any]:
    """Transparent rule-based triage overlay; never changes the underlying ECRI."""
    t = text.lower()
    category = classification.get("category", "Other disclosure")

    if category == "Legal / regulatory":
        priority, direction, label = 95, "Potentially adverse", "Legal / regulatory exposure"
        rationale = "A legal or regulatory development may affect contract eligibility, enforceability, guarantees, cash flows or operating permissions. The actual order and current legal status must be checked."
        action = "Open the original filing and underlying order; verify jurisdiction, current status, stays or appeals, affected contracts, quantified exposure and any guarantee or debarment implications. Escalate to legal and credit review."
    elif category == "Rating action":
        if any(x in t for x in ["downgrade", "negative outlook", "rating watch", "credit watch"]):
            priority, direction, label = 88, "Potentially adverse", "Rating deterioration / surveillance"
            rationale = "A downgrade, negative outlook or watch may indicate weakening credit fundamentals, but the affected instrument and agency rationale must be verified."
            action = "Confirm the agency, instrument, rating/outlook, effective date and rationale; assess covenant triggers, lender limits, borrowing costs and rating-linked facility terms."
        elif "upgrade" in t:
            priority, direction, label = 42, "Potentially positive", "Rating improvement"
            rationale = "An upgrade may improve funding access, but it does not by itself establish stronger project-level cash generation or repayment capacity."
            action = "Verify the exact instrument and agency rationale; compare the stated drivers with cash conversion, leverage, working capital and existing lender conditions."
        else:
            priority, direction, label = 55, "Monitor", "Rating surveillance update"
            rationale = "A rating reaffirmation or routine surveillance notice should be checked for outlook, instrument scope, key sensitivities and changes in the agency's rationale."
            action = "Read the rating rationale and confirm instrument coverage, outlook, key sensitivities, debt definitions and any conditions or monitoring triggers."
    elif category == "Audit / governance":
        priority, direction, label = 90, "Potentially adverse", "Audit / reporting concern"
        rationale = "A substantive audit qualification, auditor resignation, fraud-related disclosure or reporting concern warrants primary-document review; the feed label alone is not a finding of misconduct."
        action = "Review the original filing, auditor language, affected period and financial statements; assess restatement, control, covenant and lender implications and obtain management/auditor clarification."
    elif category == "Board / management change":
        if any(x in t for x in ["resignation", "cessation"]):
            priority, direction, label = 58, "Governance watch", "Leadership continuity watch"
            rationale = "A director, KMP, SMP or senior-management exit may create oversight, succession or execution-continuity questions. A resignation alone is not evidence of financial distress."
            action = "Confirm the exact role and reason for departure, replacement timeline, succession cover, signing/approval authority and any impact on key projects or control functions; review subsequent filings."
        elif any(x in t for x in ["appointment", "appointed"]):
            priority, direction, label = 40, "Monitor", "Leadership transition"
            rationale = "A key appointment may strengthen or change governance and execution capacity; assess role, experience and transition arrangements before drawing a credit conclusion."
            action = "Verify the appointee's role, experience, effective date, responsibilities and transition plan; check whether the change addresses a prior vacancy or control issue."
        else:
            priority, direction, label = 50, "Monitor", "Governance / key-function change"
            rationale = "A change involving directors, key management, an auditor or the registrar/transfer agent needs role-specific review; the announcement may be routine or material depending on context."
            action = "Identify precisely which role is changing, the reason and effective date, replacement arrangements and any impact on governance, reporting continuity or statutory compliance."
    elif category == "Financial results":
        priority, direction, label = 55, "Financial review", "Financial performance disclosure"
        rationale = "A results announcement is relevant to earnings quality and repayment capacity, but its credit direction cannot be inferred without examining the reported numbers and cash-flow context."
        action = "Compare revenue, EBITDA/PBIDT, PAT, CFO, working-capital movement, contract assets, receivables, borrowings and guidance with the curated baseline; reconcile standalone versus consolidated scope."
    elif category == "Order / project":
        if any(x in t for x in ["cancel", "termination", "withdraw", "delayed", "liquidated damages", "penalty"]):
            priority, direction, label = 82, "Potentially adverse", "Project execution / order risk"
            rationale = "A cancellation, termination, delay or penalty reference may affect order visibility, execution cash flows or contingent exposure; project-specific facts are essential."
            action = "Verify contract value, customer, reason, stage of execution, termination rights, claims/penalties, guarantees and expected cash-flow impact; update project concentration and receivable monitoring."
        else:
            priority, direction, label = 42, "Commercial review", "Order / project opportunity"
            rationale = "An order or award may improve revenue visibility, but value, margins, mobilisation funding, payment terms, execution risk and counterparty quality determine its credit value."
            action = "Verify award status and contract value; assess margin, execution period, mobilisation advances, payment milestones, retention, guarantees, customer quality and working-capital funding."
    elif category == "Board / corporate action":
        priority, direction, label = 28, "Routine monitoring", "Corporate action"
        rationale = "This is generally a routine corporate or shareholder event; check whether it has a material funding, ownership, liquidity or governance implication."
        action = "Check the record date, cash outflow, ownership or voting implications and whether the event changes liquidity, capital structure or control."
    else:
        priority, direction, label = 20, "Context review", "General disclosure"
        rationale = "The available feed text does not support a specific credit conclusion. Treat this as a context item until the original filing is reviewed."
        action = "Open the original filing, identify the event and affected business area, then decide whether it changes cash flow, project execution, leverage, governance or legal exposure."

    return {
        "review_priority": priority,
        "direction": direction,
        "label": label,
        "rationale": rationale,
        "analyst_action": action,
        "score_treatment": "No automatic ECRI adjustment. This is a rules-based analyst triage overlay, not a calibrated risk score or probability of default."
    }


def company_credit_context(symbols: list[str]) -> list[dict[str, Any]]:
    context = []
    for symbol in symbols:
        issuer = COMPANY_BY_SYMBOL.get(symbol, {})
        score = issuer.get("score") or {}
        decision = issuer.get("decision")
        if isinstance(decision, dict):
            decision = decision.get("action")
        context.append({
            "symbol": symbol,
            "name": issuer.get("name", symbol),
            "ecri": score.get("total"),
            "ecri_band": score.get("band"),
            "evidence_confidence": score.get("confidence"),
            "evidence_confidence_label": score.get("confidence_label"),
            "baseline_decision_posture": decision
        })


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS events (
            event_id TEXT PRIMARY KEY, title TEXT NOT NULL, summary TEXT, url TEXT,
            published_at TEXT, source_key TEXT NOT NULL, source_name TEXT NOT NULL,
            company_symbols TEXT NOT NULL, fetched_at TEXT NOT NULL, category TEXT, severity TEXT
        )""")
        # Upgrade an existing V1 database without losing its announcement history.
        columns = {r[1] for r in conn.execute("PRAGMA table_info(events)").fetchall()}
        if "category" not in columns:
            conn.execute("ALTER TABLE events ADD COLUMN category TEXT")
        if "severity" not in columns:
            conn.execute("ALTER TABLE events ADD COLUMN severity TEXT")
        conn.execute("""CREATE TABLE IF NOT EXISTS refresh_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT, source_key TEXT NOT NULL, source_name TEXT NOT NULL,
            status TEXT NOT NULL, attempted_at TEXT NOT NULL, succeeded_at TEXT,
            items_received INTEGER DEFAULT 0, matched_items INTEGER DEFAULT 0, message TEXT
        )""")
        conn.commit()


def parse_feed(xml_text: str) -> tuple[list[dict[str, Any]], int]:
    root = ET.fromstring(xml_text)
    entries = [e for e in root.iter() if local_name(e.tag) in {"item", "entry"}]
    output = []
    for entry in entries:
        title = strip_html(child_text(entry, {"title"}))
        description = child_text(entry, {"description", "summary", "content", "encoded"})
        summary = strip_html(description)
        link = entry_link(entry)
        guid = child_text(entry, {"guid", "id"})
        pub = child_text(entry, {"pubdate", "published", "updated", "date"})
        symbols = match_companies(f"{title} {summary} {link}")
        if not symbols:
            continue
        identity = guid or link or f"{title}|{pub}"
        event_id = hashlib.sha256(identity.encode("utf-8", "ignore")).hexdigest()
        category = classify_event(f"{title} {summary}")
        output.append({
            "event_id": event_id, "title": title or "NSE announcement",
            "summary": summary[:1800], "url": link, "published_at": parse_date(pub),
            "company_symbols": symbols, "category": category["category"], "severity": category["severity"],
        })
    return output, len(entries)


def store_events(source: dict, events: list[dict]) -> int:
    now = utc_now()
    inserted = 0
    with sqlite3.connect(DB_PATH) as conn:
        for event in events:
            cur = conn.execute("""INSERT OR IGNORE INTO events
                (event_id,title,summary,url,published_at,source_key,source_name,company_symbols,fetched_at,category,severity)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)""", (
                    event["event_id"], event["title"], event["summary"], event["url"],
                    event["published_at"], source["key"], source["name"],
                    json.dumps(event["company_symbols"]), now, event["category"], event["severity"]
                ))
            inserted += cur.rowcount
        conn.commit()
    return inserted


def log_refresh(source, status, attempted_at, succeeded_at=None, items=0, matched=0, message=""):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""INSERT INTO refresh_log
            (source_key,source_name,status,attempted_at,succeeded_at,items_received,matched_items,message)
            VALUES (?,?,?,?,?,?,?,?)""", (source["key"], source["name"], status, attempted_at, succeeded_at, items, matched, message[:1000]))
        conn.commit()


def refresh_all() -> dict:
    if not REFRESH_LOCK.acquire(blocking=False):
        return {"status": "busy", "message": "A refresh is already running."}
    results = []
    try:
        for source in FEEDS:
            attempted = utc_now()
            try:
                response = requests.get(source["url"], timeout=REQUEST_TIMEOUT_SECONDS, headers={
                    "User-Agent": "EPC-CredWatch-Academic-Prototype/2.0 (public RSS reader)",
                    "Accept": "application/rss+xml, application/xml, text/xml, */*",
                })
                response.raise_for_status()
                events, total_items = parse_feed(response.text)
                inserted = store_events(source, events)
                succeeded = utc_now()
                log_refresh(source, "success", attempted, succeeded, total_items, len(events), f"Matched {len(events)} portfolio entries; {inserted} new.")
                results.append({"source": source["name"], "status": "success", "items_received": total_items,
                                "matched_items": len(events), "new_items": inserted, "succeeded_at": succeeded})
            except Exception as exc:
                log_refresh(source, "error", attempted, None, 0, 0, f"{type(exc).__name__}: {exc}")
                results.append({"source": source["name"], "status": "error", "message": f"{type(exc).__name__}: {exc}"})
        return {"status": "success" if any(r["status"] == "success" for r in results) else "error", "results": results}
    finally:
        REFRESH_LOCK.release()


def get_health() -> dict:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM refresh_log WHERE source_key=? ORDER BY id DESC LIMIT 1", (FEEDS[0]["key"],)).fetchone()
        count = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    if not row:
        return {"status": "not_checked", "last_attempt_at": None, "last_success_at": None,
                "message": "No sync attempt has been recorded yet.", "events_stored": count,
                "source_url": FEEDS[0]["url"], "refresh_interval_minutes": REFRESH_INTERVAL_SECONDS // 60}
    return {"status": row["status"], "last_attempt_at": row["attempted_at"], "last_success_at": row["succeeded_at"],
            "message": row["message"] or "", "events_stored": count, "items_received": row["items_received"],
            "matched_items": row["matched_items"], "source_url": FEEDS[0]["url"],
            "refresh_interval_minutes": REFRESH_INTERVAL_SECONDS // 60}


def get_events(company: str | None = None, search: str | None = None, severity: str | None = None, limit: int = 200):
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM events ORDER BY COALESCE(published_at,fetched_at) DESC LIMIT 1500").fetchall()
    result = []
    for row in rows:
        symbols = json.loads(row["company_symbols"])
        if company and company.strip().lower() not in {"all", "any"} and company.strip().upper() not in symbols:
            continue
        combined = f'{row["title"]} {row["summary"]}'.lower()
        if search and search.lower() not in combined:
            continue
        # Reclassify on read so improved rules also correct already-stored feed records.
        classification = classify_event(combined)
        sev = classification["severity"]
        if severity and severity != "all" and sev != severity:
            continue
        impact = assess_credit_impact(combined, classification)
        result.append({"id": row["event_id"], "title": row["title"], "summary": row["summary"], "url": row["url"],
                       "published_at": row["published_at"], "source": row["source_name"], "company_symbols": symbols,
                       "fetched_at": row["fetched_at"], "category": classification["category"], "severity": sev,
                       "credit_impact": impact, "company_context": company_credit_context(symbols)})
        if len(result) >= limit:
            break
    return result


app = FastAPI(title="EPC CredWatch | Integrated Credit Intelligence", version="4.0.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.on_event("startup")
async def startup_event():
    init_db()
    if __import__("os").environ.get("CREDWATCH_SKIP_INITIAL_SYNC") != "1":
        await asyncio.to_thread(refresh_all)
    asyncio.create_task(refresh_loop())


async def refresh_loop():
    while True:
        await asyncio.sleep(REFRESH_INTERVAL_SECONDS)
        await asyncio.to_thread(refresh_all)


@app.get("/")
def home():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/data")
def get_data():
    return DATA


@app.get("/api/companies")
def companies():
    return [{"symbol": c["symbol"], "name": c["name"], "score": c["score"], "cohort": c["cohort"]} for c in DATA["companies"]]


@app.get("/api/company/{symbol}")
def company(symbol: str):
    key = symbol.upper()
    if key not in COMPANY_BY_SYMBOL:
        return {"error": "Company not found"}
    return COMPANY_BY_SYMBOL[key]


@app.get("/api/events")
def events(company: str | None = None, q: str | None = None, severity: str | None = None,
          limit: int = Query(default=200, ge=1, le=500)):
    return get_events(company, q, severity, limit)


@app.get("/api/early-warning")
def early_warning():
    """Portfolio EWS derived from the curated baseline plus currently stored NSE disclosures."""
    return build_early_warning_report(DATA, get_events(limit=500), get_health())


@app.get("/api/early-warning/export.xlsx")
def export_early_warning():
    report = build_early_warning_report(DATA, get_events(limit=500), get_health())
    wb = Workbook()
    summary = wb.active
    summary.title = "Portfolio Summary"
    navy, blue, pale, white = "10233F", "356EE6", "EAF1FF", "FFFFFF"
    thin = Side(style="thin", color="DDE5EF")

    def style_header(ws, row=1):
        for cell in ws[row]:
            cell.fill = PatternFill("solid", fgColor=navy)
            cell.font = Font(color=white, bold=True, size=10)
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws.row_dimensions[row].height = 28

    def style_body(ws):
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                cell.border = Border(bottom=thin)
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

    summary.append(["EPC CredWatch 4.0 — Portfolio Early Warning Snapshot", "Value"])
    summary.append(["Model", report["model"]["name"]])
    summary.append(["Data cut-off", report["summary"]["data_as_of"]])
    summary.append(["Monitored issuers", report["summary"]["issuer_count"]])
    summary.append(["High priority", report["summary"]["high_count"]])
    summary.append(["Elevated", report["summary"]["elevated_count"]])
    summary.append(["Watch", report["summary"]["watch_count"]])
    summary.append(["Routine", report["summary"]["routine_count"]])
    summary.append(["Mean EWPI", report["summary"]["mean_ews"]])
    summary.append(["NSE events in current portfolio feed", report["summary"]["nse_event_count"]])
    summary.append(["Last successful NSE sync", report["summary"]["last_nse_sync"] or "Not available"])
    summary.append(["EWS guardrail", report["model"]["guardrail"]])
    style_header(summary)
    style_body(summary)
    summary.column_dimensions["A"].width = 38
    summary.column_dimensions["B"].width = 105

    companies = wb.create_sheet("Company EWS")
    companies.append(["Symbol", "Company", "EWPI", "EWS band", "Financial points", "Event points", "ECRI baseline", "ECRI band", "Evidence confidence", "Baseline decision posture", "Signal count", "Analyst response"])
    for c in report["companies"]:
        companies.append([c["symbol"], c["name"], c["ews_score"], c["band"], c["financial_points"], c["event_points"], c["ecri"], c["ecri_band"], c["evidence_confidence"], c["baseline_decision_posture"], c["signal_count"], c["recommendation"]])
    style_header(companies)
    style_body(companies)
    for idx, width in enumerate([13, 32, 10, 14, 16, 13, 14, 14, 18, 42, 13, 90], 1):
        companies.column_dimensions[get_column_letter(idx)].width = width

    queue = wb.create_sheet("Analyst Action Queue")
    queue.append(["Company", "Symbol", "Alert type", "Domain", "Severity", "Alert", "Evidence / detail", "Recommended analyst action", "EWS points", "Event review priority", "Publication time", "Source label", "Original source URL", "Scope / deduplication note"])
    for item in report["action_queue"]:
        queue.append([item["company"], item["symbol"], item["type"], item["domain"], item["severity"], item["title"], item["detail"], item["action"], item["points"], item.get("review_priority"), item.get("published_at"), item["source_label"], item.get("source_url"), item.get("scope_note")])
    style_header(queue)
    style_body(queue)
    for idx, width in enumerate([30, 13, 18, 22, 13, 42, 75, 85, 12, 18, 24, 30, 65, 65], 1):
        queue.column_dimensions[get_column_letter(idx)].width = width
    for row in queue.iter_rows(min_row=2):
        url_cell = row[12]
        if url_cell.value:
            url_cell.hyperlink = url_cell.value
            url_cell.style = "Hyperlink"

    signals = wb.create_sheet("Signal Detail")
    signals.append(["Company", "Symbol", "Signal domain", "Severity", "Points", "Signal", "Evidence detail", "Analyst action", "Metric", "Source label", "Source URL", "Scope note"])
    for c in report["companies"]:
        for s in c["financial_signals"]:
            signals.append([c["name"], c["symbol"], s["domain"], s["severity"], s["points"], s["title"], s["detail"], s["action"], s["metric"], s["source_label"], s["source_url"], s["scope_note"]])
    style_header(signals)
    style_body(signals)
    for idx, width in enumerate([30, 13, 22, 13, 10, 42, 75, 85, 24, 30, 65, 65], 1):
        signals.column_dimensions[get_column_letter(idx)].width = width

    methodology = wb.create_sheet("Methodology & Limits")
    methodology.append(["Item", "Definition"])
    rows = [
        ["EWPI", report["model"]["name"]],
        ["Structure", "Financial warning points capped at 70 + current NSE event points capped at 30; total 0–100."],
        ["Bands", "Routine 0–19; Watch 20–39; Elevated 40–59; High 60–100."],
        ["Financial triggers", "Negative CFO; CFO/PAT conversion; revenue / PAT contraction; operating-margin compression; deterioration in historical working-capital and debtor days; leverage increase; exceptional gains; receivable-release dependence; interim cash-flow signals; negative rating outlook / watch."],
        ["Event triggers", "NSE disclosure categories and transparent credit-impact triage; only the highest-scoring event in each category per issuer contributes, with event-age decay."],
        ["Data scope", report["model"]["scope_rule"]],
        ["Financial data freshness", report["model"]["financial_data_status"]],
        ["Live data freshness", report["model"]["event_data_status"]],
        ["No auto-rescoring", "EWPI does not modify ECRI. ECRI remains the separate provisional screening model in the curated baseline."],
        ["Limitations", report["model"]["guardrail"]],
        ["Human review", "Analysts must inspect original filings, verify borrower identity and scope, validate calculations and assess legal status before any credit action."],
    ]
    for row in rows:
        methodology.append(row)
    style_header(methodology)
    style_body(methodology)
    methodology.column_dimensions["A"].width = 30
    methodology.column_dimensions["B"].width = 120

    output = BytesIO()
    wb.save(output)
    output.seek(0)
    headers = {"Content-Disposition": 'attachment; filename="EPC_CredWatch_Early_Warning_Report.xlsx"'}
    return StreamingResponse(output, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers=headers)


@app.get("/api/health")
def health():
    return get_health()


@app.post("/api/refresh")
async def refresh():
    if not ALLOW_MANUAL_REFRESH:
        raise HTTPException(status_code=403, detail="Manual refresh is disabled in the public demo. The connector refreshes automatically while the service is running.")
    return await asyncio.to_thread(refresh_all)


@app.get("/api/config")
def config():
    return {"product": "EPC CredWatch", "version": "4.0.0", "data_mode": "Curated FY22-FY26 financial baseline + H1 FY27 pulse + live NSE RSS + ECRI + portfolio early-warning priority index + decision board + stress lab",
            "refresh_interval_minutes": REFRESH_INTERVAL_SECONDS // 60, "companies": list(COMPANY_BY_SYMBOL.keys()),
            "allow_manual_refresh": ALLOW_MANUAL_REFRESH,
            "ecri_status": "ECRI v0.9 provisional screening model; not calibrated to default probabilities or external ratings.",
            "ews_status": "EWPI v1.0 transparent rules-based analyst prioritisation overlay; not a probability of default and does not modify ECRI."}
