"""Admin page of the shop: who is let in (alliances), settings, roles. Plain HTML, one row per entry."""
import html

from cap import access, identity, storage
from cap.i18n import _

ROLE_LABELS = {"build": "Builder", "fits": "Fitter", "settings": "Prices and settings"}


def render(csrf, message=""):
    esc = html.escape
    allowed = identity.allowed_alliances()
    counts = identity.alliance_counts()
    age = identity.roster_age_hours()
    names = sorted(set(counts) | {a for a in storage.get_setting("alliance_names").split(",") if a.strip()}, key=str.lower)
    chk = lambda on: " checked" if on else ""
    rows = "".join(
        f'<label class="d-flex gap-2 py-1 border-top"><input type="checkbox" name="a" value="{esc(n)}"{chk(n.lower() in allowed)}>'
        f'<span class="flex-fill">{esc(n)}</span><span class="text-secondary">{counts.get(n, 0)}</span></label>' for n in names
    ) or f'<div class="text-secondary">{esc(_("The roster is not available"))}</div>'
    with storage.read() as c:
        held = {}
        for r in c.execute("SELECT main_id, role FROM roles ORDER BY main_id"):
            held.setdefault(r["main_id"], []).append(r["role"])
        fallback = {r["main_id"]: r["main_name"] for r in c.execute("SELECT main_id, main_name FROM accounts")}
    people = ""
    for main_id, roles in held.items():
        name = identity.name_of(main_id) or fallback.get(main_id) or str(main_id)
        buttons = "".join(
            f'<form method="post" action="/cap/admin/role" class="d-inline">'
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
<div class="row g-4">
<div class="col-12 col-xl-4"><h5>{esc(_("Who is let in"))}</h5>
<form method="post" action="/cap/admin/alliances"><input type="hidden" name="csrf" value="{csrf}">
<div class="text-secondary small mb-1">{esc(_("Alliance of the main character, number of mains"))}</div>{rows}
<button class="btn btn-sm btn-primary mt-2">{esc(_("Save"))}</button></form></div>
<div class="col-12 col-xl-4"><h5>{esc(_("Roles"))}</h5>
<form method="post" action="/cap/admin/role" class="d-flex gap-2 mb-3"><input type="hidden" name="csrf" value="{csrf}"><input type="hidden" name="do" value="grant">
<input class="form-control form-control-sm" name="who" list="mains" placeholder="{esc(_("Main character"))}" autocomplete="off" required>
<datalist id="mains">{options}</datalist><select class="form-select form-select-sm" name="role" style="max-width:200px">{role_options}</select>
<button class="btn btn-sm btn-primary">{esc(_("Give"))}</button></form>{people or f'<div class="text-secondary">{esc(_("No roles given yet"))}</div>'}</div>
<div class="col-12 col-xl-4"><h5>{esc(_("Settings"))}</h5>
<form method="post" action="/cap/admin/settings"><input type="hidden" name="csrf" value="{csrf}">
<label class="d-block mb-2">{esc(_("Portal doctrine categories with the fits (comma separated)"))}
<input class="form-control form-control-sm" name="fits_categories" value="{esc(storage.get_setting('fits_categories'))}"></label>
<label class="d-flex gap-2 mb-2"><input type="checkbox" name="hull_add_enabled" value="1"{chk(storage.get_setting('hull_add_enabled') == '1')}>
{esc(_("Those who change prices can add new ships in Management"))}</label>
<button class="btn btn-sm btn-primary">{esc(_("Save"))}</button></form></div>
</div>"""
