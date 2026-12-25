from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping
from typing import Any

import streamlit as st

from .dashboard_batch import BatchPredictionError, UploadedSource, predict_uploaded_sources
from .models import PredictionResult
from .prediction_snapshot import (
    KeibaSnapshotError,
    keiba_bytes,
    keiba_file_name,
    load_keiba,
    restore_prediction_result,
    subset_event_snapshot,
    update_user_selection,
)


RESUME_RELEASE = "2026.12.25-dashboard-ver17-30"
RenderMobileResult = Callable[[PredictionResult], None]


DASHBOARD_CSS = """
<style>
  .block-container {max-width: 1180px; padding-top: 1rem; padding-bottom: 3rem;}
  .ka-dashboard-intro {color:#475467; margin-top:-.35rem; margin-bottom:1rem;}
  [data-testid="stCaptionContainer"] p {font-size:.89rem; line-height:1.5;}
  [data-testid="stExpander"] summary {font-size:.94rem; color:#263453;}
  .ka-snapshot-note {padding:.65rem .8rem; border-radius:8px; background:#f0fdf4;
    border:1px solid #bbf7d0; color:#166534; margin:.5rem 0 1rem;}
  [class*="st-key-dashboard_race_picker_"] {width:100%!important;}
  [class*="st-key-dashboard_race_picker_"] [role="radiogroup"] {
    width:100%;display:grid; grid-template-columns:repeat(12,minmax(0,1fr)); gap:5px;
  }
  [class*="st-key-dashboard_race_picker_"] [role="radiogroup"] label {
    margin:0; padding:5px 4px; min-width:0; min-height:36px;
    border:1px solid #d6dce6; border-radius:6px; background:#fff;
    justify-content:center; align-items:center; gap:3px;
  }
  [class*="st-key-dashboard_race_picker_"] [role="radiogroup"] label:has(input:checked) {
    background:#262a63; color:#fff; border-color:#262a63;
  }
  [class*="st-key-dashboard_race_picker_"] [role="radiogroup"] label:has(input:checked) p {color:#fff;}
  [class*="st-key-dashboard_race_picker_"] [role="radiogroup"] label p {font-size:13px; white-space:nowrap;}
  .dashboard-native-race-banner .compact-race-banner {display:flex;flex-direction:column;gap:4px;
    background:linear-gradient(110deg,#262a63,#522044);color:#fff;padding:17px 18px;border-radius:10px;}
  .dashboard-native-race-banner .compact-banner-title {display:flex;flex-wrap:wrap;align-items:baseline;gap:6px 15px;}
  .dashboard-native-race-banner .compact-race-banner strong {font-size:23px;font-weight:800;line-height:1.35;color:#fff;}
  .dashboard-native-race-banner .compact-banner-distance {font-size:18px;font-weight:750;color:#fff;white-space:nowrap;}
  .dashboard-native-race-banner .compact-banner-meta {display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center;margin-top:3px;}
  .dashboard-native-race-banner .compact-banner-meta small {display:inline-flex;gap:6px;align-items:baseline;
    border:1px solid #ffffff38;background:#ffffff14;border-radius:5px;padding:3px 8px;font-size:13px;white-space:nowrap;}
  .dashboard-native-race-banner .compact-banner-meta small span {color:#e0e3f1;}
  .dashboard-native-race-banner .compact-banner-meta small b {color:#fff;font-weight:700;}
  @media(max-width:700px) {
    .dashboard-native-race-banner .compact-race-banner {padding:13px 14px;}
    .dashboard-native-race-banner .compact-race-banner strong {font-size:20px;}
    .dashboard-native-race-banner .compact-banner-title {gap:2px 10px;}
    .dashboard-native-race-banner .compact-banner-distance {font-size:14px;}
    .dashboard-native-race-banner .compact-banner-meta {gap:4px 5px;}
    .dashboard-native-race-banner .compact-banner-meta small {font-size:11px;padding:3px 5px;gap:4px;}
  }
  @media(min-width:1000px) {
    .dashboard-native-race-banner .compact-race-banner strong {font-size:clamp(24px,1.7vw,30px);}
    .dashboard-native-race-banner .compact-banner-distance {font-size:clamp(18px,1.25vw,23px);}
    .dashboard-native-race-banner .compact-banner-meta small {font-size:clamp(14px,1.05vw,18px);padding:5px 10px;}
  }
  .st-key-race_update_actions [data-testid="stHorizontalBlock"] {
    display:flex!important; flex-wrap:nowrap!important; gap:.5rem!important;
  }
  .st-key-race_update_actions [data-testid="stColumn"] {
    flex:1 1 0!important; min-width:0!important; width:auto!important;
  }
  .st-key-race_update_actions button {
    min-height:42px!important; white-space:nowrap; font-weight:650;
  }
  .st-key-race_update_actions button[kind="primary"] {
    background:#262a63; color:#fff!important; border-color:#262a63;
  }
  .st-key-race_update_actions button[kind="primary"] p {color:#fff!important;}
  @media (min-width:1000px) {
    [data-testid="stMain"] .block-container {max-width:min(96vw,1760px)!important;
      padding-inline:clamp(12px,1vw,24px)!important;}
    [data-testid="stCaptionContainer"] p {font-size:clamp(13px,.95vw,16px)!important;line-height:1.55;}
    [data-testid="stExpander"] summary p {font-size:clamp(14px,1vw,16px)!important;}
    .st-key-race_update_actions button p {font-size:clamp(15px,1.04vw,18px)!important;font-weight:650;}
    .st-key-race_update_actions button {min-height:46px!important;}
    [class*="st-key-dashboard_race_picker_"] [role="radiogroup"] label p {font-size:15px;}
  }
  @media (max-width: 900px) {
    [class*="st-key-dashboard_race_picker_"] [role="radiogroup"] {grid-template-columns:repeat(6,minmax(0,1fr));}
  }
  @media (max-width: 640px) {
    [class*="st-key-dashboard_race_picker_"] [role="radiogroup"] {grid-template-columns:repeat(4,minmax(0,1fr)); gap:4px;}
    [class*="st-key-dashboard_race_picker_"] [role="radiogroup"] label {min-height:38px;}

    .block-container {padding-left:.7rem; padding-right:.7rem;}
    button[kind="secondary"], button[kind="primary"] {min-height:2.7rem;}
  }
</style>
"""


