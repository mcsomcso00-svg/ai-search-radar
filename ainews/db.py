import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "news.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    source TEXT NOT NULL,
    published TEXT,
    fetched_at TEXT DEFAULT CURRENT_TIMESTAMP,
    snippet TEXT,
    score INTEGER,
    topic TEXT,
    summary TEXT,
    why TEXT,
    analyzed INTEGER DEFAULT 0,
    sent INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_items_analyzed ON items(analyzed);
CREATE TABLE IF NOT EXISTS summaries (
    period TEXT NOT NULL,          -- daily | weekly | monthly
    key TEXT NOT NULL,             -- daily/weekly: end date YYYY-MM-DD, monthly: YYYY-MM
    generated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    data TEXT NOT NULL,            -- JSON
    PRIMARY KEY (period, key)
);
"""


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    existing = {r["name"] for r in conn.execute("PRAGMA table_info(items)")}
    for col in ("section", "title_zh", "summary_zh", "summary_en", "why_zh", "why_en"):
        if col not in existing:
            conn.execute(f"ALTER TABLE items ADD COLUMN {col} TEXT")
    conn.commit()
    return conn


def insert_item(conn, url, title, source, published, snippet):
    cur = conn.execute(
        "INSERT OR IGNORE INTO items (url, title, source, published, snippet) VALUES (?,?,?,?,?)",
        (url, title, source, published, snippet),
    )
    return cur.rowcount == 1
