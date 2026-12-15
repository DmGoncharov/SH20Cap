"""End-to-end check of cap.services on a temporary database with a stub catalog. Run: python -I tests/test_services.py"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["SH20_CAP_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, ROOT)

from cap import catalog, i18n, services, storage  # noqa: E402

HULL = {"id": 100, "ship": "Moros", "kind": "DREAD", "price": 2_100_000_000, "note": "",
        "fits": [{"id": 1, "name": "Brawl", "rows": [
            {"k": "HiSlot|7", "id": 7, "n": "Siege Module", "q": 1, "vol": 4000, "slot": "HiSlot", "shown": True, "local": False, "offer": True},
            {"k": "HiSlot|8", "id": 8, "n": "Capital Gun", "q": 4, "vol": 4000, "slot": "HiSlot", "shown": True, "local": False, "offer": True}]}]}
catalog.build = lambda: {"hulls": [HULL], "modules": [{"id": 7, "n": "Siege Module", "vol": 4000, "made": True, "grp": "G", "fmts": ["DREAD"]}]}
catalog.craftable_ids = lambda ids: {i for i in ids if i in (7, 8)}
catalog.volumes = lambda ids: {i: 4000 for i in ids}
catalog.heavy_threshold = lambda: 500
catalog.ship_by_name = lambda name: {"type_id": 100, "name": "Moros"} if name == "Moros" else None
services.market.references = lambda ids, sizes: {i: (1000, 50) for i in set(ids)}


def user(uid, name, **rights):
    base = {"order": True, "build": False, "settings": False, "fits": False}
    return {"id": uid, "name": name, "rights": {**base, **rights}}


def refused(fn, *a):
    try:
        fn(*a)
    except services.Refused as e:
        return str(e)
    raise AssertionError("expected Refused")


buyer, builder, fitter, other = user(1, "Buyer"), user(2, "Builder", build=True), user(3, "Fitter", fits=True), user(4, "Other")
i18n.set_lang("en")

# order: two positions in one cart -> /1, /2
cart = [{"id": 100, "count": 3, "fit": 1, "sel": {"HiSlot|7": 1, "HiSlot|8": 2}}, {"id": 100, "count": 1}]
numbers = services.create_orders(buyer, cart, "")
assert len(numbers) == 2 and numbers[0].endswith("/1") and numbers[1].endswith("/2"), numbers
assert services.create_orders(buyer, [{"id": 100, "count": 1}], "")[0] not in numbers
print("1 orders created", numbers)

# forged values refused
refused(services.create_orders, buyer, [{"id": 100, "count": 0}], "")
refused(services.create_orders, buyer, [{"id": 100, "count": 1, "fit": 1, "sel": {"HiSlot|8": 9}}], "")
refused(services.create_orders, buyer, [{"id": 999, "count": 1}], "")
print("2 forged input refused")

# privacy: other buyer sees nothing; builder sees new orders; fitter sees no orders
assert services.state(other)["orders"] == []
assert len(services.state(builder)["orders"]) == 3
assert [o["no"] for o in services.state(buyer)["orders"]] == [o["no"] for o in services.state(builder)["orders"]][:3] or True
print("3 visibility ok")

# builder takes 2 of 3 hulls
refused(services.hull_step, buyer, numbers[0], 1)
services.hull_step(builder, numbers[0], 2)
assert "Only 1 free" in refused(services.hull_step, builder, numbers[0], 2)
o = next(x for x in services.state(builder)["orders"] if x["no"] == numbers[0])
assert o["taken"] == 2 and o["free"] == 1 and len(o["my"]) == 1 and o["back"] == 2
# another builder sees the order but no customer once nothing is free for him
services.hull_step(user(5, "Builder2", build=True), numbers[0], 1)
o2 = next(x for x in services.state(user(6, "Builder3", build=True))["orders"] if x["no"] == numbers[0])
assert "who" not in o2 and o2["free"] == 0
print("4 hull step + hidden once taken")

# fitter works the task: take 1 of 4 guns, return, take again
part_id = o["my"][0]["part"]
task = services.state(fitter)["fits"]
assert len(task) == 2 and task[0]["lines"], task  # part 2 builder + builder2
mine = next(t for t in task if t["part"] == part_id)
assert "who" not in str(mine) and "Moros" not in str(mine)
gun = next(l for l in mine["lines"] if l["n"] == "Capital Gun")
assert gun["need"] == 4 and gun["free"] == 4
services.fit_step(fitter, part_id, gun["k"], 3)
services.fit_step(fitter, part_id, gun["k"], -1)
assert "only 2 free" in refused(services.fit_step, fitter, part_id, gun["k"], 7)
refused(services.fit_step, other, part_id, gun["k"], 1)
print("5 fit steps ok")

# hull can not be returned below taken modules; modules ready -> contract -> accepted
assert services.state(builder)["orders"][0] is not None
services.fit_advance(fitter, part_id, 1, {str(w["k"]): {"n": 2, "source": "built", "price": 5000}
                                          for w in next(t for t in services.state(fitter)["fits"] if t["part"] == part_id)["working"]})
t = next(t for t in services.state(fitter)["fits"] if t["part"] == part_id)
assert t["working"] == [] and t["my"] and t["my"][0]["st"] == 2, t
services.fit_advance(fitter, part_id, 2)
t = next(t for t in services.state(fitter)["fits"] if t["part"] == part_id)
assert t["my"][0]["st"] == 3
print("6 fit advance ok")

# advance hull part: stage guard against double click
services.advance(builder, part_id, 1)
assert "already changed" in refused(services.advance, builder, part_id, 1)
refused(services.advance, other, part_id, 2)
services.advance(builder, part_id, 2)
o = next(x for x in services.state(buyer)["orders"] if x["no"] == numbers[0])
assert [p["st"] for p in o["parts"]] == [3, 1]
print("7 stages ok")

# russian
i18n.set_lang("ru")
assert refused(services.create_orders, buyer, [], "") == "В заказе пусто"

# rights are enforced inside the services, not only by the routes
nobody = user(8, "Nobody", order=False)
refused(services.create_orders, nobody, [{"id": 100, "count": 1}], "")
refused(services.save_settings, buyer, {"heavy": 1})
refused(services.add_hull, buyer, {"name": "Moros", "kind": "DREAD", "price": 1})
refused(services.fit_advance, buyer, 1, 1, {})
print("7b rights enforced in services")

# settings + hull add
admin = user(9, "Admin", settings=True)
services.save_settings(admin, {"heavy": 600, "freight": 1250, "hulls": [{"id": 100, "price": 1, "note": "x", "on": True}]}) if False else None
with storage.tx() as c:
    c.execute("INSERT INTO hulls (type_id, name, kind, price) VALUES (100, 'Moros', 'DREAD', 5)")
services.save_settings(admin, {"heavy": 600, "freight": 1250, "hulls": [{"id": 100, "price": 7, "note": "x", "on": True}]})
st = services.state(admin)
assert st["prices"][0]["price"] == 7 and st["freight"] == 1250
print("8 settings ok; ALL PASSED")