def render_dashboard(render_mobile_result: RenderMobileResult, *, prepare_history_view=None) -> None:
    st.markdown(DASHBOARD_CSS, unsafe_allow_html=True)
    _init_state()
    st.title("Keiba AI Dashboard")
    st.caption("画面更新版 "+RESUME_RELEASE+" ｜ 端末復元対応")
    st.caption("レース情報の一括更新と全頭比較。")
    st.markdown(
        '<div class="ka-dashboard-intro">Mobileと同じ予想を全レース一括作成し、開催単位で保存・復元します。</div>',
        unsafe_allow_html=True,
    )

    from .dashboard_cloud_archive import MODE as CLOUD_MODE
    from . import dashboard_cloud_archive_ui as cloud_ui
    action = st.radio(
        "操作",
        ("新規一括予想", "保存した予想を開く", CLOUD_MODE),
        horizontal=True,
        index=(2 if st.query_params.get("ka_cloud")=="1" else
               1 if st.query_params.get("ka_resume")=="1" else 0),
        label_visibility="collapsed",
        key="dashboard_action",
    )
    cloud_store = None
    if action != CLOUD_MODE:
        cloud_ui.forget_private(st.session_state)
        _init_state()
        if "ka_cloud" in st.query_params:
            del st.query_params["ka_cloud"]
    if action == CLOUD_MODE:
        if st.query_params.get("ka_cloud")!="1":
            st.query_params["ka_cloud"]="1"
        cloud_store = cloud_ui.render(st, _load_saved_payload)
        if cloud_store is None:
            return
    elif action == "新規一括予想":
        if "ka_resume" in st.query_params:
            del st.query_params["ka_resume"]
        st.session_state.pop("research_loaded",None)
        _render_new_prediction()
    else:
        if st.query_params.get("ka_resume")!="1":
            st.query_params["ka_resume"]="1"
        _render_saved_prediction_open()

    event = st.session_state.get("dashboard_event_snapshot")
    if isinstance(event, Mapping) and event.get("races"):
        st.divider()
        original_event = event
        if prepare_history_view is not None:
            from .dashboard_history_batch import render_batch
            event = render_batch(st, event, prepare_history_view)
        st.session_state.pop("_cloud_archive_refresh_race",None)
        changed = _render_event(event, render_mobile_result)
        if cloud_store is not None:
            rid=st.session_state.pop("_cloud_archive_refresh_race",None)
            from .dashboard_mark_refresh import pending_cloud_races
            for pending_rid in pending_cloud_races(st.session_state, rid if changed else None):
                cloud_ui.save_refresh(st,cloud_store,pending_rid,st.session_state.get("dashboard_event_snapshot"))
        practice_rerun = st.session_state.pop("practice_rerun", False)
        if action == "保存した予想を開く" and (changed or st.session_state.dashboard_event_snapshot is not original_event):
            # Browsing and enrichment update the in-memory archive only.
            # A full-device export is an explicit action, never a rerun trigger.
            st.session_state["dashboard_device_dirty"] = True
        if practice_rerun:
            st.rerun()


def _init_state() -> None:
    st.session_state.setdefault("dashboard_event_snapshot", None)
    st.session_state.setdefault("dashboard_batch_report", None)
    st.session_state.setdefault("dashboard_selected_race_id", "")
    st.session_state.setdefault("dashboard_rendered_race_id", "")
    st.session_state.setdefault("dashboard_loaded_signature", "")


