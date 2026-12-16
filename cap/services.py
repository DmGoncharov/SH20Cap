"""Order actions. Everything that comes from the browser is re-checked here.
A user is {"id": main character id, "name": main name, "rights": {...}}."""
import datetime
import sqlite3

from cap import catalog, market, storage
from cap.i18n import _

MAX_QUANTITY = 1_000_000
MAX_CART = 200
MAX_PRICE = 10**15
BUILDING, CONTRACT, ACCEPTED = 1, 2, 3
S_WORKING, S_CONTRACT, S_ACCEPTED = 1, 2, 3
BUILT, HAULED = "built", "hauled"
KINDS = ("DREAD", "CARRIER", "FAX", "OTHER")


class Refused(Exception):
    pass


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def whole(value, low=1, high=MAX_QUANTITY, what=None):
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise Refused(_("{what}: invalid number").format(what=what or _("Quantity")))
    return value


def short_date(iso):
    return f"{iso[8:10]}.{iso[5:7]}" if iso else "—"


def next_number(c, day):
    prefix = f"N{day:%Y%m%d}"
    used = [r["number"] for r in c.execute("SELECT number FROM orders WHERE number LIKE ?", (prefix + "%",))]
    return f"{prefix}{max((int(n[len(prefix):].split('/')[0]) for n in used), default=0) + 1}"


def need(user, right):
    if not user["rights"][right]:
        raise Refused(_("No permission"))


def create_orders(user, cart, due_text):
    need(user, "order")
    if not isinstance(cart, list) or not 0 < len(cart) <= MAX_CART:
        raise Refused(_("The order is empty"))
    today = datetime.datetime.now(datetime.timezone.utc).date()
    due = None
    if due_text:
        try:
            due = datetime.date.fromisoformat(due_text)
        except (TypeError, ValueError):
            raise Refused(_("The \"Needed by\" date is not recognized"))
        if due < today:
            raise Refused(_("The \"Needed by\" date has already passed"))
    shop = catalog.build()
    hulls = {h["id"]: h for h in shop["hulls"]}
    modules = {m["id"]: m for m in shop["modules"]}
    prepared = [_prepare(line, hulls, modules) for line in cart]

    for attempt in range(5):
        try:
            with storage.tx() as c:
                # one cart = one number; positions inside it: N../1, N../2
                numbers, base = [], next_number(c, today)
                for k, (fields, items) in enumerate(prepared, 1):
                    number = base if len(prepared) == 1 else f"{base}/{k}"
                    cur = c.execute(
                        "INSERT INTO orders (number, customer_id, customer_name, type_id, name, is_module, fit_name, quantity,"
                        " unit_price, due, created) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (number, user["id"], user["name"], fields["type_id"], fields["name"], int(fields.get("is_module", False)),
                         fields.get("fit_name", ""), fields["quantity"], fields["unit_price"], due.isoformat() if due else None, now()))
                    c.executemany(
                        "INSERT INTO order_items (order_id, type_id, name, slot, quantity, volume) VALUES (?,?,?,?,?,?)",
                        [(cur.lastrowid, i["type_id"], i["name"], i["slot"], i["quantity"], i["volume"]) for i in items])
                    numbers.append(number)
                return numbers
        except sqlite3.IntegrityError:  # the same number was taken by a concurrent order
            if attempt == 4:
                raise


