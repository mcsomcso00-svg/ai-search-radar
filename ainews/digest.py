import html
import os
from datetime import datetime, timedelta, timezone

import requests

from . import db

TG_LIMIT = 3900


def build(max_items, min_score):
    conn = db.connect()
    rows = conn.execute(
        "SELECT * FROM items WHERE analyzed=1 AND sent=0 AND score>=? ORDER BY score DESC, id DESC LIMIT ?",
        (min_score, max_items),
    ).fetchall()
    conn.close()
    return rows


def format_messages(rows):
    hkt = timezone(timedelta(hours=8))
    today = datetime.now(hkt).strftime("%Y-%m-%d")
    if not rows:
        return [f"<b>AI &amp; GEO/SEO Digest · {today}</b>\n\nNothing important today."]
    header = f"<b>AI &amp; GEO/SEO Digest · {today}</b>\n{len(rows)} items worth your time\n"
    blocks = []
    e = html.escape
    for n, r in enumerate(rows, 1):
        blocks.append(
            f"\n<b>{n}. {e(r['title'])}</b>\n"
            f"🏷 {e(r['topic'] or '')} · ⭐ {r['score']}/10\n"
            f"{e(r['summary'] or '')}\n"
            f"💡 <i>{e(r['why'] or '')}</i>\n"
            f"🔗 <a href=\"{e(r['url'], quote=True)}\">{e(r['source'])}</a>\n"
        )
    msgs, cur = [], header
    for b in blocks:
        if len(cur) + len(b) > TG_LIMIT:
            msgs.append(cur)
            cur = ""
        cur += b
    msgs.append(cur)
    return msgs


def send_telegram(messages):
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]
    for m in messages:
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": m,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
            timeout=20,
        )
        r.raise_for_status()


def mark_sent(rows):
    conn = db.connect()
    conn.executemany("UPDATE items SET sent=1 WHERE id=?", [(r["id"],) for r in rows])
    # analyzed items that scored too low should not resurface
    conn.execute("UPDATE items SET sent=1 WHERE analyzed=1 AND sent=0")
    conn.commit()
    conn.close()
