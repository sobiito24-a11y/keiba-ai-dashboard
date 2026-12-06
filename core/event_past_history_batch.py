"""Collect past-run display facts once per event, never replace a prediction."""
from copy import deepcopy
from datetime import datetime, timezone
import re
import requests
from .candidate_profile import day
from .game_ui_frames import (normalize_name,saved_class_evidence,
    newspaper_class_history,supplement_class_facts,_same_start)
from .past_clock_evidence import facts,coverage,historical_jra
from .race_matchup_time_refresh import fetch_missing_times
from .race_class_history_ui import _overlay

KEY="batch_past_history_v1"
FIELDS=("date","race_id","venue","surface","distance","finish","race_name",
    "class_raw","class_grade_raw","official_class_label","official_class_source",
    "display_class_label","display_class_source","past_head_count","past_turn",
    "finish_margin","past_short_note","source","source_url","finish_time_source_url")

def minimal_view(race):
    """Use original field identity and original past starts only."""
    rid=str(race.get("race_id") or "")
    mode=race.get("race_mode")
    date=race.get("date")
    records=(race.get("prediction_result",{}).get("overall_table") or {}).get("records") or []
    names={str(h.get("horse_no")):normalize_name(h.get("horse_name")) for h in race.get("horses",[])}
    view=[]
    if not re.fullmatch(r"20\d{10}",rid) or not day(date) or mode not in ("jra","nar"):
        return view
    for row in records:
        no=str(row.get("馬番"))
        name=normalize_name(row.get("馬名"))
        if not name or names.get(no)!=name:continue
        history=[r for r in saved_class_evidence(row) if day(r.get("date")) and day(r["date"])<day(date)]
        history=sorted(history,key=lambda r:day(r["date"]),reverse=True)[:5]
        view.append(dict(no=no,name=name,mode=mode,race_context={"race_date":date,"race_id":rid},
            explorer_facts={"runs":deepcopy(history[:3]),"saved_class_history":history}))
    if len(view)!=len(names) or len({h["no"] for h in view})!=len(names):
        return []
    return view

def restore(view,race):
    """Restore only matching archive/horse/past-start identities."""
    packet=race.get(KEY)
    if not isinstance(packet,dict) or any(str(packet.get(k))!=str(race.get(k)) for k in ("race_id","date","race_mode")):
        return view
    entries=packet.get("horses")
    if not isinstance(entries,dict):return view
    shown=deepcopy(view)
    target=day(race.get("date"))
    if not target:return view
    for h in shown:
        ctx=h.get("race_context") or {}
        if day(ctx.get("race_date") or ctx.get("date"))!=target or h.get("mode")!=race.get("race_mode"):continue
        entry=entries.get(str(h.get("no")))
        if not isinstance(entry,dict) or normalize_name(entry.get("name"))!=normalize_name(h.get("name")):continue
        f=h.get("explorer_facts")
        if not isinstance(f,dict):continue
        starts=list(f.get("saved_class_history") or [])+list(f.get("runs") or [])
        extras=[]
        for r in entry.get("runs") or []:
            if not isinstance(r,dict):continue
            d=day(r.get("date"))
            if not d or d>=target:continue
            if not any(day(p.get("date"))==d and _same_start(p,r) for p in starts if isinstance(p,dict)):continue
            extras.append({**{k:r.get(k) for k in FIELDS},**facts(r)})
        if extras:supplement_class_facts(f,extras,race["date"])
    return shown

def collect(race,cache,*,get=None,headers=None,timeout=8):
    get=get or requests.get
    view=minimal_view(race)
    if not view:return None,dict(status="identity_unverified",slots=0)
    view=restore(view,race)
    rid,date,mode=(race[k] for k in ("race_id","date","race_mode"))
    names={h["no"]:h["name"] for h in view}
    host="race.netkeiba.com" if mode=="jra" else "nar.netkeiba.com"
    paths=["newspaper.html"]
    if mode=="jra":paths+=["shutuba_past.html","newspaper_master.html"]
    requests_count=0
    for path in paths:
        runs=[r for h in view for r in h["explorer_facts"]["runs"]]
        # Missing early3F is allowed where the provider does not publish it.
        if not any(facts(r)["past_late3f_seconds"] is None or facts(r)["past_initial_position"] is None
                   or facts(r)["past_last_position"] is None or (historical_jra(r) and facts(r)["past_early3f_seconds"] is None)
                   for r in runs):break
        try:
            requests_count+=1
            response=get(f"https://{host}/race/{path}?race_id={rid}",headers=headers,timeout=timeout)
            response.raise_for_status()
            if response.apparent_encoding:response.encoding=response.apparent_encoding
            extra,_=newspaper_class_history(response.text,rid,names,date)
            view=_overlay(view,extra,date)
        except requests.RequestException:
            continue
    audit=[]
    extras,_=fetch_missing_times(view,rid,date,headers=headers,timeout=timeout,audit=audit,result_cache=cache)
    view=_overlay(view,extras,date)
    # Store only original slots matched by date and past race identity.
    original={h["no"]:h["explorer_facts"]["runs"] for h in minimal_view(race)}
    entries={}
    for h in view:
        rows=[]
        for r in h["explorer_facts"]["runs"]:
            if not any(day(p.get("date"))==day(r.get("date")) and _same_start(p,r) for p in original[h["no"]]):continue
            f=facts(r)
            if not any(v is not None for v in f.values()):continue
            rows.append({**{k:r.get(k) for k in FIELDS},**f})
        if rows:entries[h["no"]]=dict(name=h["name"],runs=rows)
    total,counts=coverage(view)
    packet=dict(race_id=rid,date=date,race_mode=mode,observed_at=datetime.now(timezone.utc).isoformat(),horses=entries)
    return packet,dict(status="ok",slots=total,**counts,requests=requests_count+sum(not a.get("cache_hit") for a in audit),
                       cache_hits=sum(bool(a.get("cache_hit")) for a in audit))

def enrich_event(event,mode="all",*,on_progress=None,collector=collect,headers=None,timeout=8,cache=None):
    """Sequential race processing; per-race provider pool remains bounded.
    A failed race never discards previously completed races.
    """
    updated=deepcopy(dict(event))
    chosen=[r for r in updated.get("races",[]) if mode=="all" or r.get("race_mode")==mode]
    cache={} if cache is None else cache
    report=[]
    for i,race in enumerate(chosen,1):
        try:
            packet,stats=collector(race,cache,headers=headers,timeout=timeout)
            if packet is not None and packet.get("horses"):
                race[KEY]=packet
        except Exception as exc:
            stats=dict(status="error",error=type(exc).__name__,slots=0)
        report.append(dict(race_id=race.get("race_id"),venue=race.get("venue"),**stats))
        if on_progress:on_progress(i,len(chosen),race,report[-1])
    return updated,report
