"""One-click, race-scoped class-history refresh; never mutates predictions."""
from copy import deepcopy
import re

import requests

from .game_ui_frames import newspaper_class_history, supplement_class_facts, normalize_name
from .newspaper_v2_inputs import race_id, pick
from .race_explorer_columns import _past_class


def _counts(view, mode):
    runs = [r for h in view for r in (h.get("explorer_facts") or {}).get("saved_class_history", [])]
    return sum(bool(_past_class(r, mode)) for r in runs), len(runs)


def _missing_clock_material(run):
    from .past_clock_evidence import facts
    f = facts(run)
    # Age-neutral: the newspaper fallback is for historical measurements,
    # even when class, finish time and margin are already available.
    return any(f[k] is None for k in (
        "finish_time", "past_late3f_seconds", "past_pace",
        "past_going", "past_last_position","past_initial_position"))


def _needs_jra_alternate(fresh, names):
    return any(
        len(fresh.get(no, [])) < 3 or any(
            r.get("finish_margin") is None or not r.get("past_short_note")
            or _missing_clock_material(r)
            for r in fresh.get(no, [])[:3])
        for no in names)


def _overlay(view, histories, date):
    shown = deepcopy(view)
    for horse in shown:
        extra = histories.get(str(horse.get("no")))
        facts = horse.get("explorer_facts")
        if extra and isinstance(facts, dict):
            supplement_class_facts(facts, extra, date)
    return shown


