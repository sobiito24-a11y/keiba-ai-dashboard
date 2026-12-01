# -*- coding: utf-8 -*-
"""Pure Ver3 time-index ability calculation.

Only historical performance indexes enter this function. Current load weight,
form/state labels, jockey, pace, odds, and popularity deliberately do not
appear in the function signature.
"""
from __future__ import annotations


VER3_ABILITY_WEIGHTS = {
    "recent_average": 0.15,
    "star_index": 0.30,
    "recent_best": 0.20,
    "latest_index": 0.15,
    "distance_index": 0.10,
    "course_index": 0.10,
}


def calculate_ver3_ability_core(
    *,
    recent_average: float,
    star_index: float,
    recent_best: float,
    latest_index: float,
    distance_index: float,
    course_index: float,
) -> float:
    """Return the unadjusted Ver3 ability score from time indexes only."""

    values = {
        "recent_average": recent_average,
        "star_index": star_index,
        "recent_best": recent_best,
        "latest_index": latest_index,
        "distance_index": distance_index,
        "course_index": course_index,
    }
    return sum(float(values[name]) * weight for name, weight in VER3_ABILITY_WEIGHTS.items())


def _finite_index(value):
    """Return a finite numerical index; zero and negative local indexes are valid."""
    import math

    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def jra_star_component(star_index, individual_recent_average, field_recent_average):
    """JRA only: use the horse's own recent average for a missing exact-condition star.

    This is an internal arithmetic substitute, not an observed star index.
    """
    star = _finite_index(star_index)
    if star is not None:
        return star
    own = _finite_index(individual_recent_average)
    return own if own is not None else field_recent_average


def nar_star_component(star_index, individual_recent_average, field_recent_average,
                       *, current_venue=None, past_runs=None):
    """NAR only: individual fallback requires corroborating local history.

    Require at least two index-bearing recent runs, all at today's known venue.
    Unknown/mixed venues retain the established field-average fallback.
    """
    star = _finite_index(star_index)
    if star is not None:
        return star
    own = _finite_index(individual_recent_average)
    if own is None or not isinstance(current_venue, str) or not current_venue.strip():
        return field_recent_average
    if not isinstance(past_runs, (list, tuple)):
        return field_recent_average
    runs = [r for r in past_runs if isinstance(r, dict) and _finite_index(r.get("value")) is not None]
    # Repeated entries are not independent evidence.
    identities = {str(r.get("race_id") or r.get("label") or "") for r in runs}
    venue = current_venue.strip()
    if (len(runs) >= 2 and len(identities - {""}) >= 2
            and all(str(r.get("racecourse") or "").strip() == venue for r in runs)):
        return own
    return field_recent_average