def _render_new_prediction() -> None:
    st.subheader("新規一括予想")
    st.caption(
        "JRA/NARのHTMLを複数選択、または収集ZIPを複数投入できます。"
        "ファイル名ではなくcanonical・race_id・HTML内容で自動分類します。"
    )
    uploads = st.file_uploader(
        "HTML / ZIPを投入",
        type=["html", "htm", "zip"],
        accept_multiple_files=True,
        key="dashboard_batch_uploads",
    )
    if not st.button(
        "一括予想データ作成",
        type="primary",
        use_container_width=True,
        disabled=not uploads,
    ):
        _render_last_batch_report()
        return
    progress = st.progress(0)
    status = st.empty()

    def on_progress(current: int, total: int, label: str) -> None:
        progress.progress(current / max(1, total))
        status.write(f"{current}/{total}R 予想中：{label}")

    try:
        sources = [UploadedSource(item.name, item.getvalue()) for item in uploads or []]
        with st.spinner("Mobile予想をレース単位で実行しています…"):
            report = predict_uploaded_sources(
                sources,
                prediction_logic_version="market",
                progress=on_progress,
            )
    except BatchPredictionError as exc:
        progress.empty()
        status.empty()
        st.error(str(exc))
        return
    progress.progress(1.0)
    status.write("一括予想データ作成が完了しました。")
    st.session_state.pop('dashboard_history_batch_report', None)
    st.session_state.pop('_nar_hybrid_graph_cache', None)
    st.session_state.pop('_compact_lineup_document_195', None)
    from .unified_ai_score import freeze_event
    from .axis_model.display import freeze_new
    st.session_state.dashboard_event_snapshot = freeze_new(freeze_event(report.event_snapshot, origin="new_prediction"))
    st.session_state.dashboard_batch_report = report
    st.session_state.dashboard_selected_race_id = ""
    st.session_state.dashboard_rendered_race_id = ""
    st.success(f"{report.predicted_race_count}RのPrediction Snapshotを作成しました。")
    _render_last_batch_report()


def _render_last_batch_report() -> None:
    report = st.session_state.get("dashboard_batch_report")
    if report is None:
        return
    st.caption(
        f"入力 {report.input_file_count}件 / HTML {report.html_file_count}件 / "
        f"認識 {report.recognized_file_count}件 / 予想 {report.predicted_race_count}R / "
        f"スキップ {report.skipped_race_count}R"
    )
    trial_ready = sum((r.get("five_way_prestart_v1") or {}).get("status") == "ready"
                      for r in (getattr(report, "event_snapshot", None) or {}).get("races", []))
    st.caption(f"5方式発走前生成：{trial_ready}/{report.predicted_race_count}R（.keibaに保存されます。未確認は集計対象外）")
    win_ready = sum((r.get("win_evidence_shadow_v1") or {}).get("status") == "ready"
                    for r in report.event_snapshot.get("races", []))
    st.caption(f"勝率・3着内率7方式（研究）：{win_ready}/{report.predicted_race_count}R発走前生成。.keiba保存対象・現行勝率は変更しません。")
    if report.skipped_race_count:
        st.warning(
            f"{report.skipped_race_count}Rは予想作成できませんでした。"
            "下の詳細で不足HTMLまたは予想失敗理由を確認してください。"
        )
    if report.warnings or report.errors:
        with st.expander("分類・予想の詳細", expanded=bool(report.errors)):
            for message in report.warnings:
                st.warning(message)
            for message in report.errors:
                st.error(message)


def _queue_updated_resume(event):
    from .dashboard_browser_resume import updated_archive
    state = st.session_state
    if state.get("dashboard_resume_disabled") or not state.get("dashboard_loaded_signature"):
        return False
    if (state.get("research_loaded") or {}).get("reports"):
        state["dashboard_resume_note"] = "研究付きZIPは元ファイルを端末に保持します。更新分は.keibaで保存してください。"
        return False
    try:
        entry = updated_archive(event)
    except (ValueError, TypeError, KeyError, OSError):
        state["dashboard_resume_note"] = "更新済み端末保存に失敗しました。.keibaを保存してください。"
        return False
    if entry is None:
        state["dashboard_resume_note"] = "更新済みファイルが20MBを超えています。.keibaを保存してください。"
        return False
    if entry["signature"] == state.get("dashboard_resume_sent"):
        return False
    state["dashboard_resume_pending"] = entry
    state["dashboard_device_dirty"] = False
    state.pop("dashboard_resume_note", None)
    return True


