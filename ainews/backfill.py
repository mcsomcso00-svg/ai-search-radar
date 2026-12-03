"""One-off backfill of older news, e.g. everything since 1 November.

Best effort: RSS feeds only expose their most recent entries, so Hacker News (full history via Algolia)
and Google News (queried in weekly date windows) do most of the work.

Usage:  python -m ainews.backfill --since 2026-11-01
"""
import argparse
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import requests
import yaml

from . import db
from .collect import UA, _matches, collect_feed

ROOT = Path(__file__).resolve().parent.parent


def windows(start, end, days=7):
    a = start
    while a < end:
        b = min(a + timedelta(days=days), end)
        yield a, b
        a = b


def gnews_url(url, a, b):
    """Turn a Google News search URL into one limited to the date window [a, b)."""
    u = urlparse(url)
    q = {k: v[0] for k, v in parse_qs(u.query).items()}
    q["q"] = re.sub(r"\s*when:\d+[dhm]", "", q["q"]) + f" after:{a} before:{b}"
    return urlunparse(u._replace(query=urlencode(q)))


def hn_window(cfg, keywords, a, b):
    out = []
    lo = int(datetime.combine(a, datetime.min.time(), tzinfo=timezone.utc).timestamp())
    hi = int(datetime.combine(b, datetime.min.time(), tzinfo=timezone.utc).timestamp())
    for q in cfg.get("queries", []):
        for page in range(4):
            r = requests.get(
                "https://hn.algolia.com/api/v1/search_by_date",
                params={
                    "query": q,
                    "tags": "story",
                    "numericFilters": f"created_at_i>{lo},created_at_i<{hi},points>{cfg.get('min_points', 30)}",
                    "hitsPerPage": 100,
                    "page": page,
                },
                headers={"User-Agent": UA},
                timeout=30,
            )
            r.raise_for_status()
            hits = r.json().get("hits", [])
            for h in hits:
                title = h.get("title") or ""
                if _matches(title, keywords):
                    url = h.get("url") or f"https://news.ycombinator.com/item?id={h['objectID']}"
                    out.append((url, title, "Hacker News", h.get("created_at"), f"{h.get('points', 0)} points on HN"))
            if len(hits) < 100:
                break
            time.sleep(0.5)
    return out


def run(since, until, only=None):
    cfg = yaml.safe_load(open(ROOT / "sources.yaml", encoding="utf-8"))
    keywords = cfg.get("keywords", [])
    cutoff = datetime.combine(since, datetime.min.time(), tzinfo=timezone.utc)
    conn = db.connect()
    total = 0
    if only:  # backfill just the sources whose name contains this text
        cfg["feeds"] = [f for f in cfg["feeds"] if only.lower() in f["name"].lower()]
        cfg.pop("hn", None)
    for feed in cfg["feeds"]:
        gnews = "news.google.com" in feed["url"]
        urls = [gnews_url(feed["url"], a, b) for a, b in windows(since, until)] if gnews else [feed["url"]]
        found = new = 0
        for u in urls:
            time.sleep(3 if gnews else 0.8)
            try:
                items = collect_feed(dict(feed, url=u), keywords, cutoff, override=False)
            except Exception as ex:
                print(f"  [warn] {feed['name']}: {ex}", flush=True)
                continue
            found += len(items)
            new += sum(db.insert_item(conn, *it) for it in items)
        conn.commit()
        total += new
        print(f"[ok] {feed['name']}: {found} found, {new} new", flush=True)
    if cfg.get("hn"):
        found = new = 0
        for a, b in windows(since, until, days=14):
            try:
                items = hn_window(cfg["hn"], keywords, a, b)
            except Exception as ex:
                print(f"  [warn] Hacker News {a}: {ex}", flush=True)
                continue
            found += len(items)
            new += sum(db.insert_item(conn, *it) for it in items)
        conn.commit()
        total += new
        print(f"[ok] Hacker News: {found} found, {new} new", flush=True)
    conn.close()
    print(f"Backfilled {total} new items since {since}", flush=True)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True, help="YYYY-MM-DD")
    ap.add_argument("--until", help="YYYY-MM-DD (default: tomorrow)")
    ap.add_argument("--only", help="only sources whose name contains this text")
    a = ap.parse_args()
    until = date.fromisoformat(a.until) if a.until else date.today() + timedelta(days=1)
    run(date.fromisoformat(a.since), until, a.only)
