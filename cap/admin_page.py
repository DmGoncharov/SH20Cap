"""Admin page of the shop: who is let in (alliances), settings, roles. Plain HTML, one row per entry."""
import html
import json
import time

from cap import access, identity, storage
from cap.i18n import _

CATEGORY_CACHE_SECONDS = 3600


def portal_categories():
    """Doctrine categories of the portal: read with the session cookie at most once an hour, the last answer is kept."""
    cached = json.loads(storage.get_setting("fit_categories_cache") or "{}")
    if time.time() - cached.get("at", 0) < CATEGORY_CACHE_SECONDS:
        return cached.get("names", [])
    try:
        from engine import aa_fittings
        names = sorted({c for d in aa_fittings.list_doctrines() for c in d["cats"]}, key=str.lower)
        storage.set_setting("fit_categories_cache", json.dumps({"at": time.time(), "names": names}))
        return names
    except Exception:  # the portal or the cookie is not available: the previous list is shown
        return cached.get("names", [])


ROLE_LABELS = {"build": "Builder", "fits": "Fitter", "settings": "Prices and settings"}


def render(csrf, message="", prefix="/cap"):
    esc = html.escape
    allowed = identity.allowed_alliances()
    counts = identity.alliance_counts()
    age = identity.roster_age_hours()
    names = sorted(set(counts) | {a for a in storage.get_setting("alliance_names").split(",") if a.strip()}, key=str.lower)
    chk = lambda on: " checked" if on else ""
    row = lambda n: (
        f'<label class="d-flex gap-2 py-1 border-top"><input type="checkbox" name="a" value="{esc(n)}"{chk(n.lower() in allowed)}>'
        f'<span class="flex-fill">{esc(n)}</span><span class="text-secondary">{counts.get(n, 0)}</span></label>')
    chosen = [n for n in names if n.lower() in allowed]
    others = [n for n in names if n.lower() not in allowed]
    # let in: on top; a line; then everyone else by name
    rows = "".join(row(n) for n in chosen) + ('<hr class="my-2 border-2">' if chosen and others else "") + "".join(row(n) for n in others)
    rows = rows or f'<div class="text-secondary">{esc(_("The roster is not available"))}</div>'
    picked = [x.strip() for x in storage.get_setting("fits_categories").split(",") if x.strip()]
    picked_lower = {x.lower() for x in picked}
    known = sorted(set(portal_categories()) | set(picked), key=str.lower)
    crow = lambda n: (f'<label class="d-flex gap-2 py-1 border-top"><input type="checkbox" name="cat" value="{esc(n)}"{chk(n.lower() in picked_lower)}>'
                      f'<span>{esc(n)}</span></label>')
    on = [n for n in known if n.lower() in picked_lower]
    off = [n for n in known if n.lower() not in picked_lower]
    category_rows = "".join(crow(n) for n in on + off)
    category_rows = category_rows or f'<div class="text-secondary mb-2">{esc(_("The portal categories are not available"))}</div>'
    with storage.read() as c:
        held = {}
        for r in c.execute("SELECT main_id, role FROM roles ORDER BY main_id"):
            held.setdefault(r["main_id"], []).append(r["role"])
        fallback = {r["main_id"]: r["main_name"] for r in c.execute("SELECT main_id, main_name FROM accounts")}
    people = ""
    for main_id, roles in held.items():
        name = identity.name_of(main_id) or fallback.get(main_id) or str(main_id)
        buttons = "".join(
            f'<form method="post" action="{prefix}/admin/role" class="d-inline">'
            f'<input type="hidden" name="csrf" value="{csrf}"><input type="hidden" name="main" value="{main_id}">'
            f'<input type="hidden" name="role" value="{r}"><input type="hidden" name="do" value="revoke">'
            f'<button class="btn btn-sm btn-outline-secondary me-1" title="{esc(_("Take away"))}">{esc(_(ROLE_LABELS[r]))} ×</button></form>'
            for r in roles if r in ROLE_LABELS)
        people += f'<div class="d-flex gap-3 py-1 border-top align-items-center"><span style="min-width:220px">{esc(name)}</span>{buttons}</div>'
    options = "".join(f'<option value="{esc(n)}">' for _id, n in identity.mains())
    role_options = "".join(f'<option value="{k}">{esc(_(v))}</option>' for k, v in ROLE_LABELS.items())
    note = f'<div class="alert alert-info py-2">{esc(message)}</div>' if message else ""
    stale = "" if age is None or age < 36 else f'<div class="alert alert-warning py-2">{esc(_("The roster is older than a day and a half"))}</div>'
    return f"""{note}{stale}
<div class="d-flex flex-wrap align-items-start gap-5">
<div style="width:fit-content;min-width:300px;max-width:100%"><form method="post" action="{prefix}/admin/alliances"><input type="hidden" name="csrf" value="{csrf}">
<div class="d-flex justify-content-between align-items-center mb-2"><h5 class="mb-0">{esc(_("Who is let in"))}</h5>
<button class="btn btn-sm btn-primary">{esc(_("Save"))}</button></div>
<div class="text-secondary small mb-1">{esc(_("Alliance of the main character, number of mains"))}</div>{rows}</form></div>
<div style="width:520px;max-width:100%"><h5>{esc(_("Roles"))}</h5>
<form method="post" action="{prefix}/admin/role" class="d-flex gap-2 mb-3"><input type="hidden" name="csrf" value="{csrf}"><input type="hidden" name="do" value="grant">
<input class="form-control form-control-sm" style="width:200px" name="who" list="mains" placeholder="{esc(_("Main character"))}" autocomplete="off" required>
<datalist id="mains">{options}</datalist><select class="form-select form-select-sm" name="role" style="width:auto">{role_options}</select>
<button class="btn btn-sm btn-primary">{esc(_("Give"))}</button></form>{people or f'<div class="text-secondary">{esc(_("No roles given yet"))}</div>'}</div>
<div style="width:520px;max-width:100%"><form method="post" action="{prefix}/admin/settings"><input type="hidden" name="csrf" value="{csrf}">
<div class="d-flex justify-content-between align-items-center mb-2"><h5 class="mb-0">{esc(_("Settings"))}</h5>
<button class="btn btn-sm btn-primary">{esc(_("Save"))}</button></div>
<div class="mb-2">{esc(_("Portal doctrine categories with the fits"))}</div>{category_rows}
</form></div>
</div>"""
