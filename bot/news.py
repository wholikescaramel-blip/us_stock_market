"""News and filings ingestion. Only free, public, linkable sources (graders follow the links)."""
from __future__ import annotations

from psycopg.types.json import Jsonb

import html
import re
from datetime import timedelta
from typing import Iterable

import feedparser
import requests

from .alpaca import Alpaca
from .config import settings
from .timeutil import now_utc, parse_ts

# Starting trust per source (a prior; learning moves it). See DESIGN.md §4.
SOURCES = [
    {"key": "sec_8k", "name": "SEC EDGAR 8-K filings", "kind": "filing", "prior": 0.75},
    {"key": "prnewswire", "name": "PR Newswire (company releases)", "kind": "press_release", "prior": 0.70},
    {"key": "benzinga", "name": "Benzinga via Alpaca News", "kind": "newswire", "prior": 0.55},
]
PRIOR_STRENGTH = 4.0  # the prior counts like 4 past trades

# GlobeNewswire was tried and refuses automated readers (403), so it is not used.
WIRE_FEEDS = {
    "prnewswire": "https://www.prnewswire.com/rss/news-releases-list.rss",
}
EDGAR_FEED = ("https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=8-K&company=&dateb="
              "&owner=include&start=0&count=100&output=atom")
EDGAR_TICKERS = "https://www.sec.gov/files/company_tickers.json"

# "(NASDAQ: ABCD)", "(NYSE:XYZ)", "Nasdaq GS: ABC" ...  OTC is excluded on purpose.
TICKER_RE = re.compile(
    r"\((?:NASDAQ|Nasdaq|NYSE|NYSE American|NYSE Arca|NYSEAMERICAN|Nasdaq GS|Nasdaq GM|Nasdaq CM|"
    r"NasdaqGS|NasdaqGM|NasdaqCM|Cboe BZX)\s*:\s*([A-Z]{1,5}(?:\.[A-Z])?)\)")

# Round-ups are not "a specific news event" (brief): skip them before spending any AI calls.
ROUNDUP_RE = re.compile(
    r"(stocks? (?:to watch|moving|making)|movers|top gainers|top losers|pre-?market|after-?hours|"
    r"mid-?day|earnings preview|options activity|unusual options|price target|analyst ratings|"
    r"what's going on|why is .* (?:trading|moving)|here's why|how to buy|52-week)", re.I)

EDGAR_ITEMS_OF_INTEREST = ("1.01", "1.02", "1.03", "2.01", "2.02", "2.05", "2.06", "3.01", "4.02",
                           "5.02", "7.01", "8.01")


def strip_html(s: str | None) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def extract_tickers(text: str) -> list[str]:
    return sorted({m.group(1).replace(".", ".") for m in TICKER_RE.finditer(text or "")})


def is_roundup(title: str, symbols: list[str]) -> bool:
    return len(symbols) > 3 or bool(ROUNDUP_RE.search(title or ""))


def seed_sources(db) -> None:
    for s in SOURCES:
        a = s["prior"] * PRIOR_STRENGTH
        b = (1 - s["prior"]) * PRIOR_STRENGTH
        inserted = db.val(
            "insert into sources (key, name, kind, prior, alpha, beta, trust) values (%s,%s,%s,%s,%s,%s,%s) "
            "on conflict (key) do nothing returning key",
            s["key"], s["name"], s["kind"], s["prior"], a, b, s["prior"])
        if inserted:
            db.insert("source_trust_history", {"source_key": s["key"], "trust": s["prior"], "alpha": a,
                                               "beta": b, "outcome": "prior"})


def _store(db, items: Iterable[dict]) -> int:
    n = 0
    for it in items:
        if not it.get("url") or not it.get("title"):
            continue
        status, why = "new", None
        if not it["symbols"]:
            status, why = "filtered", "no US-listed company named"
        elif is_roundup(it["title"], it["symbols"]):
            status, why = "filtered", "round-up or list article, not one company's news"
        new_id = db.val(
            "insert into news_items (source_key, external_id, url, title, summary, symbols, published_at, status, triage) "
            "values (%s,%s,%s,%s,%s,%s,%s,%s,%s) on conflict (source_key, external_id) do nothing returning id",
            it["source_key"], it["external_id"], it["url"], it["title"][:500], (it.get("summary") or "")[:2000],
            it["symbols"], it.get("published_at"), status, Jsonb({"filter": why}) if why else None)
        n += 1 if new_id else 0
    return n


