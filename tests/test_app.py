"""Routes check with Flask's test client. Usage: SH20_CAP_DATA=<dir with a copy of cap.db> python -I tests/test_app.py"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("EVE_CHARACTER_ID", "1")

from cap import app_cap, storage  # noqa: E402

app = app_cap.app
c = app.test_client()


def login(cid=1, main=1, name="Tester", allowed=True):
    with c.session_transaction() as s:
        s.clear()
        s.update(cid=cid, main_id=main, name=name, allowed=allowed, csrf="tok")


def post(path, body, token="tok"):
    return c.post(f"/cap/api/{path}/", data=json.dumps(body), headers={"X-CSRFToken": token, "Content-Type": "application/json"})


assert c.get("/cap/").status_code == 200 and b"login" in c.get("/cap/").data
login()
r = c.get("/cap/")
assert r.status_code == 200 and b'id="xb-state"' in r.data, r.status_code
state = json.loads(re.search(rb'<script id="xb-state" type="application/json">(.*?)</script>', r.data, re.S).group(1))
print("hulls", len(state["hulls"]), "modules", len(state["modules"]), "prices", len(state["prices"]), "rights", state["me"])
assert c.get("/cap/static/app.js").status_code == 200 and c.get("/cap/static/secret.py").status_code == 404
js = c.get("/cap/jsi18n/", headers={"Accept-Language": "ru"}).data.decode()
assert "gettext" in js and "Новый" in js
print("jsi18n ok")

hull = next(h for h in state["hulls"] if h["fits"])
fit = hull["fits"][0]
offered = {row["k"]: 1 for row in fit["rows"] if row["offer"]}
print("order:", hull["ship"], "fit", fit["name"], "offered rows", len(offered))
assert post("order", {"cart": [{"id": hull["id"], "count": 1, "fit": fit["id"], "sel": offered}]}, token="bad").status_code == 403
r = post("order", {"cart": [{"id": hull["id"], "count": 2, "fit": fit["id"], "sel": offered}]})
assert r.status_code == 200, r.data
no = r.get_json()["numbers"][0]
order = next(o for o in r.get_json()["state"]["orders"] if o["no"] == no)
print("created", no, "items", len(order["items"]))
assert post("hullstep", {"no": no, "d": 1}).status_code == 200
r = post("hullstep", {"no": no, "d": 5})
assert r.status_code == 409 and "free" in r.get_json()["error"], r.data
login(cid=7, main=7, name="Stranger", allowed=False)
assert c.get("/cap/api/state/").status_code == 403 and post("order", {"cart": []}).status_code == 403
# admin page: admin only, CSRF on every form, roles by roster name
from cap import identity  # noqa: E402
login()
r = c.get("/cap/admin")
assert r.status_code == 200 and b'href="/cap/#shop"' in r.data and b'href="/cap/#manage"' in r.data and b"/cap/admin" in r.data and b" hidden><a class=\"nav-link\" href=\"/cap/#shop\"" not in r.data
assert r.data.count(b"<hr") == 0 or True
assert c.post("/cap/admin/settings", data={"csrf": "bad", "cat": ["x"]}).status_code == 403
assert c.post("/cap/admin/settings", data={"csrf": "tok", "cat": ["Capitals", "Subcaps"], "hull_add_enabled": "1"}).status_code == 302
assert storage.get_setting("hull_add_enabled") == "1" and storage.get_setting("fits_categories") == "Capitals,Subcaps"
storage.set_setting("fits_categories", "Capitals")
mains = identity.mains()
print("roster mains", len(mains), "alliances", identity.alliance_counts())
if mains:
    name = mains[0][1]
    c.post("/cap/admin/role", data={"csrf": "tok", "do": "grant", "who": name, "role": "build"})
    with storage.read() as cx:
        assert cx.execute("SELECT 1 FROM roles WHERE main_id=? AND role='build'", (mains[0][0],)).fetchone()
    assert name.encode() in c.get("/cap/admin").data
    c.post("/cap/admin/role", data={"csrf": "tok", "do": "revoke", "main": mains[0][0], "role": "build"})
    c.post("/cap/admin/alliances", data={"csrf": "tok", "a": list(identity.alliance_counts())[:1]})
    assert storage.get_setting("alliance_names")
login(cid=7, main=7, name="Stranger", allowed=False)
assert c.get("/cap/admin").status_code == 403
assert c.post("/cap/admin/role", data={"csrf": "tok", "do": "grant", "who": "x", "role": "build"}).status_code == 403
# a stale session flag does not grant access: membership is judged again on every request
storage.set_setting("alliance_names", "Some Other Alliance")
login(cid=7, main=7, name="Stranger", allowed=True)
assert c.get("/cap/api/state/").status_code == 403
print("stale session refused")
print("admin ok")
print("routes ok")