def _attach_validated_upload(payload, state):
    """Support a worker retaining the pre-fast-load research module.

    Select the API before calling it; never swallow TypeError raised inside
    the new loader or bypass manifest/hash/schema validation.
    """
    from inspect import signature
    from .research_bundle import attach_upload
    if "event_loader" in signature(attach_upload).parameters:
        return attach_upload(payload, state, event_loader=load_keiba)
    original, _ = attach_upload(payload, state)
    event = load_keiba(original)
    context = state.get("research_loaded")
    if isinstance(context, dict):
        context.update(event=event, upload_raw=payload, event_loader=load_keiba)
    return original, event


def _load_saved_payload(name, payload, *, from_browser=False):
    signature = f"{name}:{len(payload)}:{hashlib.sha256(payload).hexdigest()}"
    if (st.session_state.dashboard_loaded_signature == signature and st.session_state.get("research_loaded")
            and st.session_state.get("dashboard_event_snapshot") is not None):
        return signature
    try:
        # Keep the full snapshot validation, including the manifest and race schema.
        with st.spinner("保存済み予想を読み込み中…"):
            # Strict manifest/hash/schema validation happens once inside the
            # research loader, including when the input is a research ZIP.
            original, event = _attach_validated_upload(payload, st.session_state)
    except (KeibaSnapshotError, ValueError, TypeError) as exc:
        st.session_state.pop("research_loaded",None)
        st.session_state.dashboard_event_snapshot=None
        st.session_state.dashboard_loaded_signature=""
        st.error(str(exc))
        return None
    st.session_state.pop('dashboard_history_batch_report', None)
    st.session_state.pop('_nar_hybrid_graph_cache', None)
    st.session_state.pop('_compact_lineup_document_195', None)
    for key in ("dashboard_resume_pending", "dashboard_resume_note", "dashboard_resume_disabled", "dashboard_resume_updated"):
        st.session_state.pop(key, None)
    st.session_state.pop("_cloud_archive_mark_pending", None)
    st.session_state.dashboard_event_snapshot = event
    st.session_state.dashboard_batch_report = None
    st.session_state.dashboard_selected_race_id = ""
    st.session_state.dashboard_rendered_race_id = ""
    st.session_state.dashboard_loaded_signature = signature
    st.session_state.dashboard_loaded_filename = str(name)
    st.session_state["dashboard_device_dirty"] = False
    from .dashboard_browser_resume import race_navigation_state
    # Restore only a race that exists in the newly validated archive.
    st.session_state.update(race_navigation_state(event["races"],st.query_params.get("ka_race","")))
    st.success(f"{'端末保存から読み込み' if from_browser else '読み込み'}：保存時点の正式予想 {len(event['races'])}R（正式予想の再計算なし）。")
    return signature


