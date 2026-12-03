"""Daily / weekly / monthly bilingual trend summaries, grounded in the analyzed items.

Search visibility and AI news are summarized separately (one model call each) so they never mix.
Every trend and insight must cite item ids; ids that were not in the prompt are dropped.
"""
import json
import os
import re
from datetime import datetime, timedelta, timezone

from . import db
from .analyze import _call_anthropic, _call_gemini

HKT = timezone(timedelta(hours=8))

# limit = max items fed to the model per section
PERIODS = {
    "daily": {"days": 1, "limit": 16, "min_score": 6, "label": "the last 24 hours"},
    "weekly": {"days": 7, "limit": 26, "min_score": 6, "label": "the last 7 days"},
    "monthly": {"days": 30, "limit": 36, "min_score": 7, "label": "the last 30 days"},
}

SECTION_DEFS = {
    "search": (
        "SEARCH VISIBILITY news: SEO, GEO (generative engine optimization), AIO (AI Overviews / AI Mode in "
        "Google Search), AEO (answer engine optimization, structured data, snippets) and SXO (search experience: "
        "UX, CRO, Core Web Vitals)",
        "someone working on SEO, GEO and content strategy",
    ),
    "ai": (
        "GENERAL AI news: LLM and model updates, company news (launches, funding, deals, leadership), AI products "
        "and tools, research, and policy and safety",
        "someone who follows the AI industry to inform content and strategy",
    ),
}

PROMPT = """You write one section of an intelligence briefing. This section covers {definition}.
Period covered: {label}. The data actually spans {coverage} day(s); this section has {count} items. {coverage_note}

Use ONLY the numbered items below. Do not invent facts, numbers, products, dates or sources, and do not bring in other AI or search stories that are not in the list.
Prefer patterns that appear in several items over one-off stories. Keep names, product names and figures exactly as the items give them.

Return ONLY one JSON object with these keys:
- "headline_zh", "headline_en": ONE sentence naming the single most important development of the period
- "overview_zh", "overview_en": a detailed briefing paragraph of 6 to 9 sentences. Lead with the biggest developments, name the companies, products and figures involved, explain how the stories connect and what changed compared with before, and end with what to watch. No filler, no generic statements.
- "overview_source_ids": ids of the items the overview draws on
- "trends": 3 to 5 objects {{"title_zh", "title_en", "body_zh", "body_en", "source_ids": [ids]}}. body = 2-3 sentences on what is happening and why it is gaining momentum.
- "insights": 3 to 4 objects {{"zh", "en", "source_ids": [ids]}}: interpretation, implications, risks or opportunities. This is interpretation, not fact.
- "actions": 2 to 3 objects {{"zh", "en"}}: concrete next steps for {audience}.

All "_zh" fields and the "zh" fields must be Traditional Chinese (繁體中文). All "_en" fields and the "en" fields must be English and say the same thing.

Items:
{items}
"""


