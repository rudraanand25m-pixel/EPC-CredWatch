from __future__ import annotations

import asyncio, hashlib, html, json, os, re, sqlite3, threading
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

BASE_DIR=Path(__file__).resolve().parent
STATIC_DIR=BASE_DIR/"static"
DATA_PATH=BASE_DIR/"data.json"
DB_PATH=Path(os.environ.get("CREDWATCH_DB_PATH",str(BASE_DIR/"credwatch.db")))
REFRESH_INTERVAL_SECONDS=900
ALLOW_MANUAL_REFRESH=os.environ.get("CREDWATCH_ALLOW_MANUAL_REFRESH","true").lower()=="true"
REQUEST_TIMEOUT_SECONDS=25
FEEDS=[{"key":"nse_announcements","name":"NSE Corporate Announcements RSS","url":"https://nsearchives.nseindia.com/content/RSS/Online_announcements.xml"}]
COMPANY_ALIASES={
"AFCONS":["afcons infrastructure","afcons infrastructure limited","afcons"],
"KPIL":["kalpataru projects international","kalpataru projects international limited","kalpataru projects","kpil"],
"KEC":["kec international","kec international limited"],
"NCC":["ncc limited","ncc ltd"],
"PNCINFRA":["pnc infratech","pnc infratech limited"],
"GPTINFRA":["gpt infraprojects","gpt infraprojects limited"]}
REFRESH_LOCK=threading.Lock()
def load_data():
    with DATA_PATH.open(encoding="utf-8") as f:return json.load(f)
DATA=load_data()
COMPANY_BY_SYMBOL={c["symbol"]:c for c in DATA["companies"]}
class StripHTML(HTMLParser):
    def __init__(self):super().__init__();self.parts=[]
    def handle_data(self,data):self.parts.append(data)
    def text(self):return re.sub(r"\\s+"," "," ".join(self.parts)).strip()
def strip_html(value):
    if not value:return ""
    p=StripHTML()
    try:p.feed(html.unescape(value));return p.text()
    except Exception:return re.sub(r"\\s+"," ",re.sub(r"<[^>]+>"," ",html.unescape(value))).strip()
def utc_now():return datetime.now(timezone.utc).isoformat(timespec="seconds")
def parse_date(value):
    if not value:return None
    try:
        dt=parsedate_to_datetime(value.strip())
        if dt.tzinfo is None:dt=dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat(timespec="seconds")
    except Exception:pass
    try:
        dt=datetime.fromisoformat(value.strip().replace("Z","+00:00"))
        if dt.tzinfo is None:dt=dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat(timespec="seconds")
    except Exception:return None
def local_name(tag):return tag.rsplit("}",1)[-1].lower()
def child_text(element,names):
    for child in list(element):
        if local_name(child.tag) in names:return "".join(child.itertext()).strip()
    return ""
def entry_link(element):
    for child in list(element):
        if local_name(child.tag)=="link":
            href=child.attrib.get("href")
            if href:return href.strip()
            if child.text:return child.text.strip()
    return ""
def match_companies(text):
    haystack=re.sub(r"[^a-z0-9]+"," ",text.lower()).strip();found=[]
    for symbol,aliases in COMPANY_ALIASES.items():
        for alias in aliases:
            needle=re.sub(r"[^a-z0-9]+"," ",alias.lower()).strip()
            if needle and re.search(r"(?<![a-z0-9])"+re.escape(needle)+r"(?![a-z0-9])",haystack):
                found.append(symbol);break
    return found
def classify_event(text):
    t=text.lower()
    rules=[
    ("Legal / regulatory","critical",["debar","blacklist","show cause","termination","arbitration","guarantee invoked","performance bank guarantee","court order","litigation"]),
    ("Rating action","high",["rating action","rating rationale","downgrade","upgrade","rating watch","negative outlook","reaffirmed","credit rating"]),
    ("Audit / governance","high",["auditor","key audit matter","qualified opinion","emphasis of matter","resignation of auditor","fraud","related party"]),
    ("Financial results","medium",["financial results","quarter ended","audited financial","unaudited financial","results for the"]),
    ("Order / project","medium",["letter of award","loa","order book","contract awarded","work order","l1 bidder","letter of acceptance","project award"]),
    ("Board / corporate action","low",["board meeting","dividend","record date","annual general meeting","postal ballot"])]
    for category,severity,needles in rules:
        if any(n in t for n in needles):return {"category":category,"severity":severity}
    return {"category":"Other disclosure","severity":"low"}