def _render_saved_prediction_open() -> None:
    from .dashboard_browser_resume import browser_resume, encode_archive, decode_archive
    st.subheader("保存した予想を開く")
    st.caption(".keiba内のPrediction Snapshotを直接表示します。HTML再解析・予想再計算は行いません。")
    st.caption("読み込みはボタンを押したときだけ。更新済み情報は画面内に保持し、必要なときに端末保存（20MBまで）できます。")
    uploaded = st.file_uploader(
        "予想データ（.keiba／研究データ付きZIP）",
        accept_multiple_files=False,
        key="dashboard_saved_prediction",
    )
    state=st.session_state
    save=None
    load_clicked = st.button("選択したファイルを読み込む", key="dashboard_open_selected", disabled=uploaded is None, use_container_width=True)
    if uploaded is not None and load_clicked:
        state["dashboard_resume_attempted"]=True
        if not (is_keiba_filename(uploaded.name) or uploaded.name.lower().endswith(".zip")):
            st.error(".keibaまたは研究データ付きZIPを選択してください。")
        else:
            payload=uploaded.getvalue()
            _load_saved_payload(uploaded.name,payload)
    elif not state.get("dashboard_loaded_signature"):
        state.pop("research_loaded",None)
        state.dashboard_event_snapshot=None
    # File selection and browser initialization do not parse a prediction.
    # The browser offers a separate explicit restore button.
    if state.get("dashboard_loaded_signature"):
        st.caption("閲覧優先：端末へのファイル転送は保存ボタンを押したときだけ行います。")
        if st.button("現在の予想データを端末に保存", key="dashboard_save_device_explicit", use_container_width=True):
            state.pop("dashboard_resume_disabled", None)
            loaded = state.get("research_loaded") or {}
            if loaded.get("original") and (not state.get("dashboard_device_dirty") or loaded.get("reports")):
                # Preserve the uploaded research bundle as-is if present; do
                # not silently discard reports or transfer on ordinary open.
                raw = loaded.get("upload_raw") or loaded["original"]
                save = encode_archive(state.get("dashboard_loaded_filename") or "prediction.keiba", raw, state["dashboard_loaded_signature"])
                if save is None:
                    st.info("20MBを超えるため端末保存できません。.keibaをダウンロードしてください。")
                elif state.get("dashboard_device_dirty") and loaded.get("reports"):
                    st.info("研究ZIPは元のファイルを保存します。更新分は別途.keibaをダウンロードしてください。")
            else:
                _queue_updated_resume(state.get("dashboard_event_snapshot"))
    pending = state.get("dashboard_resume_pending")
    if pending and not state.get("dashboard_resume_disabled"):
        save = pending
    if state.get("dashboard_resume_note"):
        st.caption(state["dashboard_resume_note"])
    message=browser_resume(save=save, manual_restore=True)
    if state.get("dashboard_loaded_signature"):
        st.caption("読み込み済み："+str(state.get("dashboard_loaded_filename") or "名前未確認"))
    if isinstance(message,dict) and message.get("id") and message["id"]!=state.get("dashboard_resume_message"):
        state["dashboard_resume_message"]=message["id"]
        kind=message.get("kind")
        if kind in ("saved","failed"):
            signature = message.get("signature")
            current_pending = state.get("dashboard_resume_pending") or {}
            if signature and signature == current_pending.get("signature"):
                state.pop("dashboard_resume_pending", None)
                state["dashboard_resume_updated"] = True
                if kind == "saved":
                    state["dashboard_resume_sent"] = signature
                    state.pop("dashboard_resume_note", None)
                else:
                    state["dashboard_device_dirty"] = True
                    state["dashboard_resume_note"] = "更新済み端末保存に失敗しました。.keibaを保存してください。"
            elif signature and signature == state.get("dashboard_loaded_signature"):
                state["dashboard_resume_sent"] = signature
                if kind == "failed":
                    st.warning("端末保存に失敗しました。通常のファイル読み込みは利用できます。")
        elif kind=="cleared":
            state["dashboard_resume_attempted"]=True
            state["dashboard_resume_disabled"]=True
            state.pop("dashboard_resume_pending", None)
            state["dashboard_resume_sent"]=state.get("dashboard_loaded_signature")
        elif kind=="restore" and message.get("manual") is True and not load_clicked:
            state["dashboard_resume_attempted"]=True
            restored=decode_archive(message)
            if restored:
                signature=_load_saved_payload(*restored,from_browser=True)
                if signature:
                    state["dashboard_resume_sent"]=signature
                    # Retire the component value carrying the large restore packet.
                    state["dashboard_resume_generation"] = state.get("dashboard_resume_generation", 0) + 1
            else:
                st.warning("端末保存の予想データを復元できませんでした。ファイルを選択してください。")


def is_keiba_filename(filename: Any) -> bool:
    """Validate after selection so iOS is not blocked by an accept filter."""

    return str(filename or "").strip().lower().endswith(".keiba")


