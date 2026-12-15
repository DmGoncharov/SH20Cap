"""SH20Cap: alliance capital shop, served under /cap behind SH20.
Separate process, own session cookie, never opens sh20.db. Run: python -m cap.app_cap"""
import html
import os
import secrets
import sys
from datetime import datetime, timedelta, timezone

SH20_DIR = os.environ.get("SH20_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "SH20"))
sys.path.insert(0, SH20_DIR)

import requests  # noqa: E402
from dotenv import load_dotenv  # noqa: E402
from flask import Flask, redirect, request, session  # noqa: E402

load_dotenv(os.path.join(SH20_DIR, ".env"))

from engine import eve_sso_coop as sso  # noqa: E402
from cap import storage  # noqa: E402

PREFIX = "/cap"
PORT = int(os.environ.get("SH20_CAP_PORT", "5200"))
STATE_PREFIX = "cap."
ADMIN_CID = os.environ.get("EVE_CHARACTER_ID")
SECURE = bool(ADMIN_CID)

app = Flask(__name__, static_folder=None)
app.secret_key = storage.secret_key()
app.config.update(SESSION_COOKIE_NAME="sh20cap", SESSION_COOKIE_PATH=PREFIX, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SECURE=SECURE, PERMANENT_SESSION_LIFETIME=timedelta(days=365))


def page(title, body):
    return (f"<!doctype html><html lang='ru'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{html.escape(title)}</title></head><body style='font-family:sans-serif;margin:16px'>{body}</body></html>")


def affiliation(cid):
    r = requests.post("https://esi.evetech.net/latest/characters/affiliation/", json=[cid], timeout=20)
    r.raise_for_status()
    row = r.json()[0]
    return row.get("corporation_id"), row.get("alliance_id")


def is_admin(cid):
    return bool(ADMIN_CID) and str(cid) == str(ADMIN_CID)


@app.route(PREFIX + "/")
@app.route(PREFIX)
def home():
    cid = session.get("cid")
    if not cid:
        return page("Кап-шоп", f"<h1>Кап-шоп</h1><p><a href='{PREFIX}/login'>Войти через EVE</a></p>")
    if not session.get("allowed"):
        return page("Кап-шоп", f"<h1>Кап-шоп</h1><p>{html.escape(session.get('name', '?'))}: доступ только для членов альянса.</p>"
                               f"<p><a href='{PREFIX}/logout'>Выйти</a></p>")
    return page("Кап-шоп", f"<h1>Кап-шоп</h1><p>Привет, {html.escape(session['name'])}.</p><p><a href='{PREFIX}/logout'>Выйти</a></p>")


@app.route(PREFIX + "/login")
def login():
    state = STATE_PREFIX + secrets.token_urlsafe(16)
    resp = redirect(sso.build_login_url(state, purpose="site_login"))
    resp.set_cookie("cap_sso_state", state, max_age=300, httponly=True, secure=SECURE, samesite="Lax", path=PREFIX)
    return resp


@app.route(PREFIX + "/sso/callback")
def sso_callback():
    code, state = request.args.get("code"), request.args.get("state")
    if not code or not state or state != request.cookies.get("cap_sso_state"):
        return page("Ошибка", f"<h1>Вход не удался</h1><p><a href='{PREFIX}/login'>Попробовать снова</a></p>"), 400
    token = sso.exchange_code_for_token(code)
    cid, name, _scopes = sso.decode_access_token(token["access_token"])
    corp_id, alliance_id = affiliation(cid)
    allowed = is_admin(cid) or (alliance_id is not None and alliance_id in storage.alliance_ids())
    c = storage.conn()
    try:
        c.execute("INSERT INTO accounts (character_id, name, corporation_id, alliance_id, allowed, last_login) VALUES (?,?,?,?,?,?) "
                  "ON CONFLICT(character_id) DO UPDATE SET name=excluded.name, corporation_id=excluded.corporation_id, "
                  "alliance_id=excluded.alliance_id, allowed=excluded.allowed, last_login=excluded.last_login",
                  (cid, name, corp_id, alliance_id, int(allowed), datetime.now(timezone.utc).isoformat()))
        c.commit()
    finally:
        c.close()
    session.permanent = True
    session.update(cid=cid, name=name, allowed=allowed)
    resp = redirect(PREFIX + "/")
    resp.delete_cookie("cap_sso_state", path=PREFIX)
    return resp


@app.route(PREFIX + "/logout")
def logout():
    session.clear()
    return redirect(PREFIX + "/")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=PORT)
