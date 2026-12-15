"""One-time start of the hull price list from a JSON file; does nothing if hulls already exist.
Run: python -I scripts/seed_hulls.py prices.json   (items: group, ship, price, note, sid)"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cap import storage  # noqa: E402


def main(path):
    rows = json.load(open(path, encoding="utf-8"))
    with storage.tx() as c:
        if c.execute("SELECT 1 FROM hulls").fetchone():
            print("hulls already exist: nothing changed")
            return
        c.executemany("INSERT INTO hulls (type_id, name, kind, price, note, position) VALUES (?,?,?,?,?,?)",
                      [(r["sid"], r["ship"], r["group"], r["price"], r.get("note", ""), i) for i, r in enumerate(rows, 1)])
    print(f"hulls: {len(rows)}")


if __name__ == "__main__":
    main(sys.argv[1])
