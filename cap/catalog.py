"""Shop window: hulls from the price list, their doctrine fits and the modules from those fits.
Reads only own tables: hulls, fits (doctrine snapshot), sde_* (reference copy)."""
import json

from cap import storage

HEAVY_DEFAULT = 500
SLOTS = ("HiSlot", "MedSlot", "LoSlot", "RigSlot", "FighterBay", "DroneBay", "Cargo")
# SDE categories: Module, Drone, Fighter; ammo, boosters and the rest are not sold as modules
SOLD_CATEGORIES = (7, 18, 87)
SHIP_CATEGORY = 6
KINDS = ("DREAD", "CARRIER", "FAX", "OTHER")


def kind_of(raw):
    """A hull of any format the shop does not list by name (for example one typed in the portal's words) goes to OTHER."""
    return raw if raw in KINDS else "OTHER"


def heavy_threshold():
    try:
        return int(storage.get_setting("heavy_m3", str(HEAVY_DEFAULT)))
    except ValueError:
        return HEAVY_DEFAULT


def _marks(ids):
    return ",".join("?" * len(ids))


def _types(c, ids):
    ids = list(set(ids))
    if not ids:
        return {}
    return {r["type_id"]: dict(r) for r in c.execute(f"SELECT * FROM sde_types WHERE type_id IN ({_marks(ids)})", ids)}


def volume(t):
    return round(float(t.get("packaged_volume") or t.get("volume") or 0), 2)


def volumes(type_ids):
    with storage.read() as c:
        return {i: volume(t) for i, t in _types(c, type_ids).items()}


def _craftable(types):
    """What can be built: has a manufacturing blueprint, meta group Tech I / Tech II / none, and is not a named variant of another item."""
    result = set()
    for i, t in types.items():
        named = t["meta_group"] == 1 and t["variation_parent"] not in (None, i)
        if t["buildable"] and t["meta_group"] in (None, 1, 2) and not named:
            result.add(i)
    return result


def craftable_ids(type_ids):
    with storage.read() as c:
        return _craftable(_types(c, type_ids))


def ship_by_name(name):
    with storage.read() as c:
        r = c.execute("SELECT type_id, name FROM sde_types WHERE name=? COLLATE NOCASE AND published=1 AND category_id=?",
                      (name, SHIP_CATEGORY)).fetchone()
        return dict(r) if r else None


def build():
    """Window by hulls on sale: {'hulls': [...], 'modules': [...]}."""
    from cap import market
    with storage.read() as c:
        hulls = [dict(r) for r in c.execute("SELECT * FROM hulls WHERE on_sale=1 ORDER BY position, id")]
        by_type = {h["type_id"]: h for h in hulls}
        fits = [dict(r) for r in c.execute(
            f"SELECT * FROM fits WHERE ship_type_id IN ({_marks(list(by_type) or [0])}) ORDER BY name, id", list(by_type) or [0])]
        for f in fits:
            f["items"] = json.loads(f["items_json"])
        types = _types(c, [i["type_id"] for f in fits for i in f["items"]])
        groups = {r["group_id"]: r["name"] for r in c.execute("SELECT group_id, name FROM sde_groups")}
    made = _craftable(types)
    heavy = heavy_threshold()
    local, _note = market.local_stock()

    fits_of, modules = {}, {}
    for fit in fits:
        rows = {}
        for slot in SLOTS:
            for entry in fit["items"]:
                if entry["slot"] != slot or entry["type_id"] not in types:
                    continue
                item = types[entry["type_id"]]
                key = f"{slot}|{item['type_id']}"
                if key not in rows:
                    vol = volume(item)
                    big = item["type_id"] in made and (slot == "FighterBay" or vol >= heavy)
                    sold = item["category_id"] in SOLD_CATEGORIES
                    # the whole fit is shown; heavy buildable items and everything absent on our market can be picked
                    rows[key] = {"k": key, "id": item["type_id"], "n": item["name"], "q": 0, "vol": vol, "slot": slot,
                                 "shown": sold, "local": item["type_id"] in local, "made": item["type_id"] in made,
                                 "offer": sold and (big or item["type_id"] not in local)}
                rows[key]["q"] += entry["quantity"]
        fits_of.setdefault(fit["ship_type_id"], []).append(
            {"id": fit["id"], "name": " ".join(fit["name"].split()), "rows": list(rows.values())})
        kind = kind_of(by_type[fit["ship_type_id"]]["kind"])
        for entry in fit["items"]:
            item = types.get(entry["type_id"])
            if not item or item["category_id"] not in SOLD_CATEGORIES:
                continue
            row = modules.setdefault(item["type_id"], {"id": item["type_id"], "n": item["name"], "vol": volume(item),
                                                       "made": item["type_id"] in made, "grp": groups.get(item["group_id"], ""),
                                                       "fmts": set()})
            row["fmts"].add(kind)
    return {
        "hulls": [{"id": h["type_id"], "ship": h["name"], "kind": kind_of(h["kind"]), "price": h["price"], "note": h["note"],
                   "fits": fits_of.get(h["type_id"], [])} for h in hulls],
        "modules": [{**row, "fmts": sorted(row["fmts"])} for row in sorted(modules.values(), key=lambda r: (r["grp"], r["n"]))],
    }
