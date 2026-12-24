"""Dashboard-only display gate; no prediction inputs or scores are changed."""
from collections.abc import Mapping
from .candidate_profile import day
from .game_ui_frames import normalize_name

KEY = "mark_refresh_v1"


def identity(view, race_id, date):
    target = day(date)
    rid = str(race_id or "")
    names = {str(h.get("no")): normalize_name(h.get("name")) for h in view}
    if (not target or not rid.isdigit() or len(rid) != 12 or not names
            or len(names) != len(view)
            or any(not n.isdigit() or not name for n, name in names.items())):
        return None
    return dict(race_id=rid, date=target.isoformat(), roster=names)


def receipt(view, race_id, date):
    """Record that the full reference acquisition returned, not that all data exists."""
    return identity(view, race_id, date)


def status(view, race_id, date, archive, *, refreshed=False):
    """Only full update or its identity-matched saved receipt unlocks marks.

    Actual coverage is evaluated again on every render. A failed lookup with
    known historical starts and no usable measurements does not unlock marks.
    New/unknown-history fields are explicitly labeled as reference-only.
    """
    from .past_clock_evidence import coverage
    expected = identity(view, race_id, date)
    packet = (archive or {}).get("display_evidence_v1", {})
    saved = packet.get(KEY) if isinstance(packet, Mapping) else None
    checked = bool(expected and (refreshed or saved == expected))
    total, counts = coverage(view)
    late = counts["past_late3f_rank"]
    corner = counts["past_corner4"]
    evidence = any(counts[k] for k in ("finish_time", "past_late3f_seconds",
                                      "past_late3f_rank", "past_initial_position", "past_corner4"))
    if not checked:
        return False, "印判定前：一括更新で過去走・適性実績を照合してください。"
    if total and not evidence:
        return False, "印判定保留：過去走の実測情報が取得できません。一括更新で再照合してください。"
    if not total:
        return True, "印判定済み（参考）：過去走の照合対象なし・未確認。"
    return True, f"印判定済み（参考）：上がり順位 {late}/{total}走・実4角 {corner}/{total}走。未取得は評価材料に追加しません。"


def stage(state, result, race_id):
    """Checkpoint explicitly refreshed evidence before the iframe can rerun.

    A Streamlit component may acknowledge its new mount while the previous
    script is still rendering. Save the reference-only receipt and observations
    in the same session event before that interruption, without touching the
    frozen predictions. A warm worker's old snapshot updater is not required
    to understand the receipt.
    """
    from .display_evidence_snapshot import KEY as evidence_key, append
    from .prediction_snapshot import _json_ready
    event = state.get("dashboard_event_snapshot")
    completed = getattr(result, "_dashboard_mark_refresh", None)
    if not isinstance(event, Mapping) or not completed:
        return False
    rid = str(race_id)
    for race in event.get("races", []):
        if str(race.get("race_id")) != rid:
            continue
        roster = [{"no": h.get("horse_no"), "name": h.get("horse_name")}
                  for h in race.get("horses", [])]
        if completed != identity(roster, rid, race.get("date")):
            return False
        packet = _json_ready(append(race, result,
                       getattr(result, "_display_evidence_observations", [])))
        packet[KEY] = completed
        if race.get(evidence_key) != packet:
            edited = dict(race, **{evidence_key: packet})
            state["dashboard_event_snapshot"] = dict(event, races=[
                edited if item is race else item for item in event["races"]])
            if state.get("dashboard_action") == "保存した予想を開く":
                state["dashboard_device_dirty"] = True
        active = state.get("_cloud_archive_open") or {}
        aid = active.get("id")
        if aid and not getattr(result, "_prediction_practice_context", None):
            pending = state.get("_cloud_archive_mark_pending") or {}
            ids = list(pending.get("races", [])) if pending.get("id") == aid else []
            state["_cloud_archive_mark_pending"] = dict(id=aid, races=list(dict.fromkeys([*ids, rid])))
        return True
    return False


def pending_cloud_races(state, ordinary_race=None):
    """Consume only checkpoints belonging to the currently open private archive."""
    pending = state.pop("_cloud_archive_mark_pending", None) or {}
    active = state.get("_cloud_archive_open") or {}
    races = pending.get("races", []) if active.get("id") and active["id"] == pending.get("id") else []
    return list(dict.fromkeys([*races, *([ordinary_race] if ordinary_race else [])]))
