import calendar
import html
import re
import time
from datetime import datetime, timedelta, timezone

import feedparser
import requests
import yaml

from . import db

UA = "Mozilla/5.0 (compatible; AINewsBot/1.0; personal news digest)"
MAX_AGE_HOURS = 72
TAG_RE = re.compile(r"<[^>]+>")


def _clean(text, limit=600):
    text = html.unescape(TAG_RE.sub(" ", text or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def _entry_time(entry):
    for key in ("published_parsed", "updated_parsed"):
        t = entry.get(key)
        if t:
            return datetime.fromtimestamp(calendar.timegm(t), tz=timezone.utc)
    return None


def _matches(text, keywords):
    low = text.lower()
    return any(k.lower() in low for k in keywords)


def collect_feed(feed, keywords, cutoff, override=True):
    if override and feed.get("max_age_hours"):  # slow-posting blogs get a longer lookback window
        cutoff = datetime.now(timezone.utc) - timedelta(hours=feed["max_age_hours"])
    for attempt in range(3):
        try:
            resp = requests.get(feed["url"], headers={"User-Agent": UA}, timeout=20)
        except requests.ConnectionError:  # some sites drop the first connection; retry
            if attempt < 2:
                time.sleep(4 * (attempt + 1))
                continue
            raise
        if resp.status_code == 429 and attempt < 2:  # rate limited (Google News): wait and retry
            time.sleep(12 * (attempt + 1))
            continue
        break
    resp.raise_for_status()
    parsed = feedparser.parse(resp.content)
    out = []
    for e in parsed.entries:
        ts = _entry_time(e)
        if ts and ts < cutoff:
            continue
        title = _clean(e.get("title", ""), 300)
        snippet = _clean(e.get("summary", "") or e.get("description", ""))
        url = e.get("link")
        if not url or not title:
            continue
        if (feed["type"] == "reddit" or feed.get("filter")) and not _matches(title + " " + snippet, keywords):
            continue
        out.append((url, title, feed["name"], ts.isoformat() if ts else None, snippet))
    return out


def collect_hn(cfg, keywords, cutoff):
    out = []
    since = int(cutoff.timestamp())
    for q in cfg.get("queries", []):
        r = requests.get(
            "https://hn.algolia.com/api/v1/search_by_date",
            params={
                "query": q,
                "tags": "story",
                "numericFilters": f"created_at_i>{since},points>{cfg.get('min_points', 30)}",
                "hitsPerPage": 20,
            },
            headers={"User-Agent": UA},
            timeout=20,
        )
        r.raise_for_status()
        for h in r.json().get("hits", []):
            title = h.get("title") or ""
            url = h.get("url") or f"https://news.ycombinator.com/item?id={h['objectID']}"
            if not _matches(title, keywords):
                continue
            out.append((url, title, "Hacker News", h.get("created_at"), f"{h.get('points', 0)} points on HN"))
    return out


def run(sources_path):
    with open(sources_path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    keywords = cfg.get("keywords", [])
    cutoff = datetime.now(timezone.utc) - timedelta(hours=MAX_AGE_HOURS)
    conn = db.connect()
    new_total = 0
    for feed in cfg["feeds"]:
        time.sleep(2.5 if "news.google.com" in feed["url"] else 0.8)  # Google News rate limits bursts
        try:
            items = collect_feed(feed, keywords, cutoff)
        except Exception as ex:
            print(f"[warn] {feed['name']}: {ex}")
            continue
        new = sum(db.insert_item(conn, *it) for it in items)
        new_total += new
        print(f"[ok] {feed['name']}: {len(items)} recent, {new} new")
    if cfg.get("hn"):
        try:
            items = collect_hn(cfg["hn"], keywords, cutoff)
            new = sum(db.insert_item(conn, *it) for it in items)
            new_total += new
            print(f"[ok] Hacker News: {len(items)} recent, {new} new")
        except Exception as ex:
            print(f"[warn] Hacker News: {ex}")
    conn.commit()
    conn.close()
    print(f"Collected {new_total} new items")
    return new_total
