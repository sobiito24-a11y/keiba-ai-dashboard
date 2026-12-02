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


def _overlay(view, histories, date):
    shown = deepcopy(view)
    for horse in shown:
        extra = histories.get(str(horse.get("no")))
        facts = horse.get("explorer_facts")
        if extra and isinstance(facts, dict):
            supplement_class_facts(facts, extra, date)
    return shown


def render(result, view, *, headers=None, timeout=20, update_requested=None):
    import streamlit as st
    mode = str(getattr(result, "race_mode", "") or "").lower()
    rid = race_id(result)
    date = pick(result.race_info or {}, "race_date", "date", "開催日")
    names = {str(h.get("no")): str(h.get("name") or "") for h in view}
    valid = (mode in ("jra", "nar") and bool(re.fullmatch(r"20\d{10}", rid))
             and bool(date) and bool(names) and len(names) == len(view)
             and all(re.fullmatch(r"[1-9]\d*", no) and normalize_name(name)
                     for no, name in names.items()))
    # Cache only within the current browser session and exact field identity.
    key = ("class_history_oneclick_v3", mode, rid, str(date),
           tuple(sorted((no, normalize_name(name)) for no, name in names.items())))
    cache_key = repr(key)
    histories = st.session_state.get(cache_key, {}) if valid else {}
    shown = _overlay(view, histories, date) if histories else view
    before, _ = _counts(shown, mode)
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
        except requests.RequestException:
            messages = ["netkeiba：接続できません"]
        if fresh:
            histories = {**histories, **fresh}
        shown = _overlay(view, histories, date) if histories else view
        known, total = _counts(shown, mode)
        official = {}
        # If the newspaper cannot resolve all horses, try the official
        # horse histories under the same button, using exact field identity.
        if mode == "nar" and (not fresh or known < total or len(fresh) < len(names)):
            from .nar_class_history_official import fetch_histories
            from .game_ui_frames import merge_class_history
            official, audit = fetch_histories(rid, names, date, headers=headers, timeout=timeout)
            messages.extend(audit)
            for no, runs in official.items():
                histories[no] = merge_class_history(histories.get(no, []), runs, date)
            shown = _overlay(view, histories, date) if histories else view
            known, total = _counts(shown, mode)
        if histories:
            st.session_state[cache_key] = histories
        if known > before or (total and known == total):
            st.success(f"クラス確認済み：{known}/{total}走（新聞 {len(fresh)}頭・NAR公式 {len(official)}頭）")
        else:
            st.warning(f"追加補完なし：{known}/{total}走。"+ "・".join(messages or ["照合できるクラスなし"]))
    elif not valid:
        st.warning("レースID・開催日・馬番・馬名を確認できないため更新できません。")
    return shown
