"""Versioned, write-once Dashboard forecast; legacy prediction remains immutable."""
from collections.abc import Mapping
from copy import deepcopy
from datetime import datetime, timezone

KEY = "unified_marks_v1"
TRIAL_KEY = "unified_marks_v3_research_v1"
MARKS = ("◎", "○", "▲", "△", "☆")


def _unavailable(race):
    return dict(status="unavailable", version="unavailable", race_id=str(race.get("race_id") or ""),
                reason="保存統一印の照合不一致", rows=[])


def display_packet(race):
    if KEY not in race:
        from .unified_marks_shadow import research_marks
        return research_marks(race)
    p = race[KEY]
    try:
        if not isinstance(p, Mapping) or p["race_id"] != str(race["race_id"]) or p["mode"] != race["race_mode"] or p.get("prediction_created_at") != race.get("prediction_created_at"):
            return _unavailable(race)
        if not isinstance(p["version"], str) or not p["version"] or p["origin"] not in ("new_prediction", "legacy_recomputed") or not p["recorded_at"]:
            return _unavailable(race)
        if p["status"] == "unavailable" and p["rows"] == []:
            return deepcopy(p)
        names = {int(h["horse_no"]): h["horse_name"] for h in race["horses"]}
        rows = p["rows"]
        if p["status"] != "shadow" or not isinstance(rows, list) or not 1 <= len(rows) <= 5:
            return _unavailable(race)
        if len(names) != len(race["horses"]) or len({r["no"] for r in rows}) != len(rows):
            return _unavailable(race)
        if not all(type(r["no"]) is int and names.get(r["no"]) == r["name"] and r["mark"] in MARKS
                   and isinstance(r["reasons"], list) and all(isinstance(x, str) for x in r["reasons"]) for r in rows):
            return _unavailable(race)
        axes = sum(r["mark"] == "◎" for r in rows)
        if axes > 1 or type(p["axis_selected"]) is not bool or p["axis_selected"] != bool(axes):
            return _unavailable(race)
        return deepcopy(p)
    except (KeyError, TypeError, ValueError, AttributeError):
        return _unavailable(race)


def freeze_race(race, origin="legacy_recomputed"):
    # Keep the official v2 forecast exactly as recorded. A separate, write-once
    # v3 packet is for offline evaluation only, never for display or decisions.
    if KEY in race and TRIAL_KEY in race:
        return race
    additions = {}
    stamp = datetime.now(timezone.utc).isoformat()
    def stamp_packet(p, source):
        p.update(mode=race.get("race_mode"), prediction_created_at=race.get("prediction_created_at"),
                 race_id=str(race.get("race_id") or ""), origin=source, recorded_at=stamp)
        return p
    if KEY not in race:
        additions[KEY] = stamp_packet(display_packet(race), origin)
    if TRIAL_KEY not in race:
        # An already-frozen official forecast is not evidence that v3 was
        # recorded at prediction time. Preserve that distinction.
        source = "legacy_recomputed" if KEY in race else origin
        from .unified_marks_trial import research_marks as trial_marks
        additions[TRIAL_KEY] = stamp_packet(trial_marks(race, trial=True), source)
    return dict(race, **additions)


def freeze_event(event, origin="legacy_recomputed", race_id=None):
    races = [freeze_race(r, origin) if race_id is None or str(r.get("race_id")) == str(race_id) else r
             for r in event["races"]]
    return dict(event, races=races) if any(a is not b for a,b in zip(races,event["races"])) else event
