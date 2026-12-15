"""Reads doctrine fits of the portal's chosen categories (session cookie, via SH20's reader) into cap.db table fits.
The category list is the setting 'fits_categories' (comma separated). Run: python -I scripts/sync_fits.py"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SH20_DIR = os.environ.get("SH20_DIR", os.path.join(os.path.dirname(ROOT), "SH20"))
sys.path.insert(0, ROOT)
sys.path.insert(0, SH20_DIR)

from cap import eft, storage  # noqa: E402
from engine import aa_fittings  # noqa: E402


def main():
    wanted = {x.strip().lower() for x in storage.get_setting("fits_categories").split(",") if x.strip()}
    if not wanted:
        sys.exit("setting fits_categories is empty")
    try:
        doctrines = [d for d in aa_fittings.list_doctrines() if wanted & {c.lower() for c in d["cats"]}]
    except aa_fittings.SessionExpired:
        sys.exit("portal session cookie is not valid: refresh it with the browser extension")
    seen, skipped = {}, 0
    for d in doctrines:
        for fit_id in aa_fittings.doctrine_fit_ids(d["id"]):
            if fit_id in seen:
                continue
            text = aa_fittings.fit_text(fit_id)
            time.sleep(0.3)
            parsed = eft.parse(text) if text else None
            if not parsed:
                skipped += 1
                continue
            _ship, name, ship_id, items = parsed
            seen[fit_id] = (name, ship_id, items)
    if not seen:
        sys.exit("no fits found: nothing changed")
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())
    with storage.tx() as c:
        c.execute("DELETE FROM fits")
        c.executemany("INSERT INTO fits (id, name, ship_type_id, items_json, updated) VALUES (?,?,?,?,?)",
                      [(i, n, s, json.dumps(items), stamp) for i, (n, s, items) in seen.items()])
    print(f"doctrines: {len(doctrines)}, fits: {len(seen)}, skipped: {skipped}")


if __name__ == "__main__":
    main()
