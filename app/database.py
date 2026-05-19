import os
import sqlite3

from flask import current_app, g


def get_db():
    if "db" not in g:
        os.makedirs("instance", exist_ok=True)
        g.db = sqlite3.connect(
            current_app.config["DATABASE_PATH"],
            detect_types=sqlite3.PARSE_DECLTYPES,
        )
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def _add_column_if_missing(db: sqlite3.Connection, table: str, column: str, col_type: str):
    try:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")
    except sqlite3.OperationalError:
        pass  # column already exists


def init_db():
    os.makedirs("instance", exist_ok=True)
    db = sqlite3.connect(current_app.config["DATABASE_PATH"])

    db.execute("""
        CREATE TABLE IF NOT EXISTS scans (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            url             TEXT NOT NULL,
            kvkk_score      REAL,
            gdpr_score      REAL,
            risk_level      TEXT,
            llm_suggestions TEXT,
            created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS scan_items (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            scan_id     INTEGER NOT NULL,
            category    TEXT,
            item_key    TEXT,
            item_label  TEXT,
            status      INTEGER DEFAULT 0,
            durum       TEXT,
            kanit       TEXT,
            guvenskor   REAL,
            notlar      TEXT,
            FOREIGN KEY (scan_id) REFERENCES scans(id)
        )
    """)

    # Migrate existing databases that may lack the new columns
    for col, col_type in [
        ("durum", "TEXT"),
        ("kanit", "TEXT"),
        ("guvenskor", "REAL"),
        ("notlar", "TEXT"),
    ]:
        _add_column_if_missing(db, "scan_items", col, col_type)

    db.commit()
    db.close()
