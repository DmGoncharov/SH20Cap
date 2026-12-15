"""Own SQLite of SH20Cap: settings, accounts, roles."""
import os
import secrets
import sqlite3

DATA = os.environ.get("SH20_CAP_DATA") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
DB = os.path.join(DATA, "cap.db")


def conn():
    os.makedirs(DATA, exist_ok=True)
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    c.executescript("""
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS accounts (
            character_id INTEGER PRIMARY KEY, name TEXT NOT NULL, corporation_id INTEGER, alliance_id INTEGER,
            allowed INTEGER NOT NULL DEFAULT 0, last_login TEXT);
        CREATE TABLE IF NOT EXISTS roles (character_id INTEGER NOT NULL, role TEXT NOT NULL, PRIMARY KEY (character_id, role));
    """)
    return c


def get_setting(key, default=""):
    c = conn()
    try:
        r = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return r["value"] if r else default
    finally:
        c.close()


def set_setting(key, value):
    c = conn()
    try:
        c.execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
        c.commit()
    finally:
        c.close()


def secret_key():
    v = get_setting("secret_key")
    if not v:
        v = secrets.token_hex(32)
        set_setting("secret_key", v)
    return v


def alliance_ids():
    return {int(x) for x in get_setting("alliance_ids").replace(",", " ").split() if x.isdigit()}
