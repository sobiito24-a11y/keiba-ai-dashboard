"""Private session journal of verified past-start evidence. No scoring inputs."""
from datetime import datetime, timezone, timedelta
import hashlib
import json
import math
import re
from collections.abc import Mapping

from .candidate_profile import day
from .game_ui_frames import normalize_name, _same_start, _identity_value
from .class_index_context import parse_class, JRA_VENUES, NAR_CLASSES
from .nar_past_class_display import official_class

SCHEMA = "keiba-class-observation-journal-v1"
STATE = "class_archive_journal_v1"
JST = timezone(timedelta(hours=9))
VENUES = dict(zip("01 02 03 04 05 06 07 08 09 10 30 35 36 42 43 44 45 46 47 48 50 51 54 55 65".split(),
    "札幌 函館 福島 新潟 東京 中山 中京 京都 阪神 小倉 門別 盛岡 水沢 浦和 船橋 大井 川崎 金沢 笠松 名古屋 園田 姫路 高知 佐賀 帯広".split()))


def _dump(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)


def _number(value):
    try:
        n=float(value)
        return n if math.isfinite(n) and not isinstance(value,bool) else None
    except (ValueError,TypeError,OverflowError):
        return None


def capture(original, shown, rid, target_date, *, now=None):
    """Original saved index is the only numeric source; live class joins must agree."""
    target=day(target_date)
    now=now or datetime.now(JST)
    if not target or now.tzinfo is None or now.astimezone(JST).date()<target or not re.fullmatch(r"20\d{10}",str(rid)):
        return []
    def index(view):
        result={}
        for h in view:
            no=str(h.get("no",""))
            if not re.fullmatch(r"[1-9]\d*",no) or no in result:
                return {}
            result[no]=h
        return result
    prior=index(original)
    after=index(shown)
    if not prior or set(prior)!=set(after):
        return []
    rows=[]
    for no,h in prior.items():
        name=normalize_name(h.get("name"))
        if not name or name!=normalize_name(after[no].get("name")):
            continue
        a=h.get("explorer_facts") or {}
        b=after[no].get("explorer_facts") or {}
        saved=list(a.get("runs") or [])+list(a.get("saved_class_history") or [])
        updated=list(b.get("saved_class_history") or [])+list(b.get("runs") or [])
        for old in saved:
            if not isinstance(old,Mapping):
                continue
            when=day(old.get("date"))
            value=_number(old.get("time_index"))
            if when is None or when>=target or value is None:
                continue
            matches=[r for r in updated if isinstance(r,Mapping) and day(r.get("date"))==when and _same_start(old,r)]
            for r in matches:
                past_id=str(r.get("race_id") or old.get("race_id") or "")
                venue=str(_identity_value(old,"venue") or "")
                if not re.fullmatch(r"20\d{10}",past_id) or past_id==rid or past_id[:4]!=str(when.year) or VENUES.get(past_id[4:6])!=venue:
                    continue
                if venue in NAR_CLASSES and past_id[6:10]!=when.strftime("%m%d"):
                    continue
                distance=_identity_value(old,"distance")
                finish=_identity_value(old,"finish")
                surface=_identity_value(old,"surface")
                if not isinstance(distance,int) or distance<=0 or not isinstance(finish,int) or finish<=0 or surface not in ("芝","ダ","障"):
                    continue
                official, url=official_class(r) if venue in NAR_CLASSES else (None,None)
                if not official and r.get("official_class_source")=="nar_official_horse_history" and str(r.get("source_url","")).startswith("https://sp.keiba.go.jp/"):
                    official=r.get("official_class_label")
                    url=r.get("source_url")
                raw=str(r.get("class_raw") or "")
                title=str(r.get("race_name") or "")
                label=official
                source=url or "saved_race_title"
                if not label and r.get("display_class_source")=="newspaper_past_block":
                    label=r.get("display_class_label")
                    source="newspaper_past_block"
                if not label:
                    candidates=(title,raw,str(r.get("class_grade_raw") or "")) if venue in JRA_VENUES else (title,)
                    label=next((x for x in candidates if parse_class(venue,x)),None)
                if not label or not parse_class(venue,label):
                    continue
                # Distinguish raw saved title from explicit verified class evidence.
                rec=dict(target_race=str(rid),target_date=target.isoformat(),target_horse_no=no,
                    horse_name=name,race_id=past_id,run_date=when.isoformat(),venue=venue,surface=surface,
                    distance=distance,finish=finish,time_index=value,title=title,raw_class=raw,
                    class_label=str(label),class_source=source,observed_at=now.astimezone(JST).isoformat())
                rows.append(rec)
    return rows


def merge(existing, rows):
    """Deduplicate same observation (day, source, evidence); preserve conflicts."""
    merged=dict(existing or {})
    for r in rows:
        key_data={k:v for k,v in r.items() if k!="observed_at"}
        key_data["observed_date"]=r["observed_at"][:10]
        key=hashlib.sha256(_dump(key_data).encode()).hexdigest()
        merged.setdefault(key,r)
    return merged


def export(journal):
    return _dump(dict(schema=SCHEMA,observations=list(journal.values()))).encode("utf-8")


def render(st, original, shown, rid, target_date, *, updated):
    if updated:
        rows=capture(original,shown,rid,target_date)
        journal=merge(st.session_state.get(STATE,{}),rows)
        st.session_state[STATE]=journal
        st.caption(f"クラスDB研究用：照合済み過去走 {len(journal)}件をこのセッションに蓄積。")
        if journal:
            from .class_archive_store import append
            try:
                saved = append(journal)
                if saved is not None:
                    st.caption(f"永続DBへの保存処理完了（新規 {saved}件、重複は除外）。")
                else:
                    st.caption("永続DB未接続：差分を保存してください。")
            except Exception:
                # Preserve session fallback; never print connection details or credentials.
                st.warning("永続DBへの保存に失敗しました。セッションの差分は保持しています。")
    journal=st.session_state.get(STATE,{})
    if journal:
        with st.expander("クラス別DB・研究用保存",expanded=False):
            st.caption("指数・ランクは変更しません。永続DB未接続・保存失敗の場合は、再起動前に差分を保存してください。")
            st.download_button("クラスDBの蓄積データを保存",data=export(journal),
                file_name="keiba_class_observations.json",mime="application/json",
                key="class_archive_export_"+str(rid))
