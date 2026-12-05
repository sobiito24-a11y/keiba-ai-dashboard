"""Descriptive class-index research, separate from all prediction scores.

Reference: median index of prior podium finishers at the same venue, surface,
distance and explicit class/age/group. No cross-class conversion is learned.
Unknown or mixed class and insufficient reference samples abstain.
"""
from collections import defaultdict, Counter
from collections.abc import Mapping
from datetime import date, datetime
from statistics import median
from math import isfinite
import re
from .class_index_context import display_parse_class, JRA_VENUES
from .game_ui_frames import normalize_name

MIN_HORSES = 30
MIN_RACES = 10


def _date(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except (ValueError, TypeError):
        return None


def _time(value):
    try:
        result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return result if result.tzinfo is not None else None
    except (ValueError, TypeError):
        return None


def _number(value):
    try:
        n = float(value)
        return n if not isinstance(value, bool) and isfinite(n) else None
    except (ValueError, TypeError, OverflowError):
        return None


def _tuple(value):
    return tuple(_tuple(v) if isinstance(v, (list, tuple)) else v for v in value)


def class_key(run):
    venue = str(run.get("venue") or "")
    context = run.get("class_context")
    if not isinstance(context, Mapping) or context.get("venue") != venue:
        return None
    # Require source-faithful reparse of the recorded label; avoid legacy
    # classes silently turning into a learned performance baseline.
    p = display_parse_class(venue, context.get("raw"))
    if not p or p["kind"] not in ("jra_flat", "grade", "nar_general"):
        return None
    if p["flags"] or (p["kind"] != "grade" and len(p["classes"]) != 1):
        return None
    if venue in JRA_VENUES and not p["age"]:
        return None
    if p["kind"] == "nar_general" and not any(g for _, g in p["groups"]):
        return None
    surface = str(run.get("surface") or "")
    surface = {"ダート": "ダ", "芝": "芝", "ダ": "ダ"}.get(surface)
    distance = _number(str(run.get("distance") or "").removesuffix("m"))
    if not surface or distance is None or not distance.is_integer() or distance <= 0:
        return None
    return (venue, surface, int(distance), p["kind"], p["age"] or "",
            _tuple(p["classes"]), _tuple(p["groups"]), p["grade"] or "")


def collect(races):
    """Deduplicate by historical race and horse; conflicting repeats excluded."""
    entries, conflicts = {}, set()
    counts = Counter()
    for race in races:
        target = _date(race.get("date"))
        rid = str(race.get("race_id") or "")
        names = {str(h["horse_no"]): normalize_name(h["horse_name"])
                 for h in race.get("horses", [])}
        display = race.get("display_evidence_v1") or {}
        for ob in display.get("observations", []):
            observed = _time(ob.get("observed_at"))
            name = normalize_name(ob.get("horse_name"))
            if not target or not observed or not name or str(ob.get("race_id")) != rid or names.get(str(ob.get("horse_no"))) != name:
                continue
            for run in ob.get("past_runs", []):
                counts["seen"] += 1
                when = _date(run.get("run_date"))
                past_id = str(run.get("race_id") or "")
                index = _number(run.get("time_index"))
                finish = _number(str(run.get("finish") or "").removesuffix("着"))
                key = class_key(run)
                if (not when or when >= target or not re.fullmatch(r"20\d{10}", past_id)
                        or not key or index is None or finish is None
                        or finish <= 0 or not finish.is_integer()):
                    counts["insufficient"] += 1
                    continue
                identity = (past_id, name)
                data = (when, key, index, int(finish))
                if identity in entries and entries[identity][0] != data:
                    conflicts.add(identity)
                elif identity not in entries or observed < entries[identity][1]:
                    entries[identity] = (data, observed)
    rows = [dict(race_id=rid, horse_name=name, day=v[0][0], key=v[0][1],
                 index=v[0][2], finish=v[0][3], observed=v[1])
            for (rid,name),v in entries.items() if (rid,name) not in conflicts]
    counts["conflicts"] = len(conflicts)
    counts["unique"] = len(rows)
    return rows, dict(counts)


def references(rows, *, min_horses=MIN_HORSES, min_races=MIN_RACES):
    """Walk-forward: prior race date AND earlier observation required."""
    buckets = defaultdict(list)
    for row in rows:
        if row["finish"] <= 3:
            buckets[row["key"]].append(row)
    out = []
    for row in rows:
        prior = [r for r in buckets[row["key"]] if r["day"] < row["day"]
                 and r["observed"] < row["observed"] and r["race_id"] != row["race_id"]]
        n = len(prior)
        races = len({r["race_id"] for r in prior})
        base = median(r["index"] for r in prior) if n >= min_horses and races >= min_races else None
        out.append(dict(race_id=row["race_id"], horse_name=row["horse_name"],
                        race_date=row["day"].isoformat(), class_key=row["key"], index=row["index"],
                        reference_n=n, reference_races=races, reference_median=base,
                        index_delta=row["index"]-base if base is not None else None))
    return out


def report(races):
    rows, coverage = collect(races)
    evaluated = references(rows)
    coverage["baseline_available"] = sum(r["reference_median"] is not None for r in evaluated)
    return dict(version="class-index-reference-v1", scope="retrospective_reference_only",
                coverage=coverage, minimum_horses=MIN_HORSES, minimum_races=MIN_RACES,
                rows=evaluated)