def render(result, view, *, headers=None, timeout=20, update_requested=None, newspaper_html=None, ui=None):
    if ui is None:
        import streamlit as st
    else:
        # Explicit batch mode uses the same identity checks and providers,
        # without building a widget tree for every race.
        if update_requested is not True:
            raise ValueError("batch requires explicit update")
        st = ui
    mode = str(getattr(result, "race_mode", "") or "").lower()
    rid = race_id(result)
    date = pick(result.race_info or {}, "race_date", "date", "開催日")
    names = {str(h.get("no")): str(h.get("name") or "") for h in view}
    valid = (mode in ("jra", "nar") and bool(re.fullmatch(r"20\d{10}", rid))
             and bool(date) and bool(names) and len(names) == len(view)
             and all(re.fullmatch(r"[1-9]\d*", no) and normalize_name(name)
                     for no, name in names.items()))
    # Cache only within the current browser session and exact field identity.
    key = ("class_history_oneclick_v5", mode, rid, str(date),
           tuple(sorted((no, normalize_name(name)) for no, name in names.items())))
    cache_key = repr(key)
    histories = st.session_state.get(cache_key, {}) if valid else {}
    from .newspaper_incidents import newspaper_blinkers, fetch_official_jra_blinkers, fetch_yuma_blinkers
    blink_key = cache_key + "_equipment"
    blinkers = dict(st.session_state.get(blink_key, {})) if valid else {}
    if valid and mode == "nar":
        from .nar_verified_class_history import verified_histories
        from .game_ui_frames import merge_class_history
        for no, runs in verified_histories(rid, names, date).items():
            histories = {**histories, no: merge_class_history(histories.get(no, []), runs, date)}
    if valid and newspaper_html:
        blinkers.update(newspaper_blinkers(newspaper_html, rid, names))
        from .game_ui_frames import merge_class_history
        supplied, audit = newspaper_class_history(newspaper_html, rid, names, date)
        if supplied:
            histories = dict(histories)
            for no, runs in supplied.items():
                histories[no] = merge_class_history(histories.get(no, []), runs, date)
            st.session_state[cache_key] = histories
            st.caption(f"保存新聞HTML：{len(supplied)}/{len(names)}頭の過去走を照合。")
        else:
            st.warning("保存新聞HTMLから補完できません：" + "・".join(audit))
    if valid and mode=="nar":
        from .nar_current_class_official import overlay, fetch, verified
        class_key="nar_current_class_v3_"+rid
        current=st.session_state.get(class_key) or verified(rid,result.race_info or {})
        if update_requested and not current:
            current=fetch(rid,result.race_info or {},headers=headers,timeout=timeout)
        if current:
            st.session_state[class_key]=current
        if update_requested:
            st.caption("今回クラス："+current["label"]+"（地方競馬公式）" if current else "今回クラス：公式組番号未確認")
        view=overlay(view,rid,result.race_info or {},current)
    card = getattr(result,"_nar_card_reference",None) or {}
    if valid and mode=="nar" and card.get("histories"):
        from .game_ui_frames import merge_class_history
        histories=dict(histories)
        for no,runs in card["histories"].items():
            histories[no]=merge_class_history(histories.get(no,[]),runs,date)
    shown = _overlay(view, histories, date) if histories else view
    from .race_matchup_time_refresh import coverage, fetch_missing_times
    before, _ = _counts(shown, mode)
    before_times, _ = coverage(shown)
    from .past_finish_margin import finish_margin
    def margin_count(items):
        return sum(finish_margin(r.get("finish_margin"),r.get("finish")) is not None for h in items for r in (h.get("explorer_facts") or {}).get("runs", []))
    before_gaps = margin_count(shown)
    if (st.button("過去走クラスを更新", key="class_refresh_"+rid, disabled=not valid, use_container_width=True)
        if update_requested is None else bool(update_requested) and valid):
        host = "nar.netkeiba.com" if mode == "nar" else "race.netkeiba.com"
        url = f"https://{host}/race/newspaper.html?race_id={rid}"
        fresh, messages = {}, []
        try:
            response = requests.get(url, headers=headers, timeout=timeout)
            response.raise_for_status()
            if response.apparent_encoding:
                response.encoding = response.apparent_encoding
            fresh, messages = newspaper_class_history(response.text, rid, names, date)
            blinkers.update(newspaper_blinkers(response.text, rid, names))
        except requests.RequestException:
            messages = ["netkeiba：接続できません"]
        if mode == "jra" and (_needs_jra_alternate(fresh, names) or len(blinkers)<len(names)):
            # JRA newspaper history is also served by the shutuba_past page.
            try:
                alt = requests.get(f"https://race.netkeiba.com/race/shutuba_past.html?race_id={rid}", headers=headers, timeout=timeout)
                alt.raise_for_status()
                if alt.apparent_encoding:
                    alt.encoding = alt.apparent_encoding
                extra, audit = newspaper_class_history(alt.text, rid, names, date)
                for no, value in newspaper_blinkers(alt.text, rid, names).items():
                    blinkers.setdefault(no, value)
                if not extra:
                    messages.extend("中央別経路："+m for m in audit)
                from .game_ui_frames import merge_class_history
                for no, rows in extra.items():
                    fresh[no] = merge_class_history(fresh.get(no, []), rows, date)
            except requests.RequestException:
                messages.append("中央別経路：接続できません")
        if mode=="jra":
            identity=dict(mode="jra",race_id=rid,horses=[dict(horse_no=int(no),name=name) for no,name in names.items()])
            yuma=fetch_yuma_blinkers(identity,result.race_info or {},get=requests.get,headers=headers,timeout=min(timeout,5))
            for no, value in yuma.items():
                if no not in blinkers or (value=="初B" and blinkers[no]=="B"):
                    blinkers[no]=value
            st.caption(f"優馬JAPAN・装具確認 {len(yuma)}/{len(names)}頭（初Bの明示情報を取得）。")
        if mode=="jra" and len(blinkers)<len(names):
            official_equipment=fetch_official_jra_blinkers(identity,result.race_info or {},
                get=requests.get,headers=headers,timeout=min(timeout,5))
            for no, value in official_equipment.items():
                blinkers.setdefault(no,value)
            st.caption(f"JRA公式出馬表・装具確認 {len(official_equipment)}/{len(names)}頭（初着用は新聞の明示のみ）。")
        if mode=="jra":
            # The public analysis newspaper can expose individual front 3F
            # that the ordinary result table does not publish. Read only
            # the visible fields, not its forecasts or gated dummy rows.
            from .past_clock_evidence import facts as clock_facts,historical_jra
            slots=[r for h in shown for r in (h.get("explorer_facts") or {}).get("runs",[])
                   if historical_jra(r) and r.get("finish")]
            if any(clock_facts(r)["past_early3f_seconds"] is None for r in slots):
                try:
                    master=requests.get(f"https://race.netkeiba.com/race/newspaper_master.html?race_id={rid}",
                        headers=headers,timeout=min(timeout,7))
                    master.raise_for_status()
                    if master.apparent_encoding:master.encoding=master.apparent_encoding
                    extra,_=newspaper_class_history(master.text,rid,names,date)
                    from .game_ui_frames import merge_class_history
                    keep=("date","race_id","venue","distance","surface","finish","past_head_count",
                          "past_early3f_seconds","past_initial_position","past_last_position","past_corner4")
                    for no,rows in extra.items():
                        observed=[{k:r.get(k) for k in keep} for r in rows if historical_jra(r)]
                        fresh[no]=merge_class_history(fresh.get(no,[]),observed,date)
                except requests.RequestException:
                    messages.append("前半3F：新聞別経路に接続できません")
        if fresh:
            from .game_ui_frames import merge_class_history
            for no, runs in fresh.items():
                histories[no] = merge_class_history(histories.get(no, []), runs, date)
        shown = _overlay(view, histories, date) if histories else view
        known, total = _counts(shown, mode)
        official = {}
        # If the newspaper cannot resolve all horses, try the official
        # horse histories under the same button, using exact field identity.
        timed, time_total = coverage(shown)
        from .past_finish_margin import finish_margin
        past_rows = [r for h in shown for r in (h.get("explorer_facts") or {}).get("runs", []) if r.get("finish")]
        missing_margins = any(finish_margin(r.get("finish_margin"),r.get("finish")) is None for r in past_rows)
        from .class_index_context import display_current_class, display_run_relation, _day
        cutoff=_day(date)
        # A visible broad class label is not sufficient coverage of its group.
        unresolved=any(display_run_relation(r,display_current_class(h),cutoff)=="比較不能"
                       for h in shown for r in (h.get("explorer_facts") or {}).get("runs",[])
                       if r.get("venue")== (h.get("explorer_facts") or {}).get("current_condition",{}).get("venue"))
        if mode == "nar" and (not fresh or known < total or len(fresh) < len(names) or timed < time_total or missing_margins or unresolved):
            from .nar_class_history_official import fetch_histories
            from .game_ui_frames import merge_class_history
            official, audit = fetch_histories(rid, names, date, headers=headers, timeout=timeout)
            messages.extend(audit)
            for no, runs in official.items():
                histories[no] = merge_class_history(histories.get(no, []), runs, date)
            shown = _overlay(view, histories, date) if histories else view
            known, total = _counts(shown, mode)
        if mode == "jra" and (missing_margins or timed < time_total or any(_missing_clock_material(r) for r in past_rows)):
            from .jra_past_history_refresh import fetch_histories as jra_history
            from .game_ui_frames import merge_class_history
            supplemental, audit = jra_history(shown, rid, result.race_info or {}, get=requests.get, timeout=timeout)
            messages.extend(audit)
            for no, runs in supplemental.items():
                histories[no] = merge_class_history(histories.get(no, []), runs, date)
            shown = _overlay(view, histories, date) if histories else view
        # Class coverage and time coverage are independent. Never skip the
        # result lookup simply because every class was identified.
        from .game_ui_frames import merge_class_history
        from .past_clock_evidence import coverage as clock_coverage
        _, before_clock = clock_coverage(shown)
        provider_audit=[]
        time_histories, requested_races = fetch_missing_times(shown, rid, date, headers=headers, timeout=timeout,audit=provider_audit)
        st.caption(f"過去結果の照合：{requested_races}レース対象・{sum(len(v) for v in time_histories.values())}走一致。")
        for no, runs in time_histories.items():
            histories[no] = merge_class_history(histories.get(no, []), runs, date)
        if histories:
            st.session_state[cache_key] = histories
            shown = _overlay(view, histories, date)
        clock_total, clock_counts = clock_coverage(shown)
        from .running_evidence import summarize
        observed=[summarize(h) for h in shown]
        if observed:
            st.caption(f"走行実績：末脚順位 {sum(r['late_n'] for r in observed)}/{3*len(observed)}枠・先行粘り {sum(r['pos_n'] for r in observed)}/{3*len(observed)}枠（出走歴不足も含む）")
        if any(r["late_n"]<3 or r["pos_n"]<3 for r in observed) or clock_counts["past_corner4"]<clock_total:
            for provider in sorted({a["provider"] for a in provider_audit}):
                attempts=[a for a in provider_audit if a["provider"]==provider]
                st.caption(f"{provider}：接続試行 {len(attempts)}件／結果表 {sum(bool(a['rows']) for a in attempts)}件／馬・着順一致 {sum(a['matched'] for a in attempts)}走／上がり秒 {sum(a['matched_sectional'] for a in attempts)}走／順位 {sum(a.get('matched_rank',0) for a in attempts)}走／通過2点 {sum(a.get('matched_positions',0) for a in attempts)}走／実4角 {sum(a.get('matched_corner4',0) for a in attempts)}走／通信失敗 {sum('error' in a for a in attempts)}件（取得元別の延べ件数）")
            if not provider_audit:
                st.caption("過去結果取得対象なし（過去走ID・日付・着順または取得済み項目を確認）")
            st.caption("未確認の理由候補：出走歴不足、公開欄欠損、通信失敗、照合不一致。上がり順位は全頭確認時のみ。")
        known, total = _counts(shown, mode)
        timed, time_total = coverage(shown)
        previous_known = sum(bool(_past_class(r, mode)) for h in shown for r in (h.get("explorer_facts") or {}).get("runs", []) if r.get("label") == "前走")
        if known > before or timed > before_times or margin_count(shown) > before_gaps or (total and known == total):
            st.success(f"前走クラス：{previous_known}/{len(names)}頭・過去走：{known}/{total}走（新聞 {len(fresh)}頭・NAR公式 {len(official)}頭）")
        else:
            st.warning(f"追加補完なし：前走 {previous_known}/{len(names)}頭・過去走 {known}/{total}走。"+ "・".join(messages or ["照合できるクラスなし"]))
        if time_total and timed < time_total:
            st.warning(f"対戦表の走破タイム：{timed}/{time_total}件。未確認 {time_total-timed}件（過去結果照合 {requested_races}レース）。")
        elif time_total:
            st.caption(f"対戦表の走破タイム：{timed}/{time_total}件確認済み。")
        past_rows = [r for h in shown for r in (h.get("explorer_facts") or {}).get("runs", []) if r.get("finish")]
        if past_rows:
            gaps = sum(finish_margin(r.get("finish_margin"),r.get("finish")) is not None for r in past_rows)
            st.caption(f"過去走の秒差：{gaps}/{len(past_rows)}件確認済み。")
            if mode == "jra":
                notes = sum(bool(r.get("past_short_note")) for r in past_rows)
                st.caption(f"中央短評：原文確認 {notes}件（短評なし・未確認は空欄）。")
                if gaps < len(past_rows) or timed < time_total:
                    st.caption("・".join(dict.fromkeys(messages)) or "公開情報から確認できない項目は未取得のままです。")
    elif not valid:
        st.warning("レースID・開催日・馬番・馬名を確認できないため更新できません。")
    if valid:
        st.session_state[blink_key] = blinkers
        shown = [dict(h, current_blinker=blinkers[str(h.get("no"))]) if str(h.get("no")) in blinkers else h for h in shown]
        if update_requested or newspaper_html:
            st.caption(f"ブリンカー：初B {sum(v=='初B' for v in blinkers.values())}頭・B {sum(v=='B' for v in blinkers.values())}頭・非着用 {sum(v=='なし' for v in blinkers.values())}頭・未確認 {len(names)-len(blinkers)}頭。初Bは新聞の明示のみ。")
            if not any(h.get("explorer_facts",{}).get("runs") and any(r.get("past_short_note") for r in h["explorer_facts"]["runs"]) for h in shown):
                st.caption("過去走の不利・短評は公開情報にない場合があります。ブラウザで保存した競馬新聞HTMLで補完できます。")
    return shown
