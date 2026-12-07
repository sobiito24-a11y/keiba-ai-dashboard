"""Display-only observation persistence. Never modifies the frozen model."""
from copy import deepcopy
from collections.abc import Mapping

KEY="race_reference_display_v1"


def valid_weight(q, identity):
    from .game_ui_frames import normalize_name
    from .independent_ai_odds import timestamp
    if not isinstance(q,Mapping) or q.get("race_id")!=identity["race_id"] or q.get("mode")!=identity["mode"]:
        return False
    if not timestamp(q.get("retrieved_at")) or not isinstance(q.get("source_url"),str) or type(q.get("prestart_observed")) is not bool:
        return False
    rows=q.get("rows")
    expected={str(h["horse_no"]):normalize_name(h["name"]) for h in identity["horses"]}
    if not isinstance(rows,list) or len(rows)!=len(expected) or any(not isinstance(r,Mapping) for r in rows):
        return False
    if {str(r.get("horse_no")):normalize_name(r.get("name")) for r in rows}!=expected:
        return False
    for r in rows:
        for k in ("current_kg","paired_min_kg","paired_max_kg"):
            v=r.get(k)
            if v is not None and (type(v)!=int or not 250<=v<=750):
                return False
        delta=r.get("change_kg")
        if delta is not None and (type(delta)!=int or not -99<=delta<=99):
            return False
        lo,hi=r.get("paired_min_kg"),r.get("paired_max_kg")
        if lo is not None and hi is not None and lo>hi:
            return False
    return True


def restore(result,race):
    from .race_odds import identity_from_result,state_for
    data=race.get(KEY)
    if not isinstance(data,Mapping) or str(data.get("race_id"))!=str(race.get("race_id")):
        return result
    try:
        identity=identity_from_result(result)
        active=data.get("odds_active")
        if any(q.get("observation_id")==active and q.get("horse_count",0)>0 for q in state_for(result)["history"]):
            result._reference_odds_active=active
        q=data.get("weight")
        if valid_weight(q,identity):
            result._reference_weight=deepcopy(q)
    except (ValueError,KeyError,TypeError,AttributeError):
        pass
    return result


def update_event(event,rid,result):
    from . import race_odds as odds
    prices=getattr(result,"_reference_odds_update",None)
    weight=getattr(result,"_reference_weight_update",None)
    if not prices and not weight:
        return event,False
    try:
        ident=odds.identity_from_result(result)
        if ident["race_id"]!=str(rid):
            return event,False
        matches=[r for r in event.get("races",[]) if str(r.get("race_id"))==str(rid)]
        if len(matches)!=1:
            return event,False
        race=matches[0]
        data=deepcopy(race.get(KEY) or {"race_id":str(rid)})
        old_odds=race.get(odds.KEY)
        new_odds=old_odds
        if prices:
            state=prices["state"]
            history=odds.merge((old_odds or {}).get("history",[]),state.get("history",[]),ident)
            active=prices.get("active")
            if any(q["observation_id"]==active and q.get("horse_count",0)>0 for q in history):
                saved=(old_odds or {}).get("saved",state.get("saved",[]))
                new_odds=dict(schema_version=1,saved=odds.merge([],saved,ident),history=history)
                data["odds_active"]=active
        if valid_weight(weight,ident):
            prior=data.get("weight")
            count=lambda q:sum(r.get("current_kg") is not None for r in (q or {}).get("rows",[]))
            if not valid_weight(prior,ident) or count(weight)>=count(prior):
                data["weight"]=deepcopy(weight)
        if data==race.get(KEY) and new_odds==old_odds:
            return event,False
        if len(data)==1 and new_odds==old_odds:
            return event,False
        patched=dict(race,**{KEY:data})
        if new_odds is not None:
            patched[odds.KEY]=new_odds
        return dict(event,races=[patched if r is race else r for r in event["races"]]),True
    except (ValueError,TypeError,KeyError,AttributeError):
        return event,False