def _prepare(line, hulls, modules):
    """One cart position -> order fields and composition. Prices are taken from the database only."""
    if not isinstance(line, dict):
        raise Refused(_("Order line not recognized"))
    count = whole(line.get("count"))
    type_id = line.get("id")
    if line.get("mod"):
        module = modules.get(type_id)
        if not module:
            raise Refused(_("This module is no longer in the shop, remove it from the order"))
        return {"type_id": type_id, "name": module["n"], "is_module": True, "quantity": count, "unit_price": None}, []
    hull = hulls.get(type_id)
    if not hull:
        raise Refused(_("This hull is no longer for sale, remove it from the order"))
    fields = {"type_id": type_id, "name": hull["ship"], "quantity": count, "unit_price": hull["price"]}
    selected = line.get("sel") or {}
    if not isinstance(selected, dict):
        raise Refused(_("Order line not recognized"))
    if not selected:
        return fields, []
    fit = next((f for f in hull["fits"] if f["id"] == line.get("fit")), None)
    if not fit:
        raise Refused(_("{ship}: the fit has changed, pick the modules again").format(ship=hull["ship"]))
    items = [
        {"type_id": row["id"], "name": row["n"], "slot": row["slot"], "volume": row["vol"],
         "quantity": whole(selected[row["k"]], 1, row["q"], row["n"])}
        for row in fit["rows"]
        if row["offer"] and row["k"] in selected
    ]
    if len(items) != len(selected):
        raise Refused(_("{ship}: the fit has changed, pick the modules again").format(ship=hull["ship"]))
    fields["fit_name"] = fit["name"]
    return fields, items


# ---- loading: rows as dicts ----
def _rows(c, sql, *args):
    return [dict(r) for r in c.execute(sql, args)]


def _part(c, part_id):
    part = c.execute("SELECT * FROM parts WHERE id=?", (whole(part_id, 1, 2**62, _("Part")),)).fetchone()
    if not part:
        raise Refused(_("Order part not found"))
    part = dict(part)
    part["order"] = dict(c.execute("SELECT * FROM orders WHERE id=?", (part["order_id"],)).fetchone())
    part["order"]["items"] = _rows(c, "SELECT * FROM order_items WHERE order_id=? ORDER BY id", part["order_id"])
    return part


def _supplies(c, part_id):
    return _rows(c, "SELECT * FROM module_supply WHERE part_id=? ORDER BY id", part_id)


# ---- modules of a taken part: what is needed, what is entered ----
def needed(part):
    """Module positions of a part: {key: (type_id, name, pieces needed)}."""
    order = part["order"]
    if order["is_module"]:
        return {0: (order["type_id"], order["name"], part["quantity"])}
    return {i["id"]: (i["type_id"], i["name"], i["quantity"] * part["quantity"]) for i in order["items"]}


def free_lines(part, supplies):
    taken = {}
    for s in supplies:
        taken[s["line"]] = taken.get(s["line"], 0) + s["quantity"]
    return [
        {"k": str(key), "id": type_id, "n": name, "need": need, "taken": taken.get(key, 0),
         "free": max(need - taken.get(key, 0), 0)}
        for key, (type_id, name, need) in needed(part).items()
    ]


def _quantities(entries, lines):
    """Submitted rows {key: {n, ...}} against remainders: [(line, how many, submitted)]."""
    if not isinstance(entries, dict) or not entries:
        raise Refused(_("Enter how many you take"))
    by_key = {line["k"]: line for line in lines}
    result = []
    for key, entry in entries.items():
        line = by_key.get(key)
        if not line or not isinstance(entry, dict):
            raise Refused(_("The order has changed, reload the page"))
        quantity = whole(entry.get("n"), 1, MAX_QUANTITY, line["n"])
        if quantity > line["free"]:
            raise Refused(_("{name}: only {n} free").format(name=line["n"], n=line["free"]))
        result.append((line, quantity, entry))
    return result


def _checked(entries, lines):
    """The same for finished modules: with a source and a price."""
    rows = _quantities(entries, lines)
    made = catalog.craftable_ids([line["id"] for line, _q, _e in rows])
    result = []
    for line, quantity, entry in rows:
        source = entry.get("source")
        if source not in (BUILT, HAULED):
            raise Refused(_("{name}: choose built or delivered").format(name=line["n"]))
        if source == BUILT and line["id"] not in made:
            raise Refused(_("{name}: this is not built, delivery only").format(name=line["n"]))
        price = whole(entry.get("price"), 1, MAX_PRICE, _("{name}, price").format(name=line["n"]))
        result.append((line, quantity, source, price))
    return result


def _insert_supply(c, part_id, user, line, quantity, stage=S_WORKING, source="", price=None, market_price=None, freight=0):
    c.execute(
        "INSERT INTO module_supply (part_id, line, type_id, name, quantity, supplier_id, supplier_name, source, price,"
        " market, freight, stage, created) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (part_id, int(line["k"]), line["id"], line["n"], quantity, user["id"], user["name"], source, price,
         market_price, freight, stage, now()))