def _extract_obj(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("No JSON object in response")
    return json.loads(m.group(0))


def _select_items(conn, section, days, limit, min_score, start=None, end=None):
    if start:  # a fixed calendar window, e.g. one past month
        lo, hi = start, end
    else:
        lo = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
        hi = "9999-12-31 00:00:00"
    return conn.execute(
        "SELECT * FROM items WHERE analyzed=1 AND section=? AND score>=? "
        "AND datetime(COALESCE(published, fetched_at)) >= datetime(?) "
        "AND datetime(COALESCE(published, fetched_at)) < datetime(?) ORDER BY score DESC, id DESC LIMIT ?",
        (section, min_score, lo, hi, limit),
    ).fetchall()


def _coverage_days(conn):
    r = conn.execute("SELECT MIN(datetime(COALESCE(published, fetched_at))) AS d FROM items WHERE analyzed=1").fetchone()
    if not r or not r["d"]:
        return 0
    first = datetime.strptime(r["d"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    return max(1, (datetime.now(timezone.utc) - first).days + 1)


def _clean_refs(obj, valid):
    def ids(x, key="source_ids"):
        return [i for i in dict.fromkeys(x.get(key, [])) if isinstance(i, int) and i in valid]

    obj["overview_source_ids"] = ids(obj, "overview_source_ids")
    for k in ("trends", "insights"):
        out = []
        for x in obj.get(k, []):
            x["source_ids"] = ids(x)
            if x["source_ids"]:  # drop anything that cannot be traced to a source
                out.append(x)
        obj[k] = out
    return obj


def _section(conn, call, section, period, cfg, cov):
    # search items are scarcer, so allow one point lower
    min_score = cfg["min_score"] - (1 if section == "search" else 0)
    items = _select_items(conn, section, cfg["days"], cfg["limit"], min_score, cfg.get("start"), cfg.get("end"))
    if len(items) < 3:
        print(f"  [skip] {period}/{section}: only {len(items)} qualifying items")
        return None
    note = (
        f"The database only holds {cov} day(s) of data, so say clearly that this {period} view is based on limited history."
        if cov < cfg["days"]
        else ""
    )
    block = "\n".join(
        f'[{r["id"]}] ({r["topic"]}, score {r["score"]}, {r["source"]}) {r["title"]} - {r["summary_en"] or r["snippet"] or ""}'
        for r in items
    )
    definition, audience = SECTION_DEFS[section]
    prompt = PROMPT.format(
        definition=definition, label=cfg["label"], coverage=cov, count=len(items),
        coverage_note=note, audience=audience, items=block,
    )
    obj = _clean_refs(_extract_obj(call(prompt)), {r["id"] for r in items})
    if not obj.get("trends"):
        print(f"  [warn] {period}/{section}: model returned no traceable trends")
        return None
    obj["item_count"] = len(items)
    return obj


def _month_cfg(conn, month):
    """Config for summarizing one past calendar month, e.g. '2026-11'."""
    first = datetime.strptime(month + "-01", "%Y-%m-%d")
    nxt = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
    start, end = first.strftime("%Y-%m-%d 00:00:00"), nxt.strftime("%Y-%m-%d 00:00:00")
    cfg = dict(PERIODS["monthly"], days=(nxt - first).days, label=f"the month of {month}", start=start, end=end)
    # coverage = number of distinct days that actually have analyzed items in that month
    n = conn.execute(
        "SELECT COUNT(DISTINCT date(COALESCE(published, fetched_at))) FROM items WHERE analyzed=1 "
        "AND datetime(COALESCE(published, fetched_at)) >= datetime(?) AND datetime(COALESCE(published, fetched_at)) < datetime(?)",
        (start, end),
    ).fetchone()[0]
    return cfg, n


def generate(conn, period, month=None):
    if month:
        cfg, cov = _month_cfg(conn, month)
    else:
        cfg = PERIODS[period]
        cov = min(cfg["days"], _coverage_days(conn))
    provider = os.getenv("LLM_PROVIDER", "gemini").lower()
    call = _call_gemini if provider == "gemini" else _call_anthropic
    sections = {}
    for section in ("search", "ai"):
        try:
            sections[section] = _section(conn, call, section, period, cfg, cov)
        except Exception as ex:
            print(f"  [warn] {period}/{section} failed: {ex}")
            sections[section] = None
    if not any(sections.values()):
        print(f"[skip] {period}: nothing generated")
        return False
    now = datetime.now(HKT)
    key = month or (now.strftime("%Y-%m") if period == "monthly" else now.strftime("%Y-%m-%d"))
    data = {
        "period": period,
        "key": key,
        "sections": sections,
        "item_count": sum(s["item_count"] for s in sections.values() if s),
        "coverage_days": cov,
        "window_days": cfg["days"],
        "generated_at": now.strftime("%Y-%m-%d %H:%M"),
    }
    conn.execute(
        "INSERT OR REPLACE INTO summaries (period, key, data) VALUES (?,?,?)",
        (period, key, json.dumps(data, ensure_ascii=False)),
    )
    conn.commit()
    got = ", ".join(f"{k}: {len(v['trends'])} trends" for k, v in sections.items() if v)
    print(f"[ok] {period} summary {key} ({got})")
    return True


def due_periods(now=None):
    """Daily every run, weekly on Mondays, monthly on the 1st (Hong Kong time)."""
    now = now or datetime.now(HKT)
    p = ["daily"]
    if now.weekday() == 0:
        p.append("weekly")
    if now.day == 1:
        p.append("monthly")
    return p


def run(periods):
    conn = db.connect()
    for p in periods:
        try:
            period, _, month = p.partition(":")      # "monthly:2026-11" summarizes that calendar month
            generate(conn, period, month or None)
        except Exception as ex:
            print(f"[warn] {p} summary failed: {ex}")
    conn.close()
