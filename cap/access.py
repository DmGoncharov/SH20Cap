"""Rights of a person (keyed by the main character): roles from the admin page, plus alliance membership."""
ROLES = ("build", "fits", "settings")


def rights(c, main_id, allowed, is_admin=False):
    """{'order','build','settings','fits'}. The admin has everything; any role also lets one in."""
    if is_admin:
        return {"order": True, "build": True, "settings": True, "fits": True}
    held = {r["role"] for r in c.execute("SELECT role FROM roles WHERE main_id=?", (main_id,))}
    return {"order": bool(allowed or held), "build": "build" in held, "settings": "settings" in held,
            "fits": "fits" in held}


def can_open(user):
    return any(user["rights"].values())