def _priced(found, type_id, source, price):
    return {"source": source, "price": price, "market_price": found[type_id][0], "freight": found[type_id][1]}


def _references(type_ids):
    return market.references(type_ids, catalog.volumes(type_ids))


# ---- builders ----
def _taken_by_line(supplies):
    taken = {}
    for s in supplies:
        taken[s["line"]] = taken.get(s["line"], 0) + s["quantity"]
    return taken


def _spare(part, supplies):
    """How many hulls of the part can be returned: it is building and the remaining ships still cover the modules taken."""
    if part["stage"] != BUILDING:
        return 0
    per_ship = {i["id"]: i["quantity"] for i in part["order"]["items"]}
    taken = _taken_by_line(supplies)
    keep = max([-(-n // per_ship[line]) for line, n in taken.items() if per_ship.get(line)] + [0])
    if part["order"]["is_module"] and taken:
        keep = part["quantity"]
    return max(part["quantity"] - keep, 0)


def hull_step(user, number, delta):
    """Taken in the order changes by delta: plus adds to own building part, minus returns free hulls."""
    if not isinstance(delta, int) or isinstance(delta, bool) or not delta:
        raise Refused(_("Quantity not understood"))
    need(user, "build")
    with storage.tx() as c:
        order = c.execute("SELECT * FROM orders WHERE number=?", (number,)).fetchone()
        if not order:
            raise Refused(_("Order not found"))
        parts = [_part(c, r["id"]) for r in c.execute("SELECT id FROM parts WHERE order_id=? ORDER BY id", (order["id"],))]
        own = [p for p in parts if p["builder_id"] == user["id"] and p["stage"] == BUILDING]
        if delta > 0:
            free = order["quantity"] - sum(p["quantity"] for p in parts)
            if delta > free:
                raise Refused(_("Only {n} free").format(n=max(free, 0)))
            if own:
                c.execute("UPDATE parts SET quantity=quantity+? WHERE id=?", (delta, own[-1]["id"]))
            else:
                c.execute("INSERT INTO parts (order_id, builder_id, builder_name, quantity, stage, taken_at) VALUES (?,?,?,?,?,?)",
                          (order["id"], user["id"], user["name"], delta, BUILDING, now()))
            return
        back = -delta
        spare = {p["id"]: _spare(p, _supplies(c, p["id"])) for p in own}
        if back > sum(spare.values()):
            raise Refused(_("You can only return hulls under construction with no fit taken for them"))
        for p in reversed(own):
            n = min(back, spare[p["id"]])
            if not n:
                continue
            if n == p["quantity"]:
                c.execute("DELETE FROM parts WHERE id=?", (p["id"],))
            else:
                c.execute("UPDATE parts SET quantity=quantity-? WHERE id=?", (n, p["id"]))
            back -= n
            if not back:
                break


def advance(user, part_id, stage, entries=None):
    """Next stage of own part. stage: the stage the clicker saw (guards against a double click).
    A part of modules only gets a source and a price when its contract is issued."""
    with storage.read() as c:
        part = _part(c, part_id)
    if part["builder_id"] != user["id"]:
        raise Refused(_("This is not your part of the order"))
    ready = []
    if part["order"]["is_module"] and stage == BUILDING:
        entry = entries.get("0") if isinstance(entries, dict) else None
        if not isinstance(entry, dict):
            raise Refused(_("Choose built or delivered, and the price"))
        line = {"k": "0", "id": part["order"]["type_id"], "n": part["order"]["name"], "free": part["quantity"]}
        ready = _checked({"0": {**entry, "n": part["quantity"]}}, [line])
    found = _references([line["id"] for line, _q, _s, _p in ready])  # before the lock: the request can be slow
    with storage.tx() as c:
        part = _part(c, part["id"])
        if part["stage"] != stage or part["stage"] >= ACCEPTED:
            raise Refused(_("The stage has already changed"))
        new = part["stage"] + 1
        column = "contract_at" if new == CONTRACT else "accepted_at"
        c.execute(f"UPDATE parts SET stage=?, {column}=? WHERE id=?", (new, now(), part["id"]))
        for line, quantity, source, price in ready:
            p = _priced(found, line["id"], source, price)
            _insert_supply(c, part["id"], user, line, quantity, S_CONTRACT, p["source"], p["price"], p["market_price"], p["freight"])


# ---- modules for ships: taken by fitters and by the ship builder, per line ----
def _may_fit(user, part):
    return not part["order"]["is_module"] and (user["rights"]["fits"] or part["builder_id"] == user["id"])


def fit_step(user, part_id, key, delta):
    """Taken in a task line changes by delta: plus takes from the free ones, minus returns own in progress."""
    if not isinstance(delta, int) or isinstance(delta, bool) or not delta:
        raise Refused(_("Quantity not understood"))
    with storage.tx() as c:
        part = _part(c, part_id)
        if not _may_fit(user, part):
            raise Refused(_("This fit is not yours"))
        supplies = _supplies(c, part["id"])
        line = next((x for x in free_lines(part, supplies) if x["k"] == str(key)), None)
        if not line:
            raise Refused(_("No such module in the task"))
        mine = [s for s in supplies if s["supplier_id"] == user["id"] and s["stage"] == S_WORKING and s["line"] == int(line["k"])]
        if delta > 0:
            if delta > line["free"]:
                raise Refused(_("{name}: only {n} free").format(name=line["n"], n=line["free"]))
            if mine:
                c.execute("UPDATE module_supply SET quantity=quantity+? WHERE id=?", (delta, mine[0]["id"]))
            else:
                _insert_supply(c, part["id"], user, line, delta)
            return
        back = -delta
        if back > sum(s["quantity"] for s in mine):
            raise Refused(_("{name}: you have fewer in progress").format(name=line["n"]))
        for s in reversed(mine):
            n = min(back, s["quantity"])
            if n == s["quantity"]:
                c.execute("DELETE FROM module_supply WHERE id=?", (s["id"],))
            else:
                c.execute("UPDATE module_supply SET quantity=quantity-? WHERE id=?", (n, s["id"]))
            back -= n
            if not back:
                break


def _working_lines(user, supplies):
    """Own taken and not yet ready rows as form positions."""
    return [{"k": str(s["id"]), "id": s["type_id"], "n": s["name"], "free": s["quantity"], "ref": str(s["line"])}
            for s in supplies if s["supplier_id"] == user["id"] and s["stage"] == S_WORKING]


def fit_advance(user, part_id, stage, entries=None):
    """Assembly -> contract: ready rows (not necessarily all) with a source and a price. Contract -> accepted: all own."""
    if not (user["rights"]["fits"] or user["rights"]["build"]):
        raise Refused(_("No permission"))
    with storage.read() as c:
        part = _part(c, part_id)
        supplies = _supplies(c, part["id"])
    if stage == S_CONTRACT:
        with storage.tx() as c:
            cur = c.execute("UPDATE module_supply SET stage=? WHERE part_id=? AND supplier_id=? AND stage=?",
                            (S_ACCEPTED, part["id"], user["id"], stage))
            if not cur.rowcount:
                raise Refused(_("The stage has already changed"))
        return
    if stage != S_WORKING:
        raise Refused(_("The stage has already changed"))
    ready = _checked(entries, _working_lines(user, supplies))
    found = _references([line["id"] for line, _q, _s, _p in ready])
    with storage.tx() as c:
        part = _part(c, part["id"])
        ready = _checked(entries, _working_lines(user, _supplies(c, part["id"])))  # under the lock
        for line, quantity, source, price in ready:
            row = dict(c.execute("SELECT * FROM module_supply WHERE id=?", (int(line["k"]),)).fetchone())
            # the ship builder hands modules to himself: accepted at once
            done = S_ACCEPTED if part["builder_id"] == user["id"] else S_CONTRACT
            p = _priced(found, line["id"], source, price)
            if quantity < row["quantity"]:  # part is ready: the rest stays in assembly
                c.execute("UPDATE module_supply SET quantity=quantity-? WHERE id=?", (quantity, row["id"]))
                _insert_supply(c, row["part_id"], user, {"k": str(row["line"]), "id": row["type_id"], "n": row["name"]},
                               quantity, done, p["source"], p["price"], p["market_price"], p["freight"])
            else:
                c.execute("UPDATE module_supply SET stage=?, source=?, price=?, market=?, freight=? WHERE id=?",
                          (done, p["source"], p["price"], p["market_price"], p["freight"], row["id"]))


def quote(user, part_id):
    """JS + delivery references by the part's positions: to whoever enters prices for it."""
    if not str(part_id).isdigit():
        raise Refused(_("Order part not found"))
    with storage.read() as c:
        part = _part(c, int(part_id))
        supplies = _supplies(c, part["id"])
    mine = part["builder_id"] == user["id"] and user["rights"]["build"] and part["order"]["is_module"]
    if not mine and not any(s["supplier_id"] == user["id"] and s["stage"] == S_WORKING for s in supplies):
        raise Refused(_("This fit is not with you"))
    lines = [(str(key), line[0]) for key, line in needed(part).items()]
    found = _references([type_id for _k, type_id in lines])
    return {key: {"market": found[type_id][0], "freight": found[type_id][1]} for key, type_id in lines}


def add_hull(user, data):
    """A new hull from Management; works only when enabled in settings."""
    need(user, "settings")
    if storage.get_setting("hull_add_enabled", "0").strip() != "1":
        raise Refused(_("Adding ships here is turned off"))
    name = str(data.get("name") or "").strip()
    ship = catalog.ship_by_name(name) if name else None
    if not ship:
        raise Refused(_("{name}: no such ship").format(name=name or "—"))
    kind = data.get("kind")
    if kind not in KINDS:
        raise Refused(_("Request not recognized"))
    price = whole(data.get("price"), 0, MAX_PRICE, ship["name"])
    with storage.tx() as c:
        if c.execute("SELECT 1 FROM hulls WHERE type_id=?", (ship["type_id"],)).fetchone():
            raise Refused(_("This ship is already in the list"))
        last = c.execute("SELECT COALESCE(MAX(position), 0) AS p FROM hulls").fetchone()["p"]
        c.execute("INSERT INTO hulls (type_id, name, kind, price, position) VALUES (?,?,?,?,?)",
                  (ship["type_id"], ship["name"], kind, price, last + 1))


def save_settings(user, data):
    need(user, "settings")
    with storage.tx() as c:
        if "heavy" in data:
            storage.set_setting("heavy_m3", whole(data["heavy"], 0, 10**9, _("Threshold")), c)
        if "freight" in data:
            storage.set_setting("freight_isk_m3", whole(data["freight"], 0, 10**9, _("Logistics")), c)
        if "local" in data:
            structure = str(data.get("local") or "").strip()
            if structure and not structure.isdigit():
                raise Refused(_("Citadel ID: digits only"))
            storage.set_setting("local_market_id", structure, c)
            storage.set_setting("local_market_name", str(data.get("title") or "").strip()[:100], c)
            storage.set_setting("local_market_character", str(data.get("who") or "").strip()[:100], c)
        for row in data.get("hulls") or []:
            hull = c.execute("SELECT * FROM hulls WHERE type_id=?", (row.get("id"),)).fetchone()
            if not hull:
                raise Refused(_("Hull not found"))
            c.execute("UPDATE hulls SET price=?, note=?, on_sale=? WHERE id=?",
                      (whole(row.get("price"), 0, MAX_PRICE, hull["name"]), str(row.get("note") or "").strip()[:100],
                       int(bool(row.get("on"))), hull["id"]))


# ---- records: the administrator sees every order and may remove the ones that should not exist ----
MAX_DELETE = 500


def _record(order):
    parts = order["parts"]
    taken = sum(p["quantity"] for p in parts)
    done = taken >= order["quantity"] and all(p["stage"] == ACCEPTED for p in parts)
    return {"no": order["number"], "at": (order["created"] or "")[:10], "who": order["customer_name"],
            "name": order["name"], "mod": bool(order["is_module"]), "qty": order["quantity"], "taken": taken,
            "parts": len(parts), "supplies": sum(len(p["supplies"]) for p in parts),
            "contracts": sum(1 for p in parts if p["stage"] >= CONTRACT),
            "status": "done" if done else "work" if taken else "new"}


def records(user, orders):
    return [_record(o) for o in orders] if user["rights"].get("admin") else []


def delete_orders(user, numbers):
    """Removes whole orders with their parts and supplies. Only the administrator; numbers that are gone are skipped."""
    if not user["rights"].get("admin"):
        raise Refused(_("No permission"))
    if not isinstance(numbers, list) or not 0 < len(numbers) <= MAX_DELETE or not all(isinstance(n, str) for n in numbers):
        raise Refused(_("Nothing is selected"))
    with storage.tx() as c:
        marks = ",".join("?" * len(numbers))
        ids = [r["id"] for r in c.execute(f"SELECT id FROM orders WHERE number IN ({marks})", numbers)]
        if not ids:
            raise Refused(_("These orders no longer exist"))
        for order_id in ids:
            c.execute("DELETE FROM orders WHERE id=?", (order_id,))
    return len(ids)


# ---- board: the administrator's own notes in columns of cards ----
MAX_TITLE, MAX_NOTES, MAX_COLUMN = 200, 5000, 60


def _admin(user):
    if not user["rights"].get("admin"):
        raise Refused(_("No permission"))


def _text(value, limit, what, empty=False):
    value = value.strip() if isinstance(value, str) else ""
    if (not value and not empty) or len(value) > limit:
        raise Refused(_("{what}: up to {n} characters").format(what=what, n=limit))
    return value


def board_load(user):
    """Columns with their cards; the three starting columns appear on first use."""
    if not user["rights"].get("admin"):
        return []
    with storage.read() as c:
        empty = not c.execute("SELECT 1 FROM board_columns").fetchone()
    if empty:
        with storage.tx() as c:
            if not c.execute("SELECT 1 FROM board_columns").fetchone():
                for i, name in enumerate((_("Idea"), _("In progress"), _("Done"))):
                    c.execute("INSERT INTO board_columns (name, position) VALUES (?, ?)", (name, i))
    with storage.read() as c:
        columns = _rows(c, "SELECT * FROM board_columns ORDER BY position, id")
        by_column = {col["id"]: [] for col in columns}
        for card in _rows(c, "SELECT * FROM board_cards ORDER BY position, id"):
            by_column[card["column_id"]].append({"id": card["id"], "title": card["title"], "notes": card["notes"],
                                                 "at": card["created"], "upd": card["updated"]})
    return [{"id": col["id"], "name": col["name"], "cards": by_column[col["id"]]} for col in columns]


def _ident(value):
    if isinstance(value, bool) or not isinstance(value, int):
        raise Refused(_("Request not recognized"))
    return value


def board_do(user, data):
    _admin(user)
    op = data.get("op")
    with storage.tx() as c:
        if op == "addcol":
            name = _text(data.get("name"), MAX_COLUMN, _("Section name"))
            last = c.execute("SELECT COALESCE(MAX(position), 0) AS p FROM board_columns").fetchone()["p"]
            c.execute("INSERT INTO board_columns (name, position) VALUES (?, ?)", (name, last + 1))
        elif op == "namecol":
            name = _text(data.get("name"), MAX_COLUMN, _("Section name"))
            c.execute("UPDATE board_columns SET name=? WHERE id=?", (name, _ident(data.get("id"))))
        elif op == "delcol":
            column = _ident(data.get("id"))
            if c.execute("SELECT 1 FROM board_cards WHERE column_id=?", (column,)).fetchone():
                raise Refused(_("The section still has cards: move or delete them first"))
            c.execute("DELETE FROM board_columns WHERE id=?", (column,))
        elif op == "addcard":
            column = _ident(data.get("column"))
            if not c.execute("SELECT 1 FROM board_columns WHERE id=?", (column,)).fetchone():
                raise Refused(_("Section not found"))
            title = _text(data.get("title"), MAX_TITLE, _("Card"))
            top = c.execute("SELECT COALESCE(MIN(position), 1) AS p FROM board_cards WHERE column_id=?", (column,)).fetchone()["p"]
            c.execute("INSERT INTO board_cards (column_id, title, position, created, updated) VALUES (?,?,?,?,?)",
                      (column, title, top - 1, now(), now()))
        elif op == "card":
            card = _ident(data.get("id"))
            row = c.execute("SELECT * FROM board_cards WHERE id=?", (card,)).fetchone()
            if not row:
                raise Refused(_("Card not found"))
            title = _text(data["title"], MAX_TITLE, _("Card")) if "title" in data else row["title"]
            notes = _text(data["notes"], MAX_NOTES, _("Note"), empty=True) if "notes" in data else row["notes"]
            if (title, notes) != (row["title"], row["notes"]):
                c.execute("UPDATE board_cards SET title=?, notes=?, updated=? WHERE id=?", (title, notes, now(), card))
        elif op == "delcard":
            c.execute("DELETE FROM board_cards WHERE id=?", (_ident(data.get("id")),))
        elif op == "layout":
            columns = data.get("columns")
            if not isinstance(columns, list):
                raise Refused(_("Request not recognized"))
            known = {r["id"] for r in c.execute("SELECT id FROM board_columns")}
            cards = {r["id"] for r in c.execute("SELECT id FROM board_cards")}
            seen = set()
            for entry in columns:
                column, ids = _ident(entry.get("id")), entry.get("cards")
                if column not in known or not isinstance(ids, list):
                    raise Refused(_("Section not found"))
                for place, card in enumerate(ids):
                    if _ident(card) not in cards or card in seen:
                        raise Refused(_("Card not found"))
                    seen.add(card)
                    c.execute("UPDATE board_cards SET column_id=?, position=? WHERE id=?", (column, place, card))
        else:
            raise Refused(_("Request not recognized"))


# ---- what is visible to whom. Hidden things never reach the response ----
def _price(s):
    return {"n": s["name"], "q": s["quantity"], "price": s["price"], "market": s["market"], "freight": s["freight"],
            "source": s["source"]}


def _task(part, user, made, supplies):
    """Modules of a part by lines: needed, taken, free; own in progress and own handed over."""
    mine = [s for s in supplies if s["supplier_id"] == user["id"]]
    return {
        "part": part["id"], "no": part["order"]["number"], "due": short_date(part["order"]["due"]),
        "lines": [{"k": x["k"], "n": x["n"], "need": x["need"], "taken": x["taken"], "free": x["free"],
                   "mine": sum(s["quantity"] for s in mine if str(s["line"]) == x["k"])} for x in free_lines(part, supplies)],
        "working": [{"k": str(s["id"]), "ref": str(s["line"]), "n": s["name"], "free": s["quantity"], "made": s["type_id"] in made}
                    for s in mine if s["stage"] == S_WORKING],
        "my": [{**_price(s), "st": s["stage"]} for s in mine],
    }


def _part_view(part, user, builder, made):
    """A part as seen by its builder or by the customer. Modules show once entered."""
    supplies = part["supplies"]
    ready = [s for s in supplies if s["price"] is not None]
    done = free_lines(part, ready)
    data = {"n": part["quantity"], "st": part["stage"], "mods": [_price(s) for s in ready],
            "complete": not any(x["free"] for x in done)}
    if builder:
        data["part"] = part["id"]
        if not part["order"]["is_module"] and part["order"]["items"]:
            data["task"] = _task(part, user, made, supplies)
        for row, s in zip(data["mods"], ready):
            if s["supplier_id"] != user["id"]:
                row.update(who=s["supplier_name"], st=s["stage"])
    return data


def _visible(order, user, builder, made):
    parts = order["parts"]
    taken = sum(p["quantity"] for p in parts)
    own = order["customer_id"] == user["id"]
    mine = [p for p in parts if builder and p["builder_id"] == user["id"]]
    data = {
        "no": order["number"], "id": order["type_id"], "name": order["name"], "mod": bool(order["is_module"]),
        "qty": order["quantity"], "taken": taken, "free": max(order["quantity"] - taken, 0),
        "price": order["unit_price"], "due": short_date(order["due"]),
        "own": own, "my": [_part_view(p, user, True, made) for p in mine],
        "back": sum(_spare(p, p["supplies"]) for p in mine),
        # to the archive: everything taken and every part accepted
        "done": taken >= order["quantity"] and all(p["stage"] == ACCEPTED for p in parts),
    }
    if own or mine or (builder and data["free"]):
        data["who"] = order["customer_name"]
        data["items"] = [{"id": i["type_id"], "n": i["name"], "q": i["quantity"]} for i in order["items"]]
        data["fit"] = order["fit_name"]
        if order["is_module"]:
            data["made"] = order["type_id"] in made
    if own:
        data["parts"] = [{"me": p["builder_id"] == user["id"], "who": p["builder_name"], **_part_view(p, user, False, made)}
                         for p in parts]
    return data


def fit_tasks(user, orders, made):
    """Fitters' tasks: order number and modules. No ship, no customer, no hull price."""
    if not user["rights"]["fits"]:
        return []
    tasks = []
    for order in orders:
        if order["is_module"]:
            continue
        for part in order["parts"]:
            if part["builder_id"] == user["id"]:  # own ship is handled in Orders
                continue
            task = _task(part, user, made, part["supplies"])
            if not task["lines"]:
                continue
            if any(x["free"] for x in task["lines"]) or task["my"]:
                task["to"] = part["builder_name"]
            tasks.append(task)
    return tasks


def _load_orders(c):
    orders = _rows(c, "SELECT * FROM orders ORDER BY id DESC")
    by_order = {o["id"]: o for o in orders}
    for o in orders:
        o["items"], o["parts"] = [], []
    for i in _rows(c, "SELECT * FROM order_items ORDER BY id"):
        by_order[i["order_id"]]["items"].append(i)
    parts = {}
    for p in _rows(c, "SELECT * FROM parts ORDER BY id"):
        p["supplies"], p["order"] = [], by_order[p["order_id"]]
        by_order[p["order_id"]]["parts"].append(p)
        parts[p["id"]] = p
    for s in _rows(c, "SELECT * FROM module_supply ORDER BY id"):
        parts[s["part_id"]]["supplies"].append(s)
    return orders


def state(user):
    may = user["rights"]
    shop = catalog.build() if may["order"] else {"hulls": [], "modules": []}
    with storage.read() as c:
        orders = _load_orders(c)
        hulls = _rows(c, "SELECT * FROM hulls ORDER BY position, id") if may["settings"] else []
    made = catalog.craftable_ids([i["type_id"] for o in orders for i in o["items"]] + [o["type_id"] for o in orders if o["is_module"]])
    builder = may["build"]
    data = {"me": {**may, "id": user["id"]}, **shop,
            "orders": [_visible(o, user, builder, made) for o in orders if builder or o["customer_id"] == user["id"]],
            "fits": fit_tasks(user, orders, made)}
    if may.get("admin"):
        data["records"] = records(user, orders)
        data["board"] = board_load(user)
    if may["order"]:
        data["market"] = market.local_name()
    data["token_alert"] = market.token_alert(user)
    if may["settings"]:
        data["hull_add"] = storage.get_setting("hull_add_enabled", "0").strip() == "1"
        data["heavy"] = catalog.heavy_threshold()
        data["freight"] = market.freight_rate()
        data["local"] = {"id": storage.get_setting("local_market_id", ""), "title": market.local_name(), "who": storage.get_setting("local_market_character", ""),
                         "note": market.local_stock()[1],
                         "list": [{"id": str(i), "n": n} for i, n in market.known_structures()]}
        data["prices"] = [{"id": h["type_id"], "ship": h["name"], "kind": h["kind"], "price": h["price"], "note": h["note"],
                          "on": bool(h["on_sale"])} for h in hulls]
    return data
