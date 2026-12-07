"""Frozen personal practice selections; independent of prediction and real betting."""
from __future__ import annotations

import copy
from datetime import datetime, timezone
from collections.abc import Mapping

KEY = "personal_practice_v1"


def confirm(race, submission, *, prior_result_known=False, display_snapshot=None):
    """Validate a browser selection and lock it once per race."""
    if race.get(KEY) is not None:
        raise ValueError("確定済みの予想は変更できません")
    rid = str(race.get("race_id") or "")
    if not rid or not isinstance(submission, Mapping) or submission.get("race_id") != rid:
        raise ValueError("選択したレースが一致しません")
    valid = {str(h.get("horse_no")) for h in race.get("horses", [])}
    raw = submission.get("horses")
    if not isinstance(raw, list) or not all(isinstance(n, str) for n in raw):
        raise ValueError("選択馬が不正です")
    if len(raw) > 5 or len(set(raw)) != len(raw) or not set(raw) <= valid:
        raise ValueError("選択馬は重複なしで最大5頭です")
    skipped = submission.get("skip") is True
    axis = submission.get("axis") or None
    if skipped and (raw or axis) or not skipped and not raw:
        raise ValueError("1～5頭を選ぶか、見送りを選択してください")
    if axis is not None and (not isinstance(axis, str) or axis not in raw):
        raise ValueError("軸は選択馬から指定してください")
    return {
        "schema_version": 1, "race_id": rid,
        "horses": sorted(raw, key=int), "axis": axis, "skipped": skipped,
        "confirmed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "prior_result_known": bool(prior_result_known),
        "evaluation": "retrospective_self_reported",
        "display_snapshot": copy.deepcopy(display_snapshot),
    }


def attach(event, race_id, record):
    """Preserve every frozen prediction field, including any existing result."""
    out = copy.deepcopy(dict(event))
    for race in out.get("races", []):
        if str(race.get("race_id")) != str(race_id):
            continue
        if race.get(KEY) is not None:
            raise ValueError("確定済みの予想は変更できません")
        if record.get("race_id") != str(race_id):
            raise ValueError("選択したレースが一致しません")
        race[KEY] = copy.deepcopy(record)
        return out
    raise ValueError("保存レースがありません")


def attach_review(event, race_id, review):
    from .race_result_review import KEY as RESULT_KEY, validate
    out = copy.deepcopy(dict(event))
    for race in out.get("races", []):
        if str(race.get("race_id")) == str(race_id):
            if not race.get(KEY):
                raise ValueError("先に予想を確定してください")
            race[RESULT_KEY] = validate(race, review)
            return out
    raise ValueError("保存レースがありません")