def init_db():
    DB_PATH.parent.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS events(event_id TEXT PRIMARY KEY,title TEXT NOT NULL,summary TEXT,url TEXT,published_at TEXT,source_key TEXT NOT NULL,source_name TEXT NOT NULL,company_symbols TEXT NOT NULL,fetched_at TEXT NOT NULL,category TEXT,severity TEXT)""")
        cols={r[1] for r in conn.execute("PRAGMA table_info(events)").fetchall()}
        if "category" not in cols:conn.execute("ALTER TABLE events ADD COLUMN category TEXT")
        if "severity" not in cols:conn.execute("ALTER TABLE events ADD COLUMN severity TEXT")
        conn.execute("""CREATE TABLE IF NOT EXISTS refresh_log(id INTEGER PRIMARY KEY AUTOINCREMENT,source_key TEXT NOT NULL,source_name TEXT NOT NULL,status TEXT NOT NULL,attempted_at TEXT NOT NULL,succeeded_at TEXT,items_received INTEGER DEFAULT 0,matched_items INTEGER DEFAULT 0,message TEXT)""")
        conn.commit()
def parse_feed(xml_text):
    root=ET.fromstring(xml_text);entries=[e for e in root.iter() if local_name(e.tag) in {"item","entry"}];out=[]
    for entry in entries:
        title=strip_html(child_text(entry,{"title"}));summary=strip_html(child_text(entry,{"description","summary","content","encoded"}));link=entry_link(entry);guid=child_text(entry,{"guid","id"});pub=child_text(entry,{"pubdate","published","updated","date"})
        symbols=match_companies(f"{title} {summary} {link}")
        if not symbols:continue
        identity=guid or link or f"{title}|{pub}";eid=hashlib.sha256(identity.encode("utf-8","ignore")).hexdigest();category=classify_event(f"{title} {summary}")
        out.append({"event_id":eid,"title":title or "NSE announcement","summary":summary[:1800],"url":link,"published_at":parse_date(pub),"company_symbols":symbols,"category":category["category"],"severity":category["severity"]})
    return out,len(entries)
def store_events(source,events):
    now=utc_now();inserted=0
    with sqlite3.connect(DB_PATH) as conn:
        for e in events:
            cur=conn.execute("""INSERT OR IGNORE INTO events(event_id,title,summary,url,published_at,source_key,source_name,company_symbols,fetched_at,category,severity) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(e["event_id"],e["title"],e["summary"],e["url"],e["published_at"],source["key"],source["name"],json.dumps(e["company_symbols"]),now,e["category"],e["severity"]))
            inserted+=cur.rowcount
        conn.commit()
    return inserted
def log_refresh(source,status,attempted_at,succeeded_at=None,items=0,matched=0,message=""):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""INSERT INTO refresh_log(source_key,source_name,status,attempted_at,succeeded_at,items_received,matched_items,message) VALUES(?,?,?,?,?,?,?,?)""",(source["key"],source["name"],status,attempted_at,succeeded_at,items,matched,message));conn.commit()
def refresh_feed(source):
    attempted=utc_now()
    try:
        response=requests.get(source["url"],headers={"User-Agent":"Mozilla/5.0 EPC-CredWatch academic prototype"},timeout=REQUEST_TIMEOUT_SECONDS);response.raise_for_status()
        events,total=parse_feed(response.text);inserted=store_events(source,events);log_refresh(source,"success",attempted,utc_now(),total,len(events),f"{inserted} new matched announcements");return {"status":"success","items_received":total,"matched_items":len(events),"new_items":inserted}
    except Exception as exc:
        log_refresh(source,"error",attempted,None,0,0,str(exc)[:500]);return {"status":"error","message":str(exc)[:500]}
def refresh_all():
    if not REFRESH_LOCK.acquire(blocking=False):return {"status":"busy"}
    try:return {s["key"]:refresh_feed(s) for s in FEEDS}
    finally:REFRESH_LOCK.release()
def get_health():
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory=sqlite3.Row;row=conn.execute("SELECT * FROM refresh_log ORDER BY id DESC LIMIT 1").fetchone();count=conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    return {"status":"connected" if row and row["status"]=="success" else "pending","last_refresh":dict(row) if row else None,"stored_events":count,"source":"NSE Corporate Announcements RSS"}
app=FastAPI(title="EPC CredWatch",version="3.0")
app.mount("/static",StaticFiles(directory=STATIC_DIR),name="static")
@app.on_event("startup")
async def startup():
    init_db()
    async def poll():
        while True:
            await asyncio.to_thread(refresh_all);await asyncio.sleep(REFRESH_INTERVAL_SECONDS)
    asyncio.create_task(poll())
@app.get("/")
def home():return FileResponse(STATIC_DIR/"index.html")
@app.get("/api/health")
def health():return get_health()
@app.get("/api/config")
def config():return {"allow_manual_refresh":ALLOW_MANUAL_REFRESH,"refresh_interval_seconds":REFRESH_INTERVAL_SECONDS,"feed_name":FEEDS[0]["name"]}
@app.get("/api/data")
def get_data():return DATA
@app.get("/api/companies")
def companies():return [{"symbol":c["symbol"],"name":c["name"],"ecri":c.get("ecri"),"risk_band":c.get("risk_band"),"confidence":c.get("confidence")} for c in DATA["companies"]]
@app.get("/api/company/{symbol}")
def company(symbol:str):
    for c in DATA["companies"]:
        if c["symbol"].lower()==symbol.lower():return c
    raise HTTPException(404,"Company not found")
@app.get("/api/events")
def events(company:str|None=None,search:str|None=None,severity:str|None=None,limit:int=Query(100,ge=1,le=500)):
    query="SELECT * FROM events WHERE 1=1";params=[]
    if company:query+=" AND company_symbols LIKE ?";params.append(f'%"{company.upper()}"%')
    if severity:query+=" AND severity=?";params.append(severity.lower())
    if search:query+=" AND (title LIKE ? OR summary LIKE ?)";params.extend([f"%{search}%",f"%{search}%"])
    query+=" ORDER BY COALESCE(published_at,fetched_at) DESC LIMIT ?";params.append(limit)
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory=sqlite3.Row;rows=[dict(r) for r in conn.execute(query,params).fetchall()]
    for r in rows:r["company_symbols"]=json.loads(r["company_symbols"])
    return {"events":rows,"health":get_health()}
@app.post("/api/refresh")
def manual_refresh():
    if not ALLOW_MANUAL_REFRESH:raise HTTPException(403,"Manual refresh is disabled on this deployment.")
    return refresh_all()
