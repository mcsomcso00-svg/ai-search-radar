"""AI + GEO/SEO daily digest.

Usage:
  python main.py                collect, analyze, send to Telegram
  python main.py --dry-run      collect, analyze, print digest (no Telegram, nothing marked sent)
  python main.py --collect-only
"""
import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

from ainews import analyze, collect, digest, summarize  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--collect-only", action="store_true")
    ap.add_argument("--summaries", help="force these summaries now, e.g. daily,weekly,monthly")
    ap.add_argument("--summaries-only", action="store_true", help="skip collect/analyze/digest, just write summaries")
    args = ap.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if not args.summaries_only:
        collect.run(ROOT / "sources.yaml")
        if args.collect_only:
            return
        analyze.run()

    # daily every run, weekly on Mondays, monthly on the 1st (HKT), unless forced
    periods = args.summaries.split(",") if args.summaries else summarize.due_periods()
    summarize.run([p.strip() for p in periods])
    if args.summaries_only:
        return

    rows = digest.build(int(os.getenv("DIGEST_MAX_ITEMS", 8)), int(os.getenv("MIN_SCORE", 6)))
    messages = digest.format_messages(rows)
    if args.dry_run:
        print("\n" + "=" * 60)
        for m in messages:
            print(m)
        preview = ROOT / "data" / "digest_preview.html"
        body = "".join(m.replace("\n", "<br>") + "<hr>" for m in messages)
        preview.write_text(
            "<meta charset='utf-8'><body style='font-family:sans-serif;max-width:640px;margin:2rem auto;line-height:1.5'>"
            + body,
            encoding="utf-8",
        )
        print(f"\nPreview saved: {preview}")
        return
    if not (os.getenv("TELEGRAM_BOT_TOKEN") and os.getenv("TELEGRAM_CHAT_ID")):
        print("Telegram is not configured yet: skipping the digest message (items stay unsent).")
        return
    digest.send_telegram(messages)
    digest.mark_sent(rows)
    print(f"Sent {len(rows)} items to Telegram")


if __name__ == "__main__":
    main()
