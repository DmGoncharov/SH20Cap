"""Price reference for a module: lowest sell order in the reference market (ESI) plus delivery by volume."""
import logging
import time
from concurrent.futures import ThreadPoolExecutor

import requests

from cap import storage
from cap.i18n import _

logger = logging.getLogger(__name__)

ESI = "https://esi.evetech.net/latest/markets/{region}/orders/"
CACHE_SECONDS = 3600
_cache = {}


def _number(key, default):
    try:
        return int(storage.get_setting(key, default))
    except ValueError:
        return int(default)


def freight_rate():
    """Delivery, ISK per m3."""
    return _number("freight_isk_m3", "0")


def lowest_sell(region, station, type_id):
    """Sell price in ISK, or None when there are no orders or ESI did not answer."""
    key = (region, station, type_id)
    hit = _cache.get(key)
    if hit and hit[0] > time.time():
        return hit[1] or None
    prices, page, pages = [], 1, 1
    try:
        while page <= pages:
            r = requests.get(ESI.format(region=region), timeout=10, headers={"User-Agent": "sh20cap"},
                             params={"order_type": "sell", "type_id": type_id, "page": page})
            r.raise_for_status()
            pages = int(r.headers.get("X-Pages", 1))
            prices += [o["price"] for o in r.json() if o["location_id"] == station]
            page += 1
    except (requests.RequestException, ValueError, KeyError) as error:
        logger.warning("price of %s not received: %s", type_id, error)
        return None
    best = round(min(prices)) if prices else 0
    _cache[key] = (time.time() + CACHE_SECONDS, best)
    return best or None


def references(type_ids, sizes):
    """{type_id: (price in the reference market or None, delivery per unit)}; sizes: {type_id: volume}."""
    ids = list(set(type_ids))
    if not ids:
        return {}
    region, station = _number("market_region_id", "0"), _number("market_station_id", "0")
    rate = freight_rate()
    if not region or not station:
        return {i: (None, round(sizes.get(i, 0) * rate)) for i in ids}
    with ThreadPoolExecutor(max_workers=6) as pool:
        sells = dict(zip(ids, pool.map(lambda i: lowest_sell(region, station, i), ids)))
    return {i: (sells[i], round(sizes.get(i, 0) * rate)) for i in ids}


# our market (citadel): what is already sold on the spot; token reading comes with the token module
def local_stock():
    """(set of type_id, note) for items listed on our market; empty until a market and a token are set."""
    return set(), _("our market is not set")


def token_alert(user):
    return ""


def local_name():
    return storage.get_setting("local_market_name", "").strip()


def known_structures():
    return []
