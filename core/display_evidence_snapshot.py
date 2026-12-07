"""Versioned .keiba display evidence; never changes official predictions.

Frozen input-derived grades and later observations are separate. Missing
grades and classes remain null; a refresh is not a new pre-start prediction.
"""
from collections.abc import Mapping
from copy import deepcopy

KEY = "display_evidence_v1"


def freeze(race, result):
    from .independent_ai_sabcd import annotate_view
    from .sabcd_fixed_candidate import display_grade, VERSION
    from .class_index_context import display_current_class
    pred = (result.debug_info or {}).get("independent_ai_v3")
    view = [dict(no=str(h["horse_no"]), name=h["horse_name"],
                 mode=race["race_mode"]) for h in race.get("horses", [])]
    annotate_view(view, pred, race_id=race["race_id"])
    packet = pred.get("input", {}) if isinstance(pred, Mapping) else {}
    by = {str(h.get("horse_no")): h for h in packet.get("horses", [])
          if isinstance(h, Mapping)} if isinstance(packet, Mapping) else {}
    horses = []
    for h in view:
        grade = display_grade(h)
        fixed = h.get("sabcd_fixed_candidate", {}) if grade else {}
        row = by.get(h["no"], {}) if grade else {}
        horses.append(dict(horse_no=h["no"], horse_name=h["name"],
                           sabcd=grade, classification=deepcopy(fixed) if grade else None,
                           input_evidence={k: deepcopy(row.get(k)) for k in
                               ("pure", "course_index", "distance_index", "recent3_mean",
                                "valid_history_n", "class_reference_available")} if grade else None,
                           audit=deepcopy(h.get("experimental_place_audit")) if grade else None))
    current = display_current_class(dict(race_context={**(result.race_info or {}), "race_id": race["race_id"]},
                      explorer_facts={"current_condition":{"venue":race.get("venue")}}))
    return dict(schema=KEY, race_id=race["race_id"], grade_version=VERSION,
                grade_source="verified_frozen_prediction",
                model_id=pred.get("model_id") if isinstance(pred, Mapping) else None,
                model_hash=pred.get("model_hash") if isinstance(pred, Mapping) else None,
                input_hash=pred.get("input_hash") if isinstance(pred, Mapping) else None,
                generated_at=pred.get("generated_at") if isinstance(pred, Mapping) else None,
                current_class=current, horses=horses, observations=[])


def observe(view, rid, target_date, prediction, *, now=None):
    from .condition_evidence_capture import capture
    from .condition_evidence import exact_condition_status
    rows = capture(view, rid, target_date, prediction, now=now)
    by = {str(h.get("no")): h for h in view}
    for row in rows:
        horse = by[row["horse_no"]]
        status, note = exact_condition_status(horse)
        signals = row["class_comparison"].get("signals", [])
        history = row["class_comparison"].get("rows", [])
        complete = len(history) == 5 and all(
            r.get("relation") in ("同級", "上位", "下位") and r.get("finish") is not None
            for r in history)
        absent = False if complete else None
        row["same_class_good"] = True if any(s.get("label") == "同級好走あり" for s in signals) else absent
        row["higher_class_good"] = True if any(s.get("label") == "上位好走あり" for s in signals) else absent
        row["class_evidence_scope"] = "近5走・確認済み履歴のみ"
        row["exact_condition_status"] = status
        row["exact_condition_note"] = note
        row["exact_condition_good"] = (True if status == "好走実績あり" else
                                       False if status in ("未経験", "好走実績なし") else None)
    return rows


def new_observations(rows, archive):
    """Capture displayed facts on normal save as well as explicit refresh.

    Reopening an unchanged archive must not create an endless chain of
    timestamp-only observations. Ignore acquisition-time labels for matching;
    do not rewrite an existing observation or invent a prestart timestamp.
    """
    saved = archive.get(KEY, {}) if isinstance(archive, Mapping) else {}
    existing = saved.get("observations", []) if isinstance(saved, Mapping) else []
    def evidence(row):
        return {k:v for k,v in row.items() if k not in
                ("observed_at","observation_phase","post_time","prediction_generated_at")}
    def has_measurement(row):
        return bool(row.get("current_blinker") or (row.get("career") or {}).get("counts")
                    or any(any(run.get(k) is not None for k in
                               ("finish_time","past_late3f_seconds","past_late3f_rank",
                                "past_initial_position","past_corner4","past_last_position",
                                "finish_margin","past_short_note","past_going","class_label"))
                           for run in row.get("past_runs",[])))
    return [row for row in rows if has_measurement(row) and not any(
            evidence(old)==evidence(row) for old in existing if isinstance(old,Mapping)
            and str(old.get("horse_no"))==str(row.get("horse_no")))]


def append(race, result, observations):
    """Only append identity-matched observations; retain frozen grades."""
    from .game_ui_frames import normalize_name
    original = race.get(KEY)
    saved = deepcopy(original) if isinstance(original, Mapping) else freeze(race, result)
    names = {str(h["horse_no"]): normalize_name(h["horse_name"])
             for h in race.get("horses", [])}
    for row in observations or []:
        if (str(row.get("race_id")) != str(race["race_id"])
                or row.get("mode") != race["race_mode"]
                or str(row.get("horse_no")) not in names
                or normalize_name(row.get("horse_name")) != names[str(row["horse_no"])]):
            continue
        if row not in saved["observations"]:
            saved["observations"].append(deepcopy(row))
    return saved
