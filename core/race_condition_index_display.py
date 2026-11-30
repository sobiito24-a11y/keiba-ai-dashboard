"""Restore condition-index presentation from dated, saved past-run facts only.

This is a UI overlay. It must run after model evaluation and must not rewrite
saved indices, formal ranks, or independent SABCD.
"""
from collections.abc import Mapping
from datetime import date
from math import isfinite
import re
import unicodedata

from .condition_fit import _distance_int, _venue_key, _turn_key
from .recent_condition_facts import surface
from .course_header_turn import corrected_display_context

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

def _ground(value):
    raw = unicodedata.normalize("NFKC", str(value or "")).strip()
    known = surface(raw)
    if known:
        return known
    matched = re.fullmatch(r"(芝|ダート|ダ)\s*\d{3,4}\s*m?(?:[左右直内外・\s]*)", raw)
    return surface(matched[1]) if matched else None

def _matches(horse):
    info = _map(horse.get("race_context"))
    facts = _map(horse.get("explorer_facts"))
    saved = _map(facts.get("current_condition"))
    current = _date(_first(info, "race_date", "date", "開催日"))
    venue = _valid_venue(_first(info, "racecourse", "venue", "track", "競馬場", "開催場", "place")
                         or saved.get("venue"))
    distance = _distance_int(_first(info, "distance", "distance_label", "距離")
                             or saved.get("distance"))
    ground = _ground(_first(info, "surface", "芝ダート", "芝ダ", "track_type")
                     or saved.get("surface"))
    if not ground:
        ground = _ground(_first(info, "distance_label", "label"))
    turn = _turn_key(_first(info, "direction", "turn", "回り") or saved.get("turn"))
    missing = [label for label, value in (("開催日", current), ("開催場", venue),
                                         ("距離", distance), ("芝ダート", ground)) if not value]
    if missing:
        return [], [], "今回条件未取得：" + "・".join(missing)
    same, away = [], []
    for run in _map(horse.get("explorer_facts")).get("runs", []) or []:
        if not isinstance(run, Mapping) or run.get("label") not in ("前走", "2走前", "3走前"):
            continue
        day = _date(run.get("date"))
        index = _num(run.get("time_index"))
        past_venue = _valid_venue(run.get("venue"))
        if not day or day >= current or index is None or not past_venue:
            continue
        if _distance_int(run.get("distance")) != distance or _ground(run.get("surface")) != ground:
            continue
        past_turn = _turn_key(run.get("turn"))
        if past_venue == venue:
            if turn in ("右", "左", "直") and past_turn in ("右", "左", "直") and turn != past_turn:
                continue
            same.append((index, run["label"]))
        else:
            away.append((index, run["label"]))
    return same, away, ('条件一致あり' if same else '近3走に確認できる同条件指数なし')

def restore_display_indices(view):
    """Keep existing known metrics; fill missing values from explicit evidence."""
    changed = set()
    result = []
    for horse in view:
        h = dict(horse)
        h["race_context"] = corrected_display_context(h.get("race_context"))
        facts = _map(h.get("explorer_facts"))
        metrics = _map(facts.get("metrics")) or _map(h.get("final_metrics"))
        same, away, status = _matches(h)
        overlay = {"status": status}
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
            overlay["status"] = "復元済み"
            overlay["maximum_source"] = "dated_saved_same_course_runs"
            overlay["maximum_labels"] = [label for v, label in same if v == maximum]
        if maximum is not None and overlay.get("maximum_source") != "dated_saved_same_course_runs":
            overlay["status"] = "保存済み最高指数"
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
