"""2yo research-only comparison. Never modifies production grades or scores.

The candidate weights were explored on 2026-12-05 and must be tested
on subsequent independent dates. Saved Model B history is supplementary;
its acquisition timing must not be confused with prediction timing.
"""
from collections import Counter, defaultdict
from datetime import date
import math
import re
import unicodedata

from .display_evidence_review import timestamp
from .independent_ai_sabcd import _source_is_prestart, _name
from .independent_ai import digest
from .model_b import digest as b_digest
from .race_result_review import KEY as RESULT_KEY, validate, identity

VERSION = "youth-reference-20261206-v1"
WEIGHTS = {"baseline": 0., "last_light": .25, "last_medium": .5, "last_strong": 1.}


def race_type(race):
    """Only an explicitly age-restricted race, not merely an individual 2yo."""
    info = (race.get("prediction_result") or {}).get("race_info") or {}
    header = unicodedata.normalize("NFKC", str(info.get("race_data2") or ""))
    if not re.search(r"サラ系\s*2歳(?!以上|上|[0-9])", header):
        return None
    if race.get("race_mode") != "jra":
        return "nar_youth"
    if "新馬" in header:
        return "newcomer"
    if "未勝利" in header:
        return "maiden"
    if "1勝クラス" in header:
        return "one_win"
    return "other_youth"


def last_finish(runs, target):
    """Do not substitute second-most-recent result for unknown latest finish."""
    if not isinstance(runs, list):
        return None
    if not runs:
        return None
    matches = [r for r in runs if r.get("label") == "前走"]
    if len(matches) != 1:
        return None
    r = matches[0]
    try:
        when = date.fromisoformat(str(r.get("date")))
        if when >= target:
            return None
        if any(date.fromisoformat(str(x.get("date"))) > when for x in runs):
            return None
    except (TypeError, ValueError):
        return None
    m = re.fullmatch(r"([1-9]\d*)着?", str(r.get("finish") or ""))
    return int(m[1]) if m else None


def candidates(place, finish, index_count):
    """Finite relative scores only; not a calibrated place probability."""
    if isinstance(place, bool) or not isinstance(place, (int,float)) or not math.isfinite(place) or not 0 <= place <= 1:
        raise ValueError("Invalid place value")
    p = min(1-1e-6, max(1e-6, place))
    logit = math.log(p/(1-p))
    signal = int(type(finish) is int and 1 <= finish <= 3)
    scores = {k: logit+w*signal for k,w in WEIGHTS.items()}
    if type(index_count) is int and index_count >= 0:
        reduced = logit*(.5+.5*min(3,index_count)/3)
        scores.update(shrink_only=reduced, history_medium=reduced+.5*signal)
    return scores


def frozen_inputs(race, *, allow_legacy=False):
    rid, mode, names = identity(race)
    pr = race.get("prediction_result") or {}
    pred = (pr.get("debug_info") or {}).get("independent_ai_v3") or {}
    packet = pred.get("input") or {}
    b = race.get("model_b_prediction") or {}
    if not _source_is_prestart(pred,mode,rid) or digest(packet) != pred.get("input_hash"):
        return None
    from .independent_ai import artifact
    if digest(artifact()) != pred.get("model_hash"):
        return None
    post = timestamp(packet.get("post_time"))
    btime = timestamp(b.get("prediction_at"))
    saved = timestamp(b.get("saved_at"))
    if (b.get("status") != "ready" or b.get("prediction_origin") != "new_prediction"
            or not btime or not saved or not btime <= saved < post
            or b.get("mode") != mode or b.get("generated_before_start") is not True
            or b_digest({k:v for k,v in b.items() if k!="prediction_sha256"}) != b.get("prediction_sha256")):
        return None
    verified = b.get("race_id") == rid and b.get("prestart_inputs_verified") is True
    if not verified and (not allow_legacy or b.get("race_id") not in ("",None,rid)):
        return None
    ps = pred.get("horses") or []
    ins = packet.get("horses") or []
    if len(ps)!=len(names) or len(ins)!=len(names):
        return None
    if any(_name(h.get("name")) != names.get(str(h.get("horse_no"))) for h in ps+ins):
        return None
    if {str(h.get("horse_no")) for h in ps} != set(names) or {str(h.get("horse_no")) for h in ins} != set(names):
        return None
    source = {str(h["horse_no"]): (_name(h["name"]),h.get("place")) for h in ps}
    from .race_explorer_trial_audit import verified_place_audit
    if not verified_place_audit(pred,{str(h["horse_no"]):h for h in ins},source):
        return None
    return pred,b,verified


def review(races, *, allow_legacy=False):
    coverage = Counter()
    stats = defaultdict(lambda: [0,0,0,0,0])
    seen=set()
    for race in races:
        kind = race_type(race)
        if not kind:
            continue
        rid,mode,names = identity(race)
        if rid in seen:
            raise ValueError("duplicate race")
        seen.add(rid)
        coverage[mode,kind,"races"] += 1
        if kind not in ("maiden","one_win"):
            coverage[mode,kind,"unsupported"] += 1
            continue
        frozen = frozen_inputs(race,allow_legacy=allow_legacy)
        if frozen is None:
            coverage[mode,kind,"unverified_inputs"] += 1
            continue
        pred,b,verified = frozen
        if RESULT_KEY not in race:
            coverage[mode,kind,"missing_result"] += 1
            continue
        result=validate(race,race[RESULT_KEY])
        runners=result["runners"]
        if len(runners)!=len(names) or any(r["finish"] is None for r in runners):
            coverage[mode,kind,"incomplete_result"]+=1
            continue
        actual={r["horse_no"]:r["finish"] for r in runners if type(r["finish"]) is int}
        if not {1,2,3}.issubset(actual.values()):
            coverage[mode,kind,"incomplete_result"]+=1
            continue
        target=date.fromisoformat(race["date"])
        scores={}
        for h in pred["horses"]:
            no=str(h["horse_no"])
            runs=(b.get("evidence",{}).get(no) or {}).get("past_runs")
            last=last_finish(runs,target)
            # Only explicit numeric positive historical indices; not imputation.
            n=sum(type(x.get("time_index")) in (int,float) and math.isfinite(x["time_index"])
                  and x["time_index"]>0 for x in runs) if isinstance(runs,list) and runs else None
            scores[no]=candidates(h["place"],last,n)
            coverage[mode,kind,"last_known" if last is not None else "last_unknown"]+=1
        scope="verified" if verified else "retrospective_unverified_acquisition"
        common=set.intersection(*(set(x) for x in scores.values()))
        for method in sorted(common):
            top=sorted(actual,key=lambda n:(-scores[n][method],int(n)))[:5]
            v=stats[scope,mode,kind,race.get("venue",""),method]
            v[0]+=1;v[1]+=sum(actual[n]==1 for n in top);v[2]+=sum(actual[n]<=3 for n in top)
            v[3]+=sum(f==1 for f in actual.values());v[4]+=sum(f<=3 for f in actual.values())
    return dict(version=VERSION,coverage=[dict(mode=m,kind=k,item=i,n=n) for (m,k,i),n in sorted(coverage.items())],
                comparisons=[dict(scope=s,mode=m,kind=k,venue=v,method=a,races=n[0],wins=n[1],
                                  podium=n[2],total_wins=n[3],total_podium=n[4])
                             for (s,m,k,v,a),n in sorted(stats.items())])
