import sqlite3
from pathlib import Path

DB_PATH = Path("data/jobs.db")
DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def get_db():
    db = sqlite3.connect(DB_PATH, check_same_thread=False)

    db.execute("""
    CREATE TABLE IF NOT EXISTS jobs(
        id INTEGER PRIMARY KEY,
        name TEXT,
        link TEXT,
        folder TEXT,
        status TEXT,
        progress REAL DEFAULT 0,
        last_message_id INTEGER DEFAULT 0
    )
    """)

    db.execute("""
    CREATE TABLE IF NOT EXISTS files(
        id INTEGER PRIMARY KEY,
        job_id INTEGER,
        message_id INTEGER UNIQUE,
        filename TEXT,
        size INTEGER,
        downloaded INTEGER DEFAULT 0,
        progress REAL DEFAULT 0,
        status TEXT
    )
    """)

    db.commit()
    return db