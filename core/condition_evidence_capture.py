"""Private journal of condition evidence observed during batch refresh.

Current-race outcomes are intentionally absent; join independently by race_id
and horse number/name. An old past start is not proof of pre-start acquisition.
"""
from collections.abc import Mapping
from datetime import datetime, timezone
import hashlib
import json
import math
import re
from .candidate_profile import day
from .game_ui_frames import normalize_name, _same_start, _identity_value
from .career_condition_records import overlay, KEYS
from .class_archive_capture import _number
from .condition_evidence import attention
from .sabcd_fixed_candidate import display_grade

SCHEMA="keiba-condition-observations-v1"
STATE="condition_evidence_journal_v1"


def _map(x):
    return x if isinstance(x,Mapping) else {}


def _time(x):
    try:
        dt=datetime.fromisoformat(str(x).replace("Z","+00:00"))
        return dt if dt.tzinfo is not None else None
    except (TypeError,ValueError):
        return None


def _text(x):
    return str(x).strip() if x is not None else None


def _dump(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)


def past_rows(h, target):
    """Preserve actual source and missing fields; at most five dated starts."""
    from .race_explorer_columns import _past_class
    from .class_index_context import display_past_class
    from .youth_past_evidence import parse_head_count
    from .past_finish_margin import finish_margin, short_note
    from .past_clock_evidence import facts as clock_facts
    facts=_map(h.get("explorer_facts"))
    by_date={}
    conflicts=set()
    for run in list(facts.get("saved_class_history") or [])+list(facts.get("runs") or []):
        if not isinstance(run,Mapping):
            continue
        d=day(run.get("date"))
        if not d or d>=target:
            continue
        if d in by_date:
            old=by_date[d]
            if not _same_start(old,run):
                conflicts.add(d)
                continue
            merged=dict(old)
            for k,v in run.items():
                if merged.get(k) in (None,"","未取得","—","不明","-") and v not in (None,"","未取得","—","不明","-"):
                    merged[k]=v
            by_date[d]=merged
        else:
            by_date[d]=dict(run)
    rows=[]
    for d in sorted(by_date,reverse=True)[:5]:
        if d in conflicts:
            continue
        r=by_date[d]
        rows.append(dict(run_date=d.isoformat(),race_id=_text(r.get("race_id")),
            venue=_identity_value(r,"venue"),surface=_identity_value(r,"surface"),
            distance=_identity_value(r,"distance"),finish=_identity_value(r,"finish"),
            time_index=_number(r.get("time_index")),class_label=_past_class(r,h.get("mode")),
            race_name=_text(r.get("race_name")),class_raw=_text(r.get("class_raw")),
            class_grade_raw=_text(r.get("class_grade_raw")),display_class_label=_text(r.get("display_class_label")),
            official_class_label=_text(r.get("official_class_label")),official_class_source=_text(r.get("official_class_source")),
            display_class_source=_text(r.get("display_class_source")),finish_time_source_url=_text(r.get("finish_time_source_url")),
            class_context=display_past_class(r),
            past_head_count=parse_head_count(r.get("past_head_count"),r.get("finish")),
            finish_margin=finish_margin(r.get("finish_margin"),r.get("finish")),
            past_short_note=short_note(r.get("past_short_note")),
            **({"past_newspaper_comment_conflict": True} if r.get("past_newspaper_comment_conflict") else
               {"past_newspaper_comment": short_note(r.get("past_newspaper_comment"))} if short_note(r.get("past_newspaper_comment")) else {}),
            **({"past_corner_slots_conflict": True} if r.get("past_corner_slots_conflict") else {"past_corner_slots": r["past_corner_slots"]} if r.get("past_corner_slots") else {}),
            **clock_facts(r), past_turn=_text(r.get("past_turn")),
            class_source=_text(r.get("official_class_source") or r.get("display_class_source") or r.get("source")),
            source=_text(r.get("source")),source_url=_text(r.get("source_url"))))
    return rows


