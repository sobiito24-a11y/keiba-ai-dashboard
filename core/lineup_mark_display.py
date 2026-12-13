"""Display-only helpers, independent of the prediction module and its reload lifecycle."""
from collections.abc import Mapping

MARK_ORDER = {"◎": 1, "○": 2, "▲": 3, "△": 4, "☆": 5}


def packet(horse):
    value = horse.get("unified_mark_display")
    return value if isinstance(value, Mapping) else {}


def mark_order(horse, *, withdrawn=False):
    p = packet(horse)
    if withdrawn or p.get("status") != "ready":
        return None
    mark = p.get("mark")
    return MARK_ORDER.get(mark) if isinstance(mark, str) else None


def lineup_mark_status(view, cells=None):
    if not view or not all("unified_mark_display" in h for h in view):
        return None
    if not all(packet(h).get("status") == "ready" for h in view):
        return "unavailable"
    return "axis" if any(mark_order(h, withdrawn=bool((cells or {}).get(str(h.get("no")), {}).get("withdrawn"))) == 1
                         for h in view) else "no_axis"
