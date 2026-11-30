"""Restore condition-index presentation from dated, saved past-run facts only.

This is a UI overlay. It must run after model evaluation and must not rewrite
saved indices, formal ranks, or independent SABCD.
"""
from collections.abc import Mapping
from datetime import date
from math import isfinite

from .condition_fit import _distance_int, _venue_key, _turn_key
from .recent_condition_facts import surface

def _map(value):
    return value if isinstance(value, Mapping) else {}

def _num(value):
    if isinstance(value, bool):
        return None
    try:
        n = float(value)
        return n if isfinite(n) else None
    except (ValueError, TypeError, OverflowError):
        return None

def _date(value):
    try:
        return date.fromisoformat(str(value).split("T")[0].replace("/", "-"))
    except (ValueError, TypeError):
        return None

def _first(mapping, *keys):
    for key in keys:
        value = mapping.get(key)
        if value is not None and str(value).strip().lower() not in ("", "nan", "none", "未取得", "不明", "-", "—"):
            return value
    return None

def _valid_venue(value):
    return _venue_key(value) if value and str(value) not in ("未取得", "不明", "-", "—") else ""

def _matches(horse):
    info = _map(horse.get("race_context"))
    current = _date(_first(info, "race_date", "date", "開催日"))
    venue = _valid_venue(_first(info, "racecourse", "venue", "track", "競馬場"))
    distance = _distance_int(_first(info, "distance", "distance_label", "距離"))
    ground = surface(_first(info, "surface", "芝ダート", "芝ダ", "track_type"))
    turn = _turn_key(_first(info, "direction", "turn"))
    if not all((current, venue, distance, ground)):
        return [], []
    same, away = [], []
    for run in _map(horse.get("explorer_facts")).get("runs", []) or []:
        if not isinstance(run, Mapping) or run.get("label") not in ("前走", "2走前", "3走前"):
            continue
        day = _date(run.get("date"))
        index = _num(run.get("time_index"))
        past_venue = _valid_venue(run.get("venue"))
        if not day or day >= current or index is None or not past_venue:
            continue
        if _distance_int(run.get("distance")) != distance or surface(run.get("surface")) != ground:
            continue
        past_turn = _turn_key(run.get("turn"))
        if past_venue == venue:
            if turn in ("右", "左", "直") and past_turn in ("右", "左", "直") and turn != past_turn:
                continue
            same.append((index, run["label"]))
        else:
            away.append((index, run["label"]))
    return same, away

def restore_display_indices(view):
    """Keep existing known metrics; fill missing values from explicit evidence."""
    changed = set()
    result = []
    for horse in view:
        h = dict(horse)
        facts = _map(h.get("explorer_facts"))
        metrics = _map(facts.get("metrics")) or _map(h.get("final_metrics"))
        same, away = _matches(h)
        overlay = {}
        for key, matches in (("star", same), ("away", away)):
            cell = dict(_map(h.get(key)))
            old = _num(cell.get("value"))
            if old is None and matches:
                cell = dict(value=max(v for v, _ in matches), rank=None)
                changed.add(key)
            overlay[key] = cell
        maximum = _num(metrics.get("maximum"))
        if maximum is None and same:
            maximum = max(v for v, _ in same)
            overlay["maximum_source"] = "dated_saved_same_course_runs"
            overlay["maximum_labels"] = [label for v, label in same if v == maximum]
        overlay["maximum"] = maximum
        h["condition_index_display"] = overlay
        result.append(h)
    for key in changed:
        values = [_num(h["condition_index_display"][key].get("value")) for h in result]
        for h, value in zip(result, values):
            h["condition_index_display"][key]["rank"] = (
                1 + sum(v is not None and v > value for v in values) if value is not None else None)
    return result

def condition_cell(horse, key):
    overlay = _map(horse.get("condition_index_display"))
    return _map(overlay.get(key)) if key in overlay else _map(horse.get(key))

def display_facts(horse):
    facts = _map(horse.get("explorer_facts"))
    overlay = _map(horse.get("condition_index_display"))
    if overlay.get("maximum_source") != "dated_saved_same_course_runs":
        return facts
    labels = set(overlay.get("maximum_labels") or [])
    maximum = overlay.get("maximum")
    return dict(facts, runs=[
        dict(run, is_maximum=run.get("label") in labels and _num(run.get("time_index")) == maximum)
        if isinstance(run, Mapping) else run for run in facts.get("runs", []) or []])
