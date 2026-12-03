import json
import os
import re
import time

import requests

from . import db

BATCH = int(os.getenv("ANALYZE_BATCH", "10"))  # raise for big backfills to use fewer requests

SEARCH_TOPICS = ["SEO", "GEO", "AIO", "AEO", "SXO"]
AI_TOPICS = ["LLM Updates", "Company News", "AI Products & Tools", "Research", "Policy & Safety", "Other AI"]

PROMPT = """You are a research analyst for a reader who follows two areas:

SECTION "search" = search-visibility news. Pick exactly one topic:
- "SEO": classic search engine optimization, Google ranking/algorithm/core updates, technical SEO, links
- "GEO": Generative Engine Optimization, getting cited/recommended by ChatGPT, Perplexity, Gemini, Claude, etc.
- "AIO": AI Overviews / AI Mode in Google Search and other AI-generated search results
- "AEO": Answer Engine Optimization, featured snippets, voice and answer-style results, structured data for answers
- "SXO": Search Experience Optimization, combining SEO with UX, CRO, intent satisfaction, Core Web Vitals

SECTION "ai" = general AI news. Pick exactly one topic:
- "LLM Updates": new or updated models, benchmarks, capabilities, pricing, APIs
- "Company News": OpenAI, Anthropic, Google, Meta, Microsoft, Nvidia, startups: funding, deals, leadership, launches
- "AI Products & Tools": apps, agents, developer tools, product features
- "Research": papers and technical breakthroughs
- "Policy & Safety": regulation, lawsuits, safety, copyright, ethics
- "Other AI": anything else AI related

SECTION "other" = not relevant to either area (set topic "Other", score 1-3).

For each item return a JSON object. Return ONLY a JSON array, one object per item, same order, keys:
- "id": integer, copy exactly
- "score": 1-10 importance for this reader (10 = major industry change or very actionable; <=4 = fluff, promo, off-topic)
- "section": "search" | "ai" | "other"
- "topic": one of the topics above
- "title_zh": the title translated into Traditional Chinese (繁體中文)
- "summary_zh": 1-2 factual sentences in Traditional Chinese, based only on the given title/snippet. Do not invent details.
- "summary_en": the same summary in English
- "why_zh": one sentence in Traditional Chinese on why it matters or what to do
- "why_en": the same sentence in English

Items:
{items}
"""


def _extract_json(text):
    m = re.search(r"\[.*\]", text, re.S)
    if not m:
        raise ValueError("No JSON array in response")
    return json.loads(m.group(0))


def _call_gemini(prompt):
    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2, "maxOutputTokens": 16000},
    }
    headers = {"x-goog-api-key": os.environ["GEMINI_API_KEY"], "Content-Type": "application/json"}
    for attempt in range(5):
        r = requests.post(url, json=body, headers=headers, timeout=180)
        if r.status_code in (429, 500, 503):
            wait = 15 * (attempt + 1)  # free tier is rate limited; back off and retry
            print(f"  [retry] HTTP {r.status_code}, waiting {wait}s")
            time.sleep(wait)
            continue
        if not r.ok:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
        data = r.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]
    raise RuntimeError("Gemini kept failing after retries")


def _call_anthropic(prompt):
    import anthropic  # optional dependency: pip install anthropic

    client = anthropic.Anthropic()
    msg = client.messages.create(
        model=os.getenv("CLAUDE_MODEL", "claude-haiku-5-5"),
        max_tokens=6000,
        messages=[{"role": "user", "content": prompt}],
    )
    return msg.content[0].text


def run():
    provider = os.getenv("LLM_PROVIDER", "gemini").lower()
    call = _call_gemini if provider == "gemini" else _call_anthropic
    conn = db.connect()
    rows = conn.execute("SELECT * FROM items WHERE analyzed=0 ORDER BY id DESC").fetchall()
    print(f"Analyzing {len(rows)} items with provider={provider}", flush=True)
    failures = 0
    for i in range(0, len(rows), BATCH):
        chunk = rows[i : i + BATCH]
        block = "\n".join(
            f'[id={r["id"]}] ({r["source"]}) {r["title"]}\n   {r["snippet"] or ""}' for r in chunk
        )
        try:
            results = _extract_json(call(PROMPT.format(items=block)))
        except Exception as ex:
            print(f"[warn] analysis batch failed: {ex}", flush=True)
            failures += 1
            if failures >= 3:
                print("[error] 3 batches failed in a row, stopping. Check the model name and API key.", flush=True)
                break
            continue
        failures = 0
        valid = {r["id"] for r in chunk}
        done = 0
        for res in results:
            if res.get("id") not in valid:
                continue
            conn.execute(
                "UPDATE items SET score=?, section=?, topic=?, title_zh=?, summary_zh=?, summary_en=?, "
                "why_zh=?, why_en=?, summary=?, why=?, analyzed=1 WHERE id=?",
                (
                    int(res.get("score", 0)),
                    res.get("section"),
                    res.get("topic"),
                    res.get("title_zh"),
                    res.get("summary_zh"),
                    res.get("summary_en"),
                    res.get("why_zh"),
                    res.get("why_en"),
                    res.get("summary_en"),
                    res.get("why_en"),
                    res["id"],
                ),
            )
            done += 1
        conn.commit()
        print(f"  batch {i // BATCH + 1}/{-(-len(rows) // BATCH)}: {done}/{len(chunk)} analyzed", flush=True)
        time.sleep(5)  # stay under free-tier requests-per-minute limits
    conn.close()
