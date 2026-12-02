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
        result.append({"id": row["event_id"], "title": row["title"], "summary": row["summary"], "url": row["url"],
                       "published_at": row["published_at"], "source": row["source_name"], "company_symbols": symbols,
                       "fetched_at": row["fetched_at"], "category": classification["category"], "severity": sev})
        if len(result) >= limit:
            break
    return result


app = FastAPI(title="EPC CredWatch | Integrated Credit Intelligence", version="3.0.0")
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
    return {"product": "EPC CredWatch", "version": "3.0.0", "data_mode": "Curated FY22-FY26 financial baseline + H1 FY27 pulse + live NSE public RSS + interactive credit decision board + user-driven ECRI stress lab",
            "refresh_interval_minutes": REFRESH_INTERVAL_SECONDS // 60, "companies": list(COMPANY_BY_SYMBOL.keys()),
            "allow_manual_refresh": ALLOW_MANUAL_REFRESH,
            "ecri_status": "ECRI v0.9 provisional screening model; not calibrated to default probabilities or external ratings."}
