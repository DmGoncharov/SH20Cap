"""Copies the SDE reference (types, groups, buildable flag, meta group/level) from SH20's database into cap.db.
Reads SH20 read-only (its database and the official SDE zip it downloaded).
Run: python -I scripts/sync_sde.py [path to sh20.db] [path to sde.zip]"""
import json
import os
import sqlite3
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from cap import storage  # noqa: E402



def meta_of(zip_path):
    """{type_id: (metaGroupID, variationParentTypeID)} from the official SDE types.jsonl."""
    out = {}
    with zipfile.ZipFile(zip_path) as z, z.open("types.jsonl") as f:
        for line in f:
            d = json.loads(line)
            out[d["_key"]] = (d.get("metaGroupID"), d.get("variationParentTypeID"))
    return out


def main(src_path, zip_path):
    src = sqlite3.connect(f"file:{src_path}?mode=ro", uri=True)
    groups = src.execute("SELECT group_id, category_id, group_name FROM sde_groups").fetchall()
    group_cat = {g[0]: g[1] for g in groups}
    built = {r[0] for r in src.execute("SELECT DISTINCT product_type_id FROM sde_activity_products WHERE activity='manufacturing'")}
    meta = meta_of(zip_path)
    rows = []
    for tid, gid, name, published, volume in src.execute("SELECT type_id, group_id, type_name, published, volume FROM sde_types"):
        mg, parent = meta.get(tid, (None, None))
        rows.append((tid, gid, group_cat.get(gid), name, volume or 0, None, int(bool(published)), mg, parent, int(tid in built)))
    c = storage.conn()
    try:
        c.execute("BEGIN IMMEDIATE")
        c.execute("DELETE FROM sde_types")
        c.execute("DELETE FROM sde_groups")
        c.executemany("INSERT INTO sde_groups (group_id, category_id, name) VALUES (?,?,?)", groups)
        c.executemany("INSERT INTO sde_types (type_id, group_id, category_id, name, volume, packaged_volume, published, meta_group,"
                      " variation_parent, buildable) VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
        c.execute("COMMIT")
    finally:
        c.close()
    print(f"sde_types: {len(rows)}, sde_groups: {len(groups)}, buildable: {sum(r[-1] for r in rows)}")


if __name__ == "__main__":
    sh20 = os.environ.get("SH20_DIR", os.path.join(os.path.dirname(ROOT), "SH20"))
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(sh20, "sh20.db"),
         sys.argv[2] if len(sys.argv) > 2 else os.path.join(sh20, "sde", "sde.zip"))
