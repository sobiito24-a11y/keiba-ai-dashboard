"""Descriptive exact-condition evidence; no score or rank changes."""
from collections.abc import Mapping
from .candidate_profile import day
from .condition_fit import _distance_int, _venue_key
from .recent_condition_facts import surface


def _map(x):
    return x if isinstance(x, Mapping) else {}


def condition_key(row):
    return (_venue_key(row.get("venue") or ""), _distance_int(row.get("distance")),
            surface(row.get("surface")))


def attention(horse):
    """Return the highest-priority *observed* fact, never infer absent records."""
    from .race_explorer_columns import _past_finish
    from .race_explorer_ui import earlier_condition_rows
    from .career_condition_records import overlay
    facts=_map(horse.get("explorer_facts"))
    current=condition_key(_map(facts.get("current_condition")))
    ctx=_map(horse.get("race_context"))
    cutoff=day(ctx.get("race_date") or ctx.get("date"))
    if not cutoff or not all(current):
        return "評価材料不足","今回条件未確認"
    recent=[]
    for run in facts.get("runs") or []:
        if not isinstance(run,Mapping):
            continue
        label=run.get("label")
        when=day(run.get("date"))
        finish=_past_finish(run.get("finish"))
        if label in ("前走","2走前","3走前") and when and when<cutoff and finish in ("1着","2着","3着") and condition_key(run)==current:
            recent.append((when,label,finish))
    if recent:
        _,label,finish=max(recent,key=lambda r:r[0])
        return "近走好走",label+"・同条件"+finish
    older=earlier_condition_rows(horse)
    if older:
        when,finish,_=older[0]
        dates=sorted({d for r in facts.get("saved_class_history") or [] if isinstance(r,Mapping) and (d:=day(r.get("date"))) and d<cutoff},reverse=True)
        label=f"{dates.index(when)+1}走前" if when in dates else "近5走内"
        return "過去に好走",label+"・同条件"+finish
    record=overlay([horse],{str(horse.get("no")):horse.get("career_condition_records")})[0].get("career_condition_records") or {}
    counts=_map(record.get("counts")).get("record_venue_distance")
    scope=record.get("scope")
    if (scope not in ("通算","中央通算") or not isinstance(counts,list) or len(counts)!=4
            or any(type(x)!=int or x<0 for x in counts)):
        return "評価材料不足","通算未確認"
    n=sum(counts)
    hits=sum(counts[:3])
    suffix="（中央通算）" if scope=="中央通算" else ""
    if not n:
        return "同条件未経験","確認済み0戦"+suffix
    if not hits:
        return "好走実績なし",f"同条件{n}戦・3着内0回"+suffix
    return "同条件実績あり",f"3着内{hits}/{n}回（{hits/n*100:.1f}%）"+suffix


def exact_condition_positive(horse):
    """Independent positive evidence for same venue, surface and distance.
    Prefer verified dated career totals; otherwise show a known prior
    positive start, never infer a zero or a complete career from recent runs.
    """
    from .career_condition_records import overlay
    facts=_map(horse.get("explorer_facts"))
    ctx=_map(horse.get("race_context"))
    cutoff=day(ctx.get("race_date") or ctx.get("date"))
    if not cutoff or not all(condition_key(_map(facts.get("current_condition")))):
        return None,None
    record=overlay([horse],{str(horse.get("no")):horse.get("career_condition_records")})[0].get("career_condition_records") or {}
    counts=_map(record.get("counts")).get("record_venue_distance")
    scope=record.get("scope")
    if (scope in ("通算","中央通算") and isinstance(counts,list) and len(counts)==4
            and all(type(x)==int and x>=0 for x in counts)):
        hits=sum(counts[:3])
        if hits:
            return "同場同距離好走あり",f"{scope}・3着内{hits}/{sum(counts)}回"
        # A verified zero is not positive evidence. A conflicting history
        # must not silently override it.
        return None,None
    label,note=attention(horse)
    if label in ("近走好走","過去に好走"):
        return "同場同距離好走あり",note
    return None,None


def exact_condition_status(horse):
    """Compact, independent exact-course label. Unknown is not a negative."""
    label,note=exact_condition_positive(horse)
    if label:
        return "好走実績あり",note
    from .career_condition_records import overlay
    record=overlay([horse],{str(horse.get("no")):horse.get("career_condition_records")})[0].get("career_condition_records") or {}
    counts=_map(record.get("counts")).get("record_venue_distance")
    if (record.get("scope") in ("通算","中央通算") and isinstance(counts,list) and len(counts)==4
            and all(type(x)==int and x>=0 for x in counts)):
        if not sum(counts):
            return "未経験","確認済み通算0戦"
        return "好走実績なし",f"3着内0/{sum(counts)}回"
    return "未確認","同会場・同距離・同芝ダートの通算未確認"