def _render_event(event: Mapping[str, Any], render_mobile_result: RenderMobileResult) -> None:
    races = list(event.get("races") or [])
    selected = _render_race_navigation(races)
    if not selected:
        return
    race_id = str(selected.get("race_id") or "")
    race_opened = st.session_state.dashboard_rendered_race_id != race_id
    if race_opened:
        _clear_mobile_selection_widgets()
        st.session_state.dashboard_rendered_race_id = race_id
    result = restore_prediction_result(selected)
    result._dashboard_race_opened = race_opened
    from .saved_prediction_prices import restore_prediction_prices
    restore_prediction_prices(result, selected)
    # Frozen after-race evidence is strictly separate from prediction_result.
    from .race_result_review import KEY as postrace_key, validate as validate_postrace
    from .prediction_practice import KEY as practice_key, confirm, attach, attach_review
    from .dashboard_cloud_archive import MODE as CLOUD_MODE
    saved_mode = st.session_state.get("dashboard_action") in ("保存した予想を開く",CLOUD_MODE)
    practice = saved_mode and st.checkbox(
        "予想検証モード（最大5頭・結果は確定後）", key="dashboard_practice_mode")
    record = selected.get(practice_key)
    prior_result_known = False
    practice_changed = False
    saved_review = selected.get(postrace_key)
    if practice:
        st.caption("過去レースの仮想検証です。発走後に取得した情報や記憶の影響は除外できないため、事前予想とは区別します。")
        if not record:
            prior_result_known = st.checkbox(
                "このレースの結果を既に知っている", key="practice_known_"+race_id)
            prior_result_known = prior_result_known or bool(st.session_state.get("practice_exposed_"+race_id))
            if prior_result_known:
                st.caption("結果既知として記録します。結果を知らずに選んだ集計とは分けられます。")
        else:
            st.success("予想確定済み：" + ("見送り" if record.get("skipped") else "・".join(record.get("horses", []))+"番"))
        result._prediction_practice_context = {"record": record}
    if saved_review is not None and (not practice or record):
        try:
            result._postrace_review = validate_postrace(selected, saved_review)
            if not practice:
                st.session_state["practice_exposed_"+race_id] = True
        except (ValueError, TypeError, KeyError) as exc:
            st.warning("保存済みの結果照合データが不正です。予想はそのまま閲覧できます: " + str(exc))
    if saved_mode and (not practice or record):
        if practice and not record.get("skipped") and st.button(
                "確定着順・払戻を取得", key="practice_result_"+race_id, use_container_width=True):
            from .practice_result_fetch import fetch_review
            try:
                with st.spinner("確定結果と払戻を照合中…"):
                    overlay = fetch_review(selected)
                event = attach_review(event, race_id, overlay)
                selected = next(r for r in event["races"] if str(r["race_id"]) == race_id)
                result._postrace_review = overlay
                practice_changed = True
                st.success(f"照合済み：着順 {len(overlay['runners'])}頭・払戻 {len(overlay['payouts'])}件")
                missing = {"win", "place", "quinella", "wide", "exacta", "trio", "trifecta"} - {p["bet_type"] for p in overlay["payouts"]}
                if missing:
                    st.warning("一部の式別の払戻は未取得です。未取得は0円として集計しません。CSV取込で補完できます。")
            except (ValueError, TypeError, KeyError, OSError) as exc:
                st.warning("確定結果を取得できませんでした。既存のCSV取込も利用できます："+str(exc)[:200])
        imported = _render_postrace_import(event, selected, result)
        if imported:
            if practice and imported != selected.get(postrace_key):
                event = attach_review(event, race_id, imported)
                selected = next(r for r in event["races"] if str(r["race_id"]) == race_id)
                practice_changed = True
            elif not practice:
                st.session_state["practice_exposed_"+race_id] = True
    st.session_state.prediction_result = result
    save_area = st.container()
    st.markdown(
        '<div class="ka-snapshot-note">保存済み正式予想を表示中。正式予想は再計算しません。当日の好材料・不安材料が未保存の場合のみ、保存材料から参考判定を補います。</div>',
        unsafe_allow_html=True,
    )
    # Freeze one score for every runner; no new marks, axis or tickets.
    if not practice:
        from .unified_ai_score import freeze_event, current_display_packet
        event = freeze_event(event, race_id=race_id)
        selected = next(r for r in event["races"] if str(r["race_id"]) == race_id)
        result._unified_score_display = current_display_packet(selected)
        from .axis_model.display import for_display
        result._axis_layer_display = for_display(selected, event)
    # Make the latest frozen/selected event available to the renderer's
    # before-iframe reference checkpoint. Only the reference packet changes.
    st.session_state.dashboard_event_snapshot = event
    render_mobile_result(result)
    staged = st.session_state.dashboard_event_snapshot
    if not practice:
        import json
        from .unified_ai_score import KEY as score_key
        from .unified_race_decision import KEY as decision_key
        from .unified_marks_archive import KEY as unified_key, TRIAL_KEY, PARTNER_KEY, BASELINE_KEY
        from .primary_mark_review import KEY as review_key
        with st.expander("保存記録（研究用JSON）", expanded=False):
            log = {k: selected[k] for k in (score_key, decision_key, unified_key, TRIAL_KEY, PARTNER_KEY, BASELINE_KEY, review_key)
                   if k in selected}
            st.download_button("AI点・旧予想の保存記録", json.dumps(log, ensure_ascii=False, indent=2),
                file_name=race_id+"_prediction_record.json", mime="application/json",
                key="unified_score_log_"+race_id)

    # Do not rebuild a loaded historical snapshot on ordinary display. Only
    # the explicit Mobile user-selection action is allowed to update it.
    before_selection = (
        ((selected.get("mobile_snapshot") or {}).get("market_compare") or {}).get("user_selection")
        or {}
    )
    after_selection = (
        ((getattr(result, "debug_info", {}) or {}).get("market_compare") or {}).get("user_selection")
        or {}
    )
    updated = (
        update_user_selection(staged, race_id, after_selection)
        if dict(after_selection) != dict(before_selection)
        else staged
    )
    if practice and not record:
        message = getattr(result, "_practice_submission", None)
        if isinstance(message, dict) and message.get("practice") is not None:
            try:
                frozen = confirm(selected, message["practice"], prior_result_known=prior_result_known,
                                 display_snapshot=getattr(result, "_practice_display", None))
                updated = attach(updated, race_id, frozen)
                practice_changed = True
                st.session_state["practice_rerun"] = True
            except (ValueError, TypeError, KeyError) as exc:
                st.error("予想確定できません："+str(exc))
    from .prediction_snapshot import update_material_reference
    updated = update_material_reference(updated, race_id, result)
    selected = next((r for r in updated.get("races", []) if str(r.get("race_id")) == race_id), selected)
    st.session_state.dashboard_event_snapshot = updated
    if (st.session_state.get("dashboard_action")==CLOUD_MODE and not practice
            and getattr(result,"_dashboard_cloud_refresh_requested",False)):
        st.session_state["_cloud_archive_refresh_race"]=race_id
    with save_area:
        with st.expander("予想データ保存", expanded=False):
            _render_save_buttons(updated, selected)
    if practice:
        st.caption("全レースの予想が終わったら「予想データ保存」→「全会場まとめて保存」で.keibaを出力し、ChatGPTに添付してください。")
    return bool(practice_changed or updated is not event or getattr(result, "_reference_archive_changed", False))


