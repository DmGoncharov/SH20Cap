"""Translations from .po catalogs (source text is English). No Django: a small parser, language per request."""
import ast
import contextvars
import os

_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "locale")
_lang = contextvars.ContextVar("cap_lang", default="en")
_cache = {}


def _unquote(s):
    return ast.literal_eval(s)


def parse_po(path):
    """{(context, msgid): msgstr}; empty and fuzzy entries are skipped."""
    out, cur, field, fuzzy = {}, {}, None, False

    def flush():
        nonlocal cur, fuzzy
        if cur.get("msgid") and cur.get("msgstr") and not fuzzy:
            out[(cur.get("msgctxt", ""), cur["msgid"])] = cur["msgstr"]
        cur, fuzzy = {}, False

    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                flush()
                field = None
            elif line.startswith("#,") and "fuzzy" in line:
                fuzzy = True
            elif line.startswith("#"):
                continue
            elif line.startswith(("msgctxt ", "msgid ", "msgstr ")):
                key, _, val = line.partition(" ")
                field = key
                cur[key] = _unquote(val)
            elif line.startswith('"') and field:
                cur[field] += _unquote(line)
    flush()
    return out


def catalog(lang, domain="django"):
    key = (lang, domain)
    if key not in _cache:
        path = os.path.join(_DIR, lang, "LC_MESSAGES", domain + ".po")
        _cache[key] = parse_po(path) if os.path.exists(path) else {}
    return _cache[key]


def set_lang(code):
    """Language from a browser header or a setting; only languages with a catalog, otherwise English."""
    code = (code or "en").lower().replace("_", "-").split("-")[0]
    _lang.set(code if os.path.isdir(os.path.join(_DIR, code)) else "en")


def get_lang():
    return _lang.get()


def _(text):
    return catalog(_lang.get()).get(("", text), text)


def pgettext(context, text):
    return catalog(_lang.get()).get((context, text), text)