def capture(view,rid,target_date,prediction,*,now=None):
    target=day(target_date)
    now=now or datetime.now(timezone.utc)
    if not target or now.tzinfo is None or not re.fullmatch(r"20\d{10}",str(rid)):
        return []
    pred=_map(prediction)
    packet=_map(pred.get("input"))
    post=_time(packet.get("post_time"))
    generated=_time(pred.get("generated_at"))
    authenticated=bool(str(pred.get("race_id"))==str(rid) and str(packet.get("race_id"))==str(rid)
                       and generated and post and generated<post)
    phase=("prestart" if now<post else "poststart") if authenticated else "unknown"
    numbers=[str(h.get("no")) for h in view]
    if len(set(numbers))!=len(numbers):
        return []
    rows=[]
    for h,no in zip(view,numbers):
        name=normalize_name(h.get("name"))
        if not name or not re.fullmatch(r"[1-9]\d*",no):
            continue
        ctx=_map(h.get("race_context"))
        if day(ctx.get("race_date") or ctx.get("date"))!=target:
            continue
        facts=_map(h.get("explorer_facts"))
        cur=_map(facts.get("current_condition"))
        current={k:_identity_value(cur,k) for k in ("venue","surface","distance")}
        career=overlay([h],{no:h.get("career_condition_records")})[0].get("career_condition_records") or {}
        counts={k:v for k,v in _map(career.get("counts")).items() if k in KEYS
                and isinstance(v,list) and len(v)==4 and all(type(n)==int and n>=0 for n in v)}
        acquisition=_time(career.get("acquired_at"))
        # A legacy cache has no known acquisition time; never fabricate one.
        career_phase=("prestart" if acquisition<post else "poststart") if authenticated and acquisition and acquisition<=now else "unknown"
        history=past_rows(h,target)
        from .newspaper_incidents import valid_blinker
        blinker=valid_blinker(h.get("current_blinker"))
        if not counts and not history and not blinker:
            continue
        grade=display_grade(h) if authenticated else None
        label,note=attention(h)
        from .class_index_context import class_display_evidence
        class_evidence=class_display_evidence(h)
        rows.append(dict(class_comparison=class_evidence,race_id=str(rid),race_date=target.isoformat(),horse_no=no,horse_name=name,
            mode=h.get("mode"),observed_at=now.isoformat(),observation_phase=phase,
            post_time=post.isoformat() if authenticated else None,
            prediction_generated_at=generated.isoformat() if authenticated else None,
            model_id=pred.get("model_id") if grade else None,
            model_hash=pred.get("model_hash") if grade else None,input_hash=pred.get("input_hash") if grade else None,
            sabcd=grade,pure_ability=_number(h.get("ability")),condition=current,
            condition_attention=label,condition_note=note,
            career=dict(counts=counts,scope=career.get("scope") if counts else None,
                        source=career.get("source") if counts else None,
                        acquired_at=acquisition.isoformat() if acquisition else None,phase=career_phase),
            past_runs=history, current_blinker=blinker))
    return rows


def merge(existing,rows):
    journal=dict(existing or {})
    for row in rows:
        # Deduplicate identical evidence in the same phase, retain revised observations.
        key={k:v for k,v in row.items() if k!="observed_at"}
        key["career"]={k:v for k,v in row["career"].items() if k!="acquired_at"}
        journal.setdefault(hashlib.sha256(_dump(key).encode()).hexdigest(),row)
    return journal


def export(journal):
    return _dump(dict(schema=SCHEMA,observations=list(journal.values()))).encode("utf-8")


def render(st,view,rid,target_date,prediction,*,updated,show_ui=True):
    if updated:
        journal=merge(st.session_state.get(STATE,{}),capture(view,rid,target_date,prediction))
        st.session_state[STATE]=journal
        if journal:
            from .condition_evidence_store import append
            try:
                saved=append(journal)
                st.caption(f"条件適性研究用：{len(journal)}件蓄積。"+(
                    f"永続DBへ新規{saved}件保存。" if saved is not None else "永続DB未接続・JSON保存可能。"))
            except Exception:
                st.caption("条件適性DBへの保存に失敗しました。セッション内のデータは保持しています。")
    journal=st.session_state.get(STATE,{})
    if journal and show_ui:
        with st.expander("条件適性・研究用保存",expanded=False):
            st.caption("発走前後の取得区分を保持。結果は別途照合。永続DB未接続時は再起動前に保存してください。")
            st.download_button("条件適性の蓄積データを保存",data=export(journal),
                file_name="keiba_condition_observations.json",mime="application/json",
                key="condition_evidence_export_"+str(rid))
