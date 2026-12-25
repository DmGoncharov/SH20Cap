"""SH20Cap: alliance capital shop, served under /cap behind SH20, or at the root of its own address (SH20_CAP_PREFIX="").
Separate process, own session cookie, never opens sh20.db. Run: python -m cap.app_cap"""
import html
import json
import os
import secrets
import sys
from datetime import datetime, timedelta, timezone
from functools import wraps

SH20_DIR = os.environ.get("SH20_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "SH20"))
sys.path.insert(0, SH20_DIR)

import requests  # noqa: E402
from dotenv import load_dotenv  # noqa: E402
from flask import Flask, Response, abort, jsonify, redirect, request, send_from_directory, session  # noqa: E402

load_dotenv(os.path.join(SH20_DIR, ".env"))

from engine import eve_sso_coop as sso  # noqa: E402
from cap import access, admin_page, i18n, identity, services, storage  # noqa: E402

PREFIX = os.environ.get("SH20_CAP_PREFIX", "/cap").rstrip("/")
COOKIE_PATH = PREFIX or "/"
HOST = os.environ.get("SH20_CAP_HOST", "127.0.0.1")
PORT = int(os.environ.get("SH20_CAP_PORT", "5200"))
STATE_PREFIX = "cap."
ADMIN_CID = os.environ.get("EVE_CHARACTER_ID")
# cookies only over https: always when the process is reachable from other machines, not only when the admin id is set
SECURE = bool(ADMIN_CID) or HOST not in ("127.0.0.1", "localhost")
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")

app = Flask(__name__, static_folder=None)
app.secret_key = storage.secret_key()
app.config.update(SESSION_COOKIE_NAME="sh20cap", SESSION_COOKIE_PATH=COOKIE_PATH, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SECURE=SECURE, PERMANENT_SESSION_LIFETIME=timedelta(days=365))


@app.before_request
def _canonical():
    """The copy under a path prefix sends everything to the main address when one is set (settings key canonical_url); empty means no redirect."""
    target = storage.get_setting("canonical_url").strip().rstrip("/")
    if PREFIX and target:
        tail = request.full_path.rstrip("?")
        if tail == PREFIX or tail.startswith((PREFIX + "/", PREFIX + "?")):
            tail = tail[len(PREFIX):]
        if not tail.startswith("/"):
            tail = "/" + tail
        return redirect(target + tail, 302)


@app.before_request
def _language():
    i18n.set_lang(session.get("lang") or request.accept_languages.best_match(["ru", "en"]) or "en")


@app.after_request
def _headers(resp):
    """Never framed by another site, no type guessing, no referrer to other sites; pages and data are not kept by browsers or proxies."""
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "same-origin"
    if SECURE:
        resp.headers["Strict-Transport-Security"] = "max-age=31536000"
    if not request.path.startswith(PREFIX + "/static/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


@app.before_request
def _same_site():
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("Sec-Fetch-Site") == "cross-site":
        return Response("cross-site request rejected", 403)


def page(title, body):
    return (f"<!doctype html><html lang='ru'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{html.escape(title)}</title></head><body style='font-family:sans-serif;margin:16px'>{body}</body></html>")


ART = """<svg viewBox="0 0 640 230" role="img" aria-label="" xmlns="http://www.w3.org/2000/svg">
<defs>
<radialGradient id="neb" cx="62%" cy="45%" r="60%"><stop offset="0" stop-color="#27406b" stop-opacity=".55"/><stop offset="1" stop-color="#0b1020" stop-opacity="0"/></radialGradient>
<linearGradient id="hull" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8d98a8"/><stop offset=".5" stop-color="#4b5565"/><stop offset="1" stop-color="#262c37"/></linearGradient>
<linearGradient id="plate" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#3a4252"/><stop offset="1" stop-color="#6b7688"/></linearGradient>
<radialGradient id="glow" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#ffd37a"/><stop offset=".35" stop-color="#ff8a3d" stop-opacity=".85"/><stop offset="1" stop-color="#ff5a1f" stop-opacity="0"/></radialGradient>
</defs>
<rect width="640" height="230" fill="url(#neb)"/>
<g fill="#cfe0ff">
<circle cx="40" cy="30" r="1.2"/><circle cx="110" cy="190" r="1"/><circle cx="170" cy="55" r="1.5" opacity=".7"/><circle cx="250" cy="205" r="1.2"/><circle cx="330" cy="26" r="1"/>
<circle cx="415" cy="198" r="1.4" opacity=".8"/><circle cx="470" cy="38" r="1.2"/><circle cx="560" cy="60" r="1.6" opacity=".7"/><circle cx="600" cy="170" r="1"/><circle cx="75" cy="120" r="1"/>
<circle cx="520" cy="205" r="1.2"/><circle cx="215" cy="18" r="1"/><circle cx="615" cy="108" r="1.2"/>
</g>
<g transform="translate(40 20)">
<ellipse cx="60" cy="95" rx="58" ry="34" fill="url(#glow)"/>
<ellipse cx="42" cy="78" rx="26" ry="14" fill="url(#glow)" opacity=".8"/><ellipse cx="42" cy="112" rx="26" ry="14" fill="url(#glow)" opacity=".8"/>
<polygon points="70,60 150,52 360,62 470,86 540,95 470,104 360,128 150,138 70,130" fill="url(#hull)" stroke="#aab4c4" stroke-opacity=".35"/>
<polygon points="150,52 250,30 330,32 360,62" fill="url(#plate)" stroke="#aab4c4" stroke-opacity=".35"/>
<polygon points="150,138 250,160 330,158 360,128" fill="url(#plate)" stroke="#aab4c4" stroke-opacity=".35"/>
<polygon points="250,30 290,12 318,12 330,32" fill="#566073" stroke="#aab4c4" stroke-opacity=".35"/>
<polygon points="250,160 290,178 318,178 330,158" fill="#566073" stroke="#aab4c4" stroke-opacity=".35"/>
<g stroke="#10141c" stroke-opacity=".55" stroke-width="1.5" fill="none"><path d="M120 95H470"/><path d="M200 60V130"/><path d="M280 62V128"/><path d="M360 62V128"/><path d="M400 78H470"/><path d="M400 112H470"/></g>
<g fill="#ffe3a1"><rect x="216" y="74" width="8" height="3"/><rect x="236" y="74" width="8" height="3"/><rect x="256" y="74" width="8" height="3"/><rect x="296" y="74" width="8" height="3"/><rect x="316" y="74" width="8" height="3"/>
<rect x="216" y="113" width="8" height="3"/><rect x="256" y="113" width="8" height="3"/><rect x="296" y="113" width="8" height="3"/><rect x="336" y="113" width="8" height="3"/></g>
<circle cx="520" cy="95" r="3" fill="#8fd3ff"/>
</g>
</svg>"""

LANDING_CSS = """body{margin:0;min-height:100vh;display:grid;place-items:center;font-family:system-ui,'Segoe UI',sans-serif;color:#e8eefc;
background:radial-gradient(ellipse at 70% 20%,#1b2748 0,#0b1020 55%,#05070f 100%)}
main{width:min(720px,94vw);text-align:center;padding:24px 0}
h1{margin:6px 0 2px;font-size:clamp(30px,5vw,46px);letter-spacing:.12em;font-weight:800}
p{margin:6px 0;color:#aab6d3;font-size:17px}
.go{display:inline-block;margin-top:18px;padding:12px 30px;border-radius:8px;background:#2f7bf6;color:#fff;font-weight:700;text-decoration:none;font-size:17px}
.go:hover{background:#4a8cff}.go.alt{background:none;border:1px solid #5a6a90;color:#c3cfeb}
svg{width:100%;height:auto;display:block}"""


def landing(title, text, link=None, label=""):
    """A plain page for people who are not signed in (or not in the alliance): the picture, a line of text, one button."""
    button = f'<a class="go" href="{link}">{html.escape(label)}</a>' if link else ""
    return (f"<!doctype html><html lang='ru'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{html.escape(title)}</title><style>{LANDING_CSS}</style></head><body><main>{ART}"
            f"<h1>{html.escape(title)}</h1><p>{text}</p>{button}</main></body></html>")


def affiliation(cid):
    r = requests.post("https://esi.evetech.net/latest/characters/affiliation/", json=[cid], timeout=20)
    r.raise_for_status()
    return r.json()[0].get("alliance_id")


def is_admin(*ids):
    return bool(ADMIN_CID) and any(str(i) == str(ADMIN_CID) for i in ids)


ESI_RECHECK_SECONDS = 6 * 3600


def still_member(cid, alliance):
    """Membership is judged again on every request: the roster (cached by file time), or the ESI check at most every few hours."""
    if identity.is_member(alliance):
        return True
    ids = {int(x) for x in storage.get_setting("alliance_ids").replace(",", " ").split() if x.isdigit()}
    if not ids:
        return False
    now = datetime.now(timezone.utc).timestamp()
    if now - session.get("esi_at", 0) > ESI_RECHECK_SECONDS:
        try:
            session["esi_ok"] = affiliation(cid) in ids
            session["esi_at"] = now
        except requests.RequestException:
            pass  # ESI is down: the last answer stays
    return bool(session.get("esi_ok"))


def current_user():
    """The signed-in person as a services user, or None. Main, membership and rights are worked out again on every request."""
    if not session.get("cid"):
        return None
    main_id, main_name, alliance = identity.main_of(session["cid"], session.get("name") or "")
    allowed = is_admin(session["cid"], main_id) or still_member(session["cid"], alliance)
    with storage.read() as c:
        rights = access.rights(c, main_id, allowed, is_admin(session["cid"], main_id))
    return {"id": main_id, "name": main_name, "rights": rights}


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(24)
    return session["csrf"]


def action(*any_of):
    """POST with JSON; the reply is the fresh state or a clear refusal. any_of: rights, any of which is enough."""
    def decorate(view):
        @wraps(view)
        def wrapper():
            user = current_user()
            if not user or not any(user["rights"][r] for r in any_of):
                abort(403)
            if not secrets.compare_digest(request.headers.get("X-CSRFToken", ""), session.get("csrf", "")):
                abort(403)
            try:
                data = request.get_json(force=True)
                if not isinstance(data, dict):
                    raise ValueError
                result = view(user, data) or {}
            except services.Refused as error:
                return jsonify(error=str(error), state=services.state(user)), 409
            except (ValueError, TypeError, AttributeError):
                return jsonify(error=i18n._("Request not recognized")), 400
            return jsonify({**result, "state": services.state(user)})
        wrapper.__name__ = view.__name__
        return wrapper
    return decorate


TOP = """<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/bootstrap/5.3.3/css/bootstrap.min.css">
<link rel="stylesheet" href="{p}/static/app.css">
<script>document.documentElement.setAttribute('data-bs-theme', matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');</script>
</head><body>
<nav class="navbar border-bottom px-3 py-2"><span class="navbar-brand mb-0 fw-bold">{title}</span>
<ul class="nav me-auto">
<li class="nav-item" id="n-shop"{h_shop}><a class="nav-link" href="{p}/#shop">{shop}</a></li>
<li class="nav-item" id="n-orders"><a class="nav-link" href="{p}/#orders">{orders}</a></li>
<li class="nav-item" id="n-fits"{h_fits}><a class="nav-link" href="{p}/#fits">{fits}</a></li>
<li class="nav-item" id="n-manage"{h_manage}><a class="nav-link" href="{p}/#manage">{manage}</a></li>
<li class="nav-item" id="n-board"{h_board}><a class="nav-link" href="{p}/#board">{board}</a></li>{admin_link}</ul>
<span class="text-secondary small">{who} · <a href="{p}/lang/ru">RU</a> <a href="{p}/lang/en">EN</a> · <a href="{p}/logout">{logout}</a></span></nav>
<div class="px-3 py-3">
"""

SHOP = """<div id="xb-token" class="alert alert-warning py-2" role="alert" hidden></div>
<div id="xb-error" class="alert alert-danger py-2" role="alert" hidden></div>
<div id="xb" class="pb-4" data-lang="{lang}" data-token="" data-api="{p}/api/"><input type="hidden" name="csrfmiddlewaretoken" value="{csrf}"><div id="xb-main"></div></div></div>
<script id="xb-state" type="application/json">{state}</script>
<script src="{p}/jsi18n/"></script><script src="{p}/static/app.js"></script></body></html>"""


def admin_link(user):
    if not (user and is_admin(session.get("cid"), user["id"])):
        return ""
    return f'<li class="nav-item"><a class="nav-link" href="{PREFIX}/admin">{html.escape(i18n._("Admin"))}</a></li>'


def page_top(user, csrf):
    _ = i18n._
    rights = (user or {"rights": {}})["rights"]
    hide = lambda key: "" if rights.get(key) else " hidden"
    return TOP.format(h_shop=hide("order"), h_fits=hide("fits"), h_manage=hide("settings"), h_board=hide("admin"), board=_("Board"), lang=i18n.get_lang(), title=html.escape(_("Construction, orders")), p=PREFIX, shop=_("Shop"), orders=_("Orders"),
                      fits=i18n.pgettext("xixbuild", "Fits"), manage=_("Management"), admin_link=admin_link(user),
                      who=html.escape((user or {}).get("name") or session.get("name") or ""), logout=_("Log out"))


@app.route(PREFIX + "/")
def home():
    user = current_user()
    if not user:
        return landing("КАП-ШОП", "Капиталы, сабкапы и обвес для альянса", f"{PREFIX}/login", "Войти через EVE")
    if not access.can_open(user):
        return landing("КАП-ШОП", f"{html.escape(user['name'])}: доступ только для членов альянса.", f"{PREFIX}/logout", "Выйти")
    state = json.dumps(services.state(user), ensure_ascii=False).replace("</", "<\\/")
    return page_top(user, None) + SHOP.format(lang=i18n.get_lang(), p=PREFIX, csrf=csrf_token(), state=state)


if PREFIX:
    app.add_url_rule(PREFIX, "home_bare", home)


def admin_only():
    user = current_user()
    if not (user and is_admin(session.get("cid"), user["id"])):
        abort(403)


def admin_form():
    admin_only()
    if not secrets.compare_digest(request.form.get("csrf", ""), session.get("csrf", "")):
        abort(403)


def back(message):
    session["msg"] = message
    return redirect(PREFIX + "/admin")


@app.route(PREFIX + "/admin")
def admin():
    admin_only()
    return page_top(current_user(), None) + admin_page.render(csrf_token(), session.pop("msg", ""), PREFIX) + "</div></body></html>"


@app.route(PREFIX + "/admin/alliances", methods=["POST"])
def admin_alliances():
    admin_form()
    chosen = [a.strip() for a in request.form.getlist("a") if a.strip()]
    storage.set_setting("alliance_names", ",".join(chosen))
    return back(i18n._("Saved"))


@app.route(PREFIX + "/admin/settings", methods=["POST"])
def admin_settings():
    admin_form()
    storage.set_setting("fits_categories", ",".join(x.strip() for x in request.form.getlist("cat") if x.strip())[:400])
    return back(i18n._("Saved"))


@app.route(PREFIX + "/admin/role", methods=["POST"])
def admin_role():
    admin_form()
    role = request.form.get("role")
    if role not in access.ROLES:
        abort(400)
    if request.form.get("do") == "revoke":
        main_id = request.form.get("main", type=int)
        with storage.tx() as c:
            c.execute("DELETE FROM roles WHERE main_id=? AND role=?", (main_id, role))
        return back(i18n._("Taken away"))
    who = request.form.get("who", "").strip().lower()
    found = [m for m, n in identity.mains() if n.lower() == who]
    if not found:
        return back(i18n._("No such main character in the roster"))
    with storage.tx() as c:
        c.execute("INSERT OR IGNORE INTO roles (main_id, role) VALUES (?, ?)", (found[0], role))
    return back(i18n._("Given"))


@app.route(PREFIX + "/static/<path:name>")
def static_file(name):
    if name not in ("app.js", "app.css"):
        abort(404)
    resp = send_from_directory(STATIC, name)
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.route(PREFIX + "/jsi18n/")
def jsi18n():
    """gettext and interpolate for app.js with the catalog of the request language."""
    cat = {k[1]: v for k, v in i18n.catalog(i18n.get_lang(), "djangojs").items() if k[0] == ""}
    js = ("(function(){const C=%s;window.gettext=s=>C[s]||s;window.pgettext=(c,s)=>C[s]||s;"
          "window.interpolate=(f,o,named)=>named?f.replace(/%%\\(\\w+\\)s/g,m=>o[m.slice(2,-2)]):f.replace(/%%s/g,()=>o.shift());})();"
          % json.dumps(cat, ensure_ascii=False))
    return Response(js, mimetype="application/javascript", headers={"Cache-Control": "no-cache"})


@app.route(PREFIX + "/api/state/")
def api_state():
    user = current_user()
    if not user or not access.can_open(user):
        abort(403)
    return jsonify(state=services.state(user))


@app.route(PREFIX + "/api/quote/")
def api_quote():
    user = current_user()
    if not user or not (user["rights"]["build"] or user["rights"]["fits"]):
        abort(403)
    try:
        return jsonify(quote=services.quote(user, request.args.get("part", "")))
    except services.Refused as error:
        return jsonify(error=str(error)), 409


@app.route(PREFIX + "/api/order/", methods=["POST"])
@action("order")
def api_order(user, data):
    return {"numbers": services.create_orders(user, data.get("cart"), data.get("due"))}


@app.route(PREFIX + "/api/hullstep/", methods=["POST"])
@action("build")
def api_hullstep(user, data):
    services.hull_step(user, data.get("no"), data.get("d"))


@app.route(PREFIX + "/api/advance/", methods=["POST"])
@action("build")
def api_advance(user, data):
    services.advance(user, data.get("part"), data.get("st"), data.get("lines"))


@app.route(PREFIX + "/api/fitadvance/", methods=["POST"])
@action("fits", "build")
def api_fitadvance(user, data):
    services.fit_advance(user, data.get("part"), data.get("st"), data.get("lines"))


@app.route(PREFIX + "/api/fitstep/", methods=["POST"])
@action("fits", "build")
def api_fitstep(user, data):
    services.fit_step(user, data.get("part"), data.get("line"), data.get("d"))


@app.route(PREFIX + "/api/board/", methods=["POST"])
@action("admin")
def api_board(user, data):
    services.board_do(user, data)


@app.route(PREFIX + "/api/delorders/", methods=["POST"])
@action("admin")
def api_delorders(user, data):
    return {"deleted": services.delete_orders(user, data.get("numbers"))}


@app.route(PREFIX + "/api/addhull/", methods=["POST"])
@action("admin")
def api_addhull(user, data):
    services.add_hull(user, data)


@app.route(PREFIX + "/api/settings/", methods=["POST"])
@action("settings")
def api_settings(user, data):
    services.save_settings(user, data)


@app.route(PREFIX + "/login")
def login():
    state = STATE_PREFIX + secrets.token_urlsafe(16)
    resp = redirect(sso.build_login_url(state, purpose="site_login"))
    resp.set_cookie("cap_sso_state", state, max_age=300, httponly=True, secure=SECURE, samesite="Lax", path=COOKIE_PATH)
    return resp


@app.route(PREFIX + "/sso/callback")
def sso_callback():
    code, state = request.args.get("code"), request.args.get("state")
    if not code or not state or state != request.cookies.get("cap_sso_state"):
        if current_user():
            return redirect(PREFIX + "/")
        return page("Ошибка", f"<h1>Вход не удался</h1><p><a href='{PREFIX}/login'>Попробовать снова</a></p>"), 400
    token = sso.exchange_code_for_token(code)
    cid, name, _scopes = sso.decode_access_token(token["access_token"])
    main_id, main_name, alliance = identity.main_of(cid, name)
    allowed = is_admin(cid, main_id) or identity.is_member(alliance)
    if not allowed and storage.get_setting("alliance_ids"):
        ids = {int(x) for x in storage.get_setting("alliance_ids").replace(",", " ").split() if x.isdigit()}
        allowed = affiliation(cid) in ids
    with storage.tx() as c:
        c.execute("INSERT INTO accounts (character_id, name, main_id, main_name, allowed, last_login) VALUES (?,?,?,?,?,?) "
                  "ON CONFLICT(character_id) DO UPDATE SET name=excluded.name, main_id=excluded.main_id, main_name=excluded.main_name, "
                  "allowed=excluded.allowed, last_login=excluded.last_login",
                  (cid, name, main_id, main_name, int(allowed), datetime.now(timezone.utc).isoformat()))
    session.clear()
    session.permanent = True
    session.update(cid=cid, main_id=main_id, name=main_name, allowed=allowed)
    resp = redirect(PREFIX + "/")
    resp.delete_cookie("cap_sso_state", path=COOKIE_PATH)
    return resp


@app.route(PREFIX + "/lang/<code>")
def set_language(code):
    if code in ("ru", "en"):
        session["lang"] = code
    return redirect(PREFIX + "/")


@app.route(PREFIX + "/logout")
def logout():
    session.clear()
    return redirect(PREFIX + "/")


if __name__ == "__main__":
    from waitress import serve
    serve(app, host=HOST, port=PORT, threads=8)