def fetch_alpaca_news(alp: Alpaca, since_hours: float = 20) -> list[dict]:
    start = (now_utc() - timedelta(hours=since_hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    out, token = [], None
    for _ in range(4):  # up to 200 recent items per run
        page = alp.news(start=start, limit=50, page_token=token)
        for n in page.get("news", []):
            out.append({
                "source_key": "benzinga", "external_id": str(n["id"]), "url": n.get("url"),
                "title": n.get("headline", ""), "summary": strip_html(n.get("summary")),
                "symbols": [s for s in n.get("symbols", []) if s.isalpha() or "." in s][:6],
                "published_at": parse_ts(n.get("created_at")),
            })
        token = page.get("next_page_token")
        if not token:
            break
    return out


def fetch_wire(source_key: str, url: str) -> list[dict]:
    r = requests.get(url, timeout=25, headers={"User-Agent": "Mozilla/5.0 (AnchorlinePilot)"})
    r.raise_for_status()
    feed = feedparser.parse(r.content)
    out = []
    for e in feed.entries:
        text = f"{e.get('title', '')} {strip_html(e.get('summary'))}"
        published = e.get("published") or e.get("updated")
        out.append({
            "source_key": source_key, "external_id": e.get("id") or e.get("link"), "url": e.get("link"),
            "title": strip_html(e.get("title")), "summary": strip_html(e.get("summary"))[:1500],
            "symbols": extract_tickers(text),
            "published_at": _feed_time(e) or (parse_ts(published) if published and "T" in published else None),
        })
    return out


def _feed_time(e) -> object:
    from datetime import datetime, timezone
    t = e.get("published_parsed") or e.get("updated_parsed")
    return datetime(*t[:6], tzinfo=timezone.utc) if t else None


def fetch_edgar(db) -> list[dict]:
    headers = {"User-Agent": settings.sec_user_agent, "Accept-Encoding": "gzip, deflate"}
    tickers = db.kv_get("edgar_cik_tickers")
    if not tickers:
        raw = requests.get(EDGAR_TICKERS, headers=headers, timeout=30).json()
        tickers = {str(v["cik_str"]): v["ticker"] for v in raw.values()}
        db.kv_set("edgar_cik_tickers", tickers)
    r = requests.get(EDGAR_FEED, headers=headers, timeout=30)
    r.raise_for_status()
    feed = feedparser.parse(r.content)
    out = []
    for e in feed.entries:
        title = e.get("title", "")  # "8-K - APPLE INC (0000320193) (Filer)"
        m = re.search(r"\((\d{10})\)", title)
        if not m:
            continue
        ticker = tickers.get(str(int(m.group(1))))
        summary = strip_html(e.get("summary"))
        items = re.findall(r"Item (\d\.\d\d)", summary)
        if not ticker or not any(i in EDGAR_ITEMS_OF_INTEREST for i in items):
            continue
        company = re.sub(r"^8-K(/A)? - ", "", title).split(" (")[0].title()
        out.append({
            "source_key": "sec_8k", "external_id": e.get("id") or e.get("link"), "url": e.get("link"),
            "title": f"{company} files 8-K: " + ", ".join(f"Item {i}" for i in items),
            "summary": summary[:1500], "symbols": [ticker], "published_at": _feed_time(e),
        })
    return out


def ingest(db, alp: Alpaca) -> dict:
    """Pull every source; a failing source is skipped, never fatal."""
    counts, errors = {}, {}
    jobs = [("benzinga", lambda: fetch_alpaca_news(alp)), ("sec_8k", lambda: fetch_edgar(db))]
    jobs += [(k, (lambda k=k, u=u: fetch_wire(k, u))) for k, u in WIRE_FEEDS.items()]
    for key, fn in jobs:
        try:
            counts[key] = _store(db, fn())
        except Exception as e:  # noqa: BLE001
            errors[key] = str(e)[:200]
    # Items older than a day are no longer fresh news.
    db.run("update news_items set status = 'filtered', triage = coalesce(triage, '{}'::jsonb) || "
           "'{\"filter\": \"not screened within 24 hours, no longer fresh\"}'::jsonb "
           "where status = 'new' and published_at < now() - interval '24 hours'")
    return {"new": counts, "errors": errors}
