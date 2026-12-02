# AI + GEO/SEO News Digest

Collects news from RSS, Medium, Google News and Hacker News, scores and summarizes it with Claude, and sends a daily digest to Telegram.

## Setup (in this order)

1. `Copy-Item .env.example .env`
2. Add `GEMINI_API_KEY` to `.env` (free key from https://aistudio.google.com/apikey). Telegram values can wait.
3. Preview without Telegram: `.\.venv\Scripts\python main.py --dry-run` (opens `data/digest_preview.html`).
4. Tune `sources.yaml`, `MIN_SCORE` and `DIGEST_MAX_ITEMS` until the digest feels right.
5. Push to a private GitHub repo and add the three secrets (see `.github/workflows/daily-digest.yml`).
6. Last: create the Telegram bot with @BotFather, add `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.

## Commands

- `python main.py` collect, analyze, send
- `python main.py --dry-run` same, but print and save an HTML preview instead of sending
- `python main.py --collect-only` only fetch sources
