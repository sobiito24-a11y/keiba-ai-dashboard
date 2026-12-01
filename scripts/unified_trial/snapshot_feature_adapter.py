"""Reproduce the four audited snapshot features for unified trial V1.

No result/odds input, new score computation, or production wiring.
Class-reference features must be supplied from the independently reproduced
historical reference pipeline, not substituted with missing values.
"""
from datetime import date
from math import isfinite
from statistics import mean, pstdev
import re

VENUES = dict(zip((f"{i:02}" for i in range(1,11)),
    ("札幌","函館","福島","新潟","東京","中山","中京","京都","阪神","小倉")))
VENUES.update({"30":"門別","35":"盛岡","36":"水沢","42":"浦和","43":"船橋",
    "44":"大井","45":"川崎","46":"金沢","47":"笠松","48":"名古屋",
    "50":"園田","51":"姫路","54":"高知","55":"佐賀","65":"帯広"})
FEATURES = ("ability_z","course_top","course_start","history_known")

def _day(value):
    try:
        return date.fromisoformat(str(value))
    except (TypeError,ValueError):
        return None

def _distance(value):
    try:
        return int(str(value).removesuffix("m"))
    except (TypeError,ValueError):
        return None

def _number(value):
    if value is None or isinstance(value,bool):
        return None
    try:
        value=float(value)
        return value if isfinite(value) else None
    except (TypeError,ValueError):
        return None

def _by_no(rows,key):
    out={}
    for r in rows:
        n=int(r[key])
        if n<=0 or n in out:
            raise ValueError("duplicate or invalid runner")
        out[n]=r
    return out

def snapshot_features(race):
    rid=str(race["race_id"])
    today=_day(race["date"])
    venue=race["venue"]
    target=(venue,race["surface"],_distance(race["distance"]))
    if not re.fullmatch(r"20\d{10}",rid) or VENUES.get(rid[4:6])!=venue or not today or not all(target):
        raise ValueError("race identity or condition unknown")
    m=race["mobile_snapshot"]
    model=m["independent_ai_v3"]
    if model.get("model_id")!="independent_ai_v3_20261012_beta1" or model.get("origin")!="new_prediction":
        raise ValueError("unexpected baseline model or origin")
    if str(model.get("race_id"))!=rid or str(model["input"].get("race_id"))!=rid:
        raise ValueError("baseline race mismatch")
    baseline=_by_no([h for h in model["input"]["horses"] if not h.get("known_withdrawn")],"horse_no")
    horses=_by_no(m["horses"],"horse_no")
    saved=_by_no(model["horses"],"horse_no")
    raw=_by_no(race["prediction_result"]["overall_table"]["records"],"馬番")
    if len(baseline)<=3 or not set(baseline)==set(saved) or not set(baseline)<=set(horses)&set(raw):
        raise ValueError("incomplete field")
    values=[v for h in baseline.values() if (v:=_number(h.get("pure"))) is not None]
    if not values:
        raise ValueError("pure ability absent")
    center,scale=mean(values),max(pstdev(values),1)
    output=[]
    for no, h in sorted(baseline.items()):
        name=h["name"]
        if name!=horses[no].get("horse_name") or name!=saved[no].get("name") or name!=raw[no].get("馬名"):
            raise ValueError("horse identity mismatch")
        pure=_number(h.get("pure"))
        histories=horses[no].get("recent_races",[])
        if len(histories)>3:
            raise ValueError("unexpected history count")
        raw_history={}
        for past in raw[no].get("_past_runs",[]):
            label=past.get("label")
            if label in raw_history:
                raise ValueError("duplicate history label")
            raw_history[label]=past
        seen=set()
        known=starts=top=0
        excluded=[]
        for past in histories:
            label=past.get("label")
            when=_day(past.get("date"))
            condition=(past.get("venue"),past.get("surface"),_distance(past.get("distance")))
            prev_id=str(raw_history.get(label,{}).get("race_id") or "")
            identified=VENUES.get(prev_id[4:6]) if re.fullmatch(r"20\d{10}",prev_id) else None
            finish=re.fullmatch(r"([1-9]\d?)(?:着)?",str(past.get("finish","")))
            if not identified or identified!=condition[0] or not when or when>=today or not all(condition) or not finish or prev_id in seen:
                excluded.append(label)
                continue
            seen.add(prev_id)
            known+=1
            if condition==target:
                starts+=1
                top+=int(finish[1])<=3
        p=_number(saved[no].get("place"))
        if p is None or not 0<=p<=1:
            raise ValueError("invalid baseline score")
        output.append(dict(race_id=rid,no=no,name=name,p=p,
            ability_z=None if pure is None else (pure-center)/scale,
            course_top=top,course_start=starts,history_known=known,
            excluded_history=excluded,
            class_features_status="未接続：学習時と同一の基準分布を要確認"))
    return output
