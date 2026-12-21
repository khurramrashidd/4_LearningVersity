"""Education data for the dashboard (the upgrade of the old literacy tracker).

- World Bank Open Data API (free, no key): literacy and school indicators for India
  and other countries, cached for 12 hours per request.
- Census of India 2001 and 2011 state literacy rates (data/state_literacy.json)."""

from __future__ import annotations

import threading
import time

from . import content
from .net import client

API = "https://api.worldbank.org/v2/country/{codes}/indicator/{ind}"
CACHE_SECONDS = 12 * 3600
INDICATORS = {
    "adult": "SE.ADT.LITR.ZS",  # adult literacy rate, 15+, %
    "adult_f": "SE.ADT.LITR.FE.ZS",
    "adult_m": "SE.ADT.LITR.MA.ZS",
    "youth": "SE.ADT.1524.LT.ZS",  # youth literacy, 15-24, %
    "primary": "SE.PRM.CMPT.ZS",  # primary completion rate, % of age group
    "secondary": "SE.SEC.ENRR",  # secondary school enrolment, % gross
}
# Eight entities, one fixed chart colour each (static/js/tools.js PALETTE follows this order).
COUNTRIES = {"IND": "India", "WLD": "World", "SAS": "South Asia", "BGD": "Bangladesh", "PAK": "Pakistan",
             "NPL": "Nepal", "LKA": "Sri Lanka", "CHN": "China"}
_cache: dict[tuple, tuple[float, list]] = {}
_lock = threading.Lock()


class DataError(Exception):
    pass


def series(indicator: str, codes: list[str], transport=None) -> list[dict]:
    """[{code, name, points: [(year, value)], latest: (year, value) | None}] for each country."""
    ind = INDICATORS.get(indicator)
    codes = [c for c in codes if c in COUNTRIES][:6] or ["IND"]
    if not ind:
        raise DataError("unknown indicator")
    key = (ind, tuple(codes))
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < CACHE_SECONDS:
            return hit[1]
    try:
        with client(transport) as c:
            r = c.get(API.format(codes=";".join(codes), ind=ind), params={"format": "json", "per_page": 1000, "date": "1990:2026"})
        r.raise_for_status()
        payload = r.json()
    except Exception as exc:  # noqa: BLE001 - network or JSON problem
        raise DataError(str(exc)[:120]) from exc
    rows = payload[1] if isinstance(payload, list) and len(payload) > 1 and isinstance(payload[1], list) else []
    by: dict[str, list] = {c: [] for c in codes}
    for row in rows:
        code = (row.get("countryiso3code") or (row.get("country") or {}).get("id") or "").upper()
        if code in by and row.get("value") is not None:
            try:
                by[code].append((int(row["date"]), round(float(row["value"]), 1)))
            except (TypeError, ValueError):
                continue
    out = []
    for code in codes:
        pts = sorted(by[code])
        out.append({"code": code, "name": COUNTRIES[code], "points": pts, "latest": pts[-1] if pts else None})
    with _lock:
        _cache[key] = (time.time(), out)
    return out


def states(sort: str = "2011") -> dict:
    content.load()
    rows = list(content.STATES["states"])
    rows.sort(key=lambda s: -s["2011"] if sort == "2011" else s["name"])
    return {**content.STATES, "states": rows}