def _render_postrace_import(event, selected, result) -> None:
    """Optional CSV import; source predictions and visible pre-race data are frozen."""
    from .race_result_review import (
        KEY, validate, export_copy, parse_results_csv, parse_payouts_csv,
        template_results, template_payouts,
    )
    rid = str(selected.get("race_id") or "")
    if not rid:
        return
    with st.expander("結果・払戻の取り込み（元の予想は変更しません）", expanded=False):
        st.caption("確定結果が記録された.keibaなら、下の振り返りが自動で追加されます。"
                   "CSVで結果と馬券種別の払戻を追加した場合は、結果付き.keibaコピーを保存できます。"
                   "発走前オッズには上書きしません。")
        if selected.get(KEY):
            st.info("このレースには結果・払戻データが保存されています。")
        c1, c2 = st.columns(2)
        c1.download_button(
            "着順・最終単勝 CSVひな型", template_results(selected),
            file_name=rid+"_results_template.csv", mime="text/csv",
            key="postrace_results_template_"+rid,
        )
        c2.download_button(
            "馬券種別の払戻 CSVひな型", template_payouts(),
            file_name=rid+"_payouts_template.csv", mime="text/csv",
            key="postrace_payouts_template_"+rid,
        )
        result_file = st.file_uploader(
            "馬別：実着順・最終単勝・実4角（CSV）",
            type=["csv"], key="postrace_results_csv_"+rid,
        )
        payout_file = st.file_uploader(
            "払戻：式別・的中組合せ・払戻金（CSV／任意）",
            type=["csv"], key="postrace_payouts_csv_"+rid,
        )
        if result_file is None and payout_file is None:
            return
        source = st.text_input(
            "結果・払戻を確認した情報源",
            placeholder="例：JRA公式、地方競馬情報サイト",
            key="postrace_result_source_"+rid,
        )
        try:
            runners = parse_results_csv(result_file.getvalue()) if result_file is not None else []
            payouts = parse_payouts_csv(payout_file.getvalue()) if payout_file is not None else []
            overlay = validate(selected, dict(
                schema_version=1, race_id=rid, mode=selected["race_mode"],
                source=source, runners=runners, payouts=payouts,
            ))
        except (ValueError, TypeError, KeyError, UnicodeError) as exc:
            st.info("まだ反映していません：" + str(exc))
            return
        st.success(f"照合済み：馬別 {len(overlay['runners'])}頭、払戻 {len(overlay['payouts'])}件。"
                   "下の折りたたみ「レース振り返り」で表示できます。")
        result._postrace_review = overlay
        try:
            copied = export_copy(keiba_bytes(event), rid, overlay)
        except (KeibaSnapshotError, ValueError, TypeError, KeyError) as exc:
            st.error("結果付きコピーを作成できません: " + str(exc))
            return
        st.download_button(
            "結果・払戻付き.keibaコピーを保存", copied,
            file_name=rid+"_with_results.keiba", mime="application/zip",
            key="postrace_export_"+rid,
            use_container_width=True,
        )
        return overlay


def _render_race_navigation(races: list[Mapping[str, Any]]) -> dict[str, Any] | None:
    st.subheader("開催・レース選択")
    dates = sorted({str(item.get("date") or "日付不明") for item in races})
    race_date = st.selectbox("開催日", dates, key="dashboard_date")
    date_races = [item for item in races if str(item.get("date") or "日付不明") == race_date]

    modes = sorted({str(item.get("race_mode") or "") for item in date_races})
    mode_labels = {"jra": "JRA", "nar": "NAR"}
    mode = st.radio(
        "区分",
        modes,
        horizontal=True,
        format_func=lambda value: mode_labels.get(value, value.upper()),
        key=f"dashboard_race_mode_{race_date}",
    )
    mode_races = [item for item in date_races if str(item.get("race_mode") or "") == mode]

    venues = list(dict.fromkeys(str(item.get("venue") or "会場不明") for item in mode_races))
    venue = st.radio(
        "会場",
        venues,
        horizontal=True,
        key=f"dashboard_venue_{race_date}_{mode}",
    )
    venue_races = [item for item in mode_races if str(item.get("venue") or "会場不明") == venue]
    venue_races.sort(key=_race_number_key)

    valid_ids = {str(item.get("race_id") or "") for item in venue_races}
    current = st.session_state.dashboard_selected_race_id
    if current not in valid_ids:
        current = str(venue_races[0].get("race_id") or "") if venue_races else ""
        st.session_state.dashboard_selected_race_id = current
    if not current:
        st.info("選択できるレースがありません。")
        return None
    # A single horizontal radio group preserves numerical order on narrow
    # viewports (Streamlit columns stack vertically on phones).
    labels = {str(r.get("race_id") or ""):str(r.get("race_number") or f"{i+1}R")
              for i,r in enumerate(venue_races) if r.get("race_id")}
    ids = list(labels)
    if current not in labels:
        return None
    picker_key = f"dashboard_race_picker_{race_date}_{mode}_{venue}"
    # Synchronize restored race state; only a deliberate widget change updates
    # the canonical selection, not an old widget value from a previous archive.
    st.session_state[picker_key] = current
    def select_race():
        picked = st.session_state.get(picker_key)
        if picked in valid_ids:
            st.session_state.dashboard_selected_race_id = picked
    selected = st.radio("レース", ids, index=None, horizontal=True,
                        format_func=labels.__getitem__, key=picker_key,
                        label_visibility="collapsed", on_change=select_race)
    if selected in valid_ids:
        current = selected
        st.session_state.dashboard_selected_race_id = current
    # Race selection stays in the session; URL writes can trigger client navigation.
    # The archive itself remains manually reopenable.
    return next((dict(item) for item in venue_races if str(item.get("race_id") or "") == current), None)


