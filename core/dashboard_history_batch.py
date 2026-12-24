"""Event-wide historical reference acquisition, separate from frozen predictions.

No odds, current-race results, model retraining, or purchase logic. Sequential
race-level checkpoints and per-race failures preserve completed evidence.
"""
from collections.abc import Mapping
from copy import deepcopy

KEY = "display_evidence_v1"
REPORT = "dashboard_history_batch_report"


class QuietUI:
    """Reuse the explicit history acquisition pipeline without rendering widgets."""
    def __init__(self, state):
        self.session_state = state

    def caption(self, *args, **kwargs):
        pass

    warning = success = caption


def refresh_event(event, refresh_one, *, checkpoint=None, progress=None):
    races = list(event.get("races") or [])
    ids = [str(r.get("race_id") or "") for r in races]
    if not all(ids) or len(set(ids)) != len(ids):
        raise ValueError("レースIDの欠損または重複")
    # Do not copy the entire large snapshot for each race.
    updated = dict(event)
    updated["races"] = list(races)
    report = []
    for i, race in enumerate(races):
        rid = ids[i]
        if progress:
            progress(i, len(races), race)
        try:
            evidence, summary = refresh_one(deepcopy(race))
            if not isinstance(evidence, Mapping) or str(evidence.get("race_id")) != rid:
                raise ValueError("観測レースID不一致")
            patched = dict(race)
            patched[KEY] = evidence
            updated["races"][i] = patched
            report.append(dict(race_id=rid, venue=race.get("venue"), race=race.get("race_number"),
                               status="確認済", **summary))
        except Exception as exc:
            # A bad or unreachable race must not erase other results.
            report.append(dict(race_id=rid, venue=race.get("venue"), race=race.get("race_number"),
                               status="未取得", reason=type(exc).__name__))
        if checkpoint:
            checkpoint({**updated, "races": list(updated["races"])}, list(report))
    return updated, report


def refresh_race(race, prepare, state):
    from .prediction_snapshot import restore_prediction_result, _json_ready
    from .race_class_history_ui import render
    from .past_clock_evidence import coverage
    from .display_evidence_snapshot import observe, append
    from .independent_ai_sabcd import annotate_view
    from .career_condition_records import safe_refresh
    import requests
    result = restore_prediction_result(race)
    rid = str(race["race_id"])
    date = race.get("date")
    view = prepare(result, race)
    if not view:
        raise ValueError("馬一覧未確認")
    total, before = coverage(view)
    # Keep the existing provider limits; no concurrent race-level fetching.
    shown = render(result, view, headers={"User-Agent": "Mozilla/5.0",
                   "Accept-Language": "ja,en;q=0.8"}, timeout=8,
                   update_requested=True, ui=QuietUI(state))
    mode = str(result.race_mode).lower()
    identity = repr(("career-condition-v1", rid, mode,
                    tuple((str(h.get("no")), str(h.get("name"))) for h in shown)))
    try:
        shown, cache, _ = safe_refresh(shown, rid, result.race_info or {}, mode,
                   {**{str(h["no"]):h["career_condition_records"] for h in shown if h.get("career_condition_records")}, **state.get(identity, {})}, get=requests.get, requested=True, timeout=3, budget=6)
        state[identity] = cache
    except (ValueError, TypeError, KeyError, OSError, requests.RequestException):
        pass
    pred = (result.debug_info or {}).get("independent_ai_v3")
    shown = annotate_view(shown, pred, race_id=rid)
    total, after = coverage(shown)
    observations = observe(shown, rid, date, pred)
    if not observations:
        raise ValueError("観測対象なし")
    evidence = _json_ready(append(race, result, observations))
    from .dashboard_mark_refresh import KEY as mark_key, status, receipt
    marks_ready, _ = status(shown, rid, date, race, refreshed=True)
    if marks_ready:
        evidence[mark_key] = receipt(shown, rid, date)
    return evidence, dict(past_runs=total,
                          initial=f"{after['past_initial_position']}/{total}",
                          corner4=f"{after['past_corner4']}/{total}",
                          late=f"{after['past_late3f_seconds']}/{total}",
                          late_rank=f"{after['past_late3f_rank']}/{total}",
                          new_fields=sum(max(0, after[k]-before[k]) for k in after),
                          observed_horses=len(observations))


def render_batch(st, event, prepare):
    from .prediction_snapshot import keiba_bytes, keiba_file_name
    state = st.session_state
    races = list(event.get("races") or [])
    if not races:
        return event
    with st.expander("全レースの過去走データ取得・保存", expanded=False):
        st.caption(f"読み込み中の全 {len(races)}R（中央・地方・全会場）が対象。過去走の実測・クラス・通算実績を補完します。正式予想・ランクは変更しません。")
        st.caption("当日オッズ・馬体重は取得制限と時刻が異なるため、従来のレース別更新です。未取得は空欄。")
        if st.button("全レースの過去走を一括取得", key="history_batch_all", use_container_width=True):
            bar = st.progress(0.0)
            note = st.empty()
            state[REPORT] = []
            def progress(i, n, race):
                bar.progress(i / max(n, 1))
                note.write(f"{i+1}/{n}R：{race.get('venue', '')} {race.get('race_number', '')} を照合")
            def checkpoint(updated, report):
                state["dashboard_event_snapshot"] = updated
                state[REPORT] = report
            event, report = refresh_event(event, lambda race: refresh_race(race, prepare, state),
                                           checkpoint=checkpoint, progress=progress)
            bar.progress(1.0)
            note.write("照合終了。未取得項目は下の一覧で確認してください。")
        report = state.get(REPORT) or []
        if report:
            ok = sum(row["status"] == "確認済" for row in report)
            st.caption(f"処理済 {len(report)}/{len(races)}R・観測記録 {ok}R・未取得/エラー {len(report)-ok}R。取得件数は項目ごとに異なります。")
            with st.expander("レース別取得状況", expanded=False):
                st.dataframe(report, use_container_width=True, hide_index=True)
        if (report or any((r.get(KEY) or {}).get("observations") for r in races)) and st.checkbox("補完済みファイルを準備", key="history_batch_prepare_download"):
            from .dashboard_application import cached_archive_bytes
            payload, name = cached_archive_bytes(event)
            st.download_button("補完済み全レースを.keibaで保存",
                               data=payload, file_name=name,
                               mime="application/zip", key="history_batch_download",
                               use_container_width=True)
            st.caption("更新情報は画面に保持されます。端末保存または.keibaダウンロードは必要なときに実行してください。")
    return event
