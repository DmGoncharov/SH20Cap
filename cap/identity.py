"""Who a character is: the main and its alliance from the roster cache that the portal sync keeps (one entry per character)."""
import json
import os
import time

from cap import storage

DEFAULT_ROSTER = "/home/kot/management-dashboard/.roster_cache.json"
_cache = {"mtime": None, "path": None, "by_id": {}}


def _path():
    return os.environ.get("CAP_ROSTER_FILE") or storage.get_setting("roster_file") or DEFAULT_ROSTER


def _load():
    path = _path()
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return {}
    if _cache["path"] != path or _cache["mtime"] != mtime:
        with open(path, encoding="utf-8") as f:
            rows = json.load(f)
        _cache.update(path=path, mtime=mtime, by_id={r["character_id"]: r for r in rows})
    return _cache["by_id"]


def main_of(character_id, name):
    """(main_id, main_name, main_alliance_name). A character the portal does not know is its own main with no alliance."""
    row = _load().get(character_id)
    if not row or not row.get("main_character_id"):
        return character_id, name, ""
    return row["main_character_id"], row.get("main_character_name") or name, row.get("main_alliance_name") or ""


def characters_of(main_id):
    return [r["character_name"] for r in _load().values() if r.get("main_character_id") == main_id]


def allowed_alliances():
    return {x.strip().lower() for x in storage.get_setting("alliance_names").split(",") if x.strip()}


def is_member(main_alliance_name):
    return bool(main_alliance_name) and main_alliance_name.lower() in allowed_alliances()


def roster_age_hours():
    try:
        return (time.time() - os.path.getmtime(_path())) / 3600
    except OSError:
        return None


def mains():
    """[(main_id, name)] of confirmed mains (the character is its own main), by name."""
    rows = [(r["character_id"], r["character_name"]) for r in _load().values() if r.get("main_character_id") == r["character_id"]]
    return sorted(rows, key=lambda x: x[1].lower())


def alliance_counts():
    """{alliance name: number of mains} from the roster."""
    out = {}
    for main_id, _name in mains():
        alliance = _load()[main_id].get("main_alliance_name") or ""
        if alliance:
            out[alliance] = out.get(alliance, 0) + 1
    return out


def name_of(main_id):
    row = _load().get(main_id)
    return (row.get("main_character_name") or row["character_name"]) if row else None
