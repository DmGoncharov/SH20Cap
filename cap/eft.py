"""EFT text -> (ship name, fit name, [{slot, type_id, quantity}]). Blocks after the header: low, mid, high, rigs; later
blocks are drones, fighters and cargo, told apart by SDE category."""
import re

from cap import storage

HEADER = re.compile(r"^\[(.+?),\s*(.+)\]$")
QTY = re.compile(r"^(.*\S)\s+x(\d+)$")
EMPTY = re.compile(r"^\[Empty .* slot\]$", re.I)
FIT_SLOTS = ("LoSlot", "MedSlot", "HiSlot", "RigSlot")
CATEGORY_DRONE, CATEGORY_FIGHTER = 18, 87


def _lookup(c, name):
    r = c.execute("SELECT type_id, category_id FROM sde_types WHERE name=? COLLATE NOCASE AND published=1", (name,)).fetchone()
    return (r["type_id"], r["category_id"]) if r else None


def parse(text):
    """None when the text has no [Ship, Name] header or the ship is unknown."""
    lines = [ln.strip() for ln in text.replace("\r", "").split("\n")]
    start = next((i for i, ln in enumerate(lines) if HEADER.match(ln)), None)
    if start is None:
        return None
    ship_name, fit_name = HEADER.match(lines[start]).groups()
    blocks, current = [], []
    for ln in lines[start + 1:]:
        if ln:
            current.append(ln)
        else:
            blocks.append(current)
            current = []
    blocks.append(current)
    # the first blank line right after the header only separates it from the low slots
    if blocks and not blocks[0] and len(blocks) > 1:
        blocks = blocks[1:]
    with storage.read() as c:
        ship = _lookup(c, ship_name.strip())
        if not ship:
            return None
        items = []
        for index, block in enumerate(blocks):
            for ln in block:
                if EMPTY.match(ln):
                    continue
                ln = re.sub(r"\s*/OFFLINE$", "", ln, flags=re.I)
                m = QTY.match(ln)
                qty, name = (int(m.group(2)), m.group(1)) if m else (1, ln)
                found = _lookup(c, name)
                if not found and ", " in name:  # a module with a loaded charge: the module comes first
                    found = _lookup(c, name.split(", ", 1)[0])
                if not found:
                    continue
                type_id, category = found
                if index < len(FIT_SLOTS):
                    slot = FIT_SLOTS[index]
                elif category == CATEGORY_FIGHTER:
                    slot = "FighterBay"
                elif category == CATEGORY_DRONE:
                    slot = "DroneBay"
                else:
                    slot = "Cargo"
                items.append({"slot": slot, "type_id": type_id, "quantity": qty})
    return ship_name.strip(), fit_name.strip(), ship[0], items
