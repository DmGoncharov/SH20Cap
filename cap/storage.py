"""Own SQLite of SH20Cap: settings, roles, orders, parts, module supply."""
import os
import secrets
import sqlite3
from contextlib import contextmanager

DATA = os.environ.get("SH20_CAP_DATA") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
DB = os.path.join(DATA, "cap.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS accounts (
    character_id INTEGER PRIMARY KEY, name TEXT NOT NULL, main_id INTEGER, main_name TEXT,
    allowed INTEGER NOT NULL DEFAULT 0, last_login TEXT);
CREATE TABLE IF NOT EXISTS roles (main_id INTEGER NOT NULL, role TEXT NOT NULL, PRIMARY KEY (main_id, role));
CREATE TABLE IF NOT EXISTS hulls (
    id INTEGER PRIMARY KEY, type_id INTEGER NOT NULL UNIQUE, name TEXT NOT NULL, kind TEXT NOT NULL,
    price INTEGER NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '', on_sale INTEGER NOT NULL DEFAULT 1,
    position INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, customer_id INTEGER, customer_name TEXT NOT NULL,
    type_id INTEGER NOT NULL, name TEXT NOT NULL, is_module INTEGER NOT NULL DEFAULT 0, fit_name TEXT NOT NULL DEFAULT '',
    quantity INTEGER NOT NULL, unit_price INTEGER, due TEXT, tax_percent REAL NOT NULL DEFAULT 0, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    type_id INTEGER NOT NULL, name TEXT NOT NULL, slot TEXT NOT NULL DEFAULT '', quantity INTEGER NOT NULL,
    volume REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS parts (
    id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    builder_id INTEGER, builder_name TEXT NOT NULL, quantity INTEGER NOT NULL, stage INTEGER NOT NULL DEFAULT 1,
    taken_at TEXT NOT NULL, contract_at TEXT, accepted_at TEXT);
CREATE TABLE IF NOT EXISTS module_supply (
    id INTEGER PRIMARY KEY, part_id INTEGER NOT NULL REFERENCES parts(id) ON DELETE CASCADE,
    line INTEGER NOT NULL, type_id INTEGER NOT NULL, name TEXT NOT NULL, quantity INTEGER NOT NULL,
    supplier_id INTEGER, supplier_name TEXT NOT NULL, source TEXT NOT NULL DEFAULT '', price INTEGER, market INTEGER,
    freight INTEGER NOT NULL DEFAULT 0, stage INTEGER NOT NULL DEFAULT 1, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tax_entries (
    id INTEGER PRIMARY KEY, part_id INTEGER NOT NULL UNIQUE REFERENCES parts(id) ON DELETE CASCADE,
    percent REAL NOT NULL, amount INTEGER NOT NULL, created TEXT NOT NULL, paid_at TEXT, paid_note TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS sde_types (
    type_id INTEGER PRIMARY KEY, group_id INTEGER, category_id INTEGER, name TEXT NOT NULL, volume REAL NOT NULL DEFAULT 0,
    packaged_volume REAL, published INTEGER NOT NULL DEFAULT 1, meta_group INTEGER, variation_parent INTEGER,
    buildable INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sde_groups (group_id INTEGER PRIMARY KEY, category_id INTEGER, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS fits (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, ship_type_id INTEGER NOT NULL, items_json TEXT NOT NULL,
    updated TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS board_columns (id INTEGER PRIMARY KEY, name TEXT NOT NULL, position INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS board_cards (
    id INTEGER PRIMARY KEY, column_id INTEGER NOT NULL REFERENCES board_columns(id) ON DELETE CASCADE,
    title TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '', position INTEGER NOT NULL, created TEXT NOT NULL, updated TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_types_name ON sde_types(name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS ix_fits_ship ON fits(ship_type_id);
CREATE INDEX IF NOT EXISTS ix_items_order ON order_items(order_id);
CREATE INDEX IF NOT EXISTS ix_parts_order ON parts(order_id);
CREATE INDEX IF NOT EXISTS ix_supply_part ON module_supply(part_id);
"""


def conn():
    os.makedirs(DATA, exist_ok=True)
    c = sqlite3.connect(DB, timeout=30, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    _migrate(c)
    c.executescript(SCHEMA)
    return c


def _migrate(c):
    """Tables of the first skeleton were keyed by login character, now by main: they held no business data."""
    for table in ("roles", "accounts"):
        cols = {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}
        if cols and "main_id" not in cols:
            c.execute(f"DROP TABLE {table}")


@contextmanager
def tx():
    """Write transaction: one writer at a time, rolled back on any exception."""
    c = conn()
    try:
        c.execute("BEGIN IMMEDIATE")
        yield c
        c.execute("COMMIT")
    except BaseException:
        if c.in_transaction:
            c.execute("ROLLBACK")
        raise
    finally:
        c.close()


@contextmanager
def read():
    c = conn()
    try:
        yield c
    finally:
        c.close()


def get_setting(key, default="", c=None):
    own = c is None
    c = c or conn()
    try:
        r = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return r["value"] if r else default
    finally:
        if own:
            c.close()


def set_setting(key, value, c=None):
    own = c is None
    c = c or conn()
    try:
        c.execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                  (key, str(value)))
    finally:
        if own:
            c.close()


def secret_key():
    v = get_setting("secret_key")
    if not v:
        v = secrets.token_hex(32)
        set_setting("secret_key", v)
    return v