def cached_archive_bytes(event, scope=None):
    """Session-local bytes cache, keyed by immutable event identity and scope."""
    state=st.session_state
    entry=state.get("_dashboard_export_cache")
    if not isinstance(entry,dict) or entry.get("event") is not event:
        entry={"event":event,"payloads":{}}
        state["_dashboard_export_cache"]=entry
    key=scope or ("all",)
    if key not in entry["payloads"]:
        target=subset_event_snapshot(event,race_date=scope[0],race_mode=scope[1],venue=scope[2]) if scope else event
        from .unified_ai_score import freeze_event
        target = freeze_event(target)
        entry["payloads"][key]=(keiba_bytes(target),keiba_file_name(target))
        if len(entry["payloads"])>5:
            entry["payloads"].pop(next(iter(entry["payloads"])))
    return entry["payloads"][key]


def _render_save_buttons(event: Mapping[str, Any], selected: Mapping[str, Any]) -> None:
    date = str(selected.get("date") or "")
    mode = str(selected.get("race_mode") or "")
    venue = str(selected.get("venue") or "")
    if not st.checkbox("保存ファイルを準備", key="dashboard_prepare_download"):
        st.caption("保存するときだけファイルを生成します。閲覧中の圧縮処理は行いません。")
        return
    from .unified_ai_score import freeze_event
    # Freeze even unvisited races when the user explicitly prepares a download.
    event = freeze_event(event)
    st.session_state.dashboard_event_snapshot = event
    from .prediction_quality import KEY as quality_key
    issues = []
    for race in event.get("races", []):
        quality = race.get(quality_key) or {}
        prices = race.get("unified_ai_score_price_quality_v1") or quality.get("odds") or {}
        notes = []
        if prices.get("status") != "complete":
            notes.append("予想時単勝 "+str(prices.get("valid_count", 0))+"/"+str(prices.get("expected", 0))+"頭："+str(prices.get("reason", "品質未確認"))+"（市場・EV集計対象外）")
        if notes:
            issues.append(str(race.get("venue", ""))+" "+str(race.get("race_number", ""))+"R： "+"／".join(notes))
    if issues:
        st.warning("保存データ品質："+str(len(issues))+"Rに欠損・要確認事項があります。予想は変更せず、検証用に記録します。")
        with st.expander("欠損・要確認レース", expanded=False):
            for issue in issues:
                st.caption(issue)
    venue_payload, venue_name = cached_archive_bytes(event,(date,mode,venue))
    all_payload, all_name = cached_archive_bytes(event)
    venue_col, all_col = st.columns(2)
    venue_col.download_button(
        "この開催を保存",
        data=venue_payload,
        file_name=venue_name,
        mime="application/zip",
        use_container_width=True,
    )
    all_col.download_button(
        "全会場まとめて保存",
        data=all_payload,
        file_name=all_name,
        mime="application/zip",
        use_container_width=True,
    )
    st.caption("HTMLは含めず、表示復元用Prediction Snapshotだけを保存します。")


def _clear_mobile_selection_widgets() -> None:
    for key in (
        "market_user_horses",
        "market_user_reason",
        "market_user_ticket",
        "save_market_user_selection",
    ):
        st.session_state.pop(key, None)


def _race_number_key(race: Mapping[str, Any]) -> tuple[int, str]:
    text = str(race.get("race_number") or "")
    digits = "".join(character for character in text if character.isdigit())
    return (int(digits) if digits else 999, str(race.get("race_id") or ""))
