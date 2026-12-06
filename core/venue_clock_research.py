"""Venue/pace/going research. Descriptive tables and offline trials only.

Input rows are dated factual observations. An exact-class reference and a
class-mixed descriptive reference are deliberately different populations.
No official prediction, ranking, grade or odds is mutated.
"""
from collections import Counter, defaultdict
from datetime import datetime, date, timedelta
from math import isfinite
from statistics import median, mean, correlation
import re

from .past_clock_reference import day, key as exact_key, course_layout
from .past_clock_evidence import facts, seconds
from .class_index_context import display_past_class, JRA_VENUES, NAR_CLASSES
from .game_ui_frames import normalize_name
from .youth_past_evidence import positive_integer
from .display_evidence_review import timestamp, _prestart_observation

VERSION="venue-clock-research-v2"
MIN_RACES=10
MIN_DAY_RACES=3


def broad_key(run):
    f=facts(run)
    venue=str(run.get("venue") or "").removesuffix("競馬場").strip()
    surface={"芝":"芝","ダ":"ダ","ダート":"ダ"}.get(run.get("surface"))
    distance=positive_integer(str(run.get("distance") or "").removesuffix("m"))
    layout=course_layout(run.get("past_turn"))
    if venue not in JRA_VENUES and venue not in NAR_CLASSES:return None
    if not venue or not surface or not distance or distance<=600 or not layout or not f["past_going"] or not f["past_pace"]:
        return None
    return (venue,surface,distance,layout,f["past_going"],f["past_pace"])


def observation(raw, name, cutoff, observed_at=None):
    """Observed source facts only, not current forecast or imputed values."""
    d=day(raw.get("date") or raw.get("run_date"))
    rid=str(raw.get("race_id") or "")
    name=normalize_name(name)
    f=facts(raw)
    finish=positive_integer(raw.get("finish"))
    heads=positive_integer(raw.get("past_head_count"))
    broad=broad_key(raw)
    t=seconds(f["finish_time"])
    late=f["past_late3f_seconds"]
    if not (d and cutoff and d<cutoff and rid[:4]==str(d.year)
            and re.fullmatch(r"20\d{10}",rid) and name and broad and finish and heads
            and finish<=heads<=40 and t and late and 0<late<t):
        return None
    run=dict(raw)
    if not run.get("class_context"):
        run["class_context"]=display_past_class(run)
    exact=exact_key(run)
    # Historical venue identifies the historical jurisdiction, not the
    # jurisdiction of the future card containing this horse.
    return dict(race_id=rid,name=name,day=d,mode="jra" if broad[0] in JRA_VENUES else "nar",
                broad=broad,exact=exact,finish=finish,heads=heads,time=t,late=late,
                corner=f["past_corner4"],observed_at=observed_at)


def deduplicate(rows):
    grouped=defaultdict(list)
    for r in rows:
        grouped[r["race_id"],r["name"]].append(r)
    out=[];bad=set()
    for (rid,name),rs in grouped.items():
        if any(len({r[k] for r in rs if r[k] is not None})>1 for k in
               ("day","broad","exact","finish","heads","time","late","corner")):
            bad.add(rid);continue
        # Keep earliest source intact; do not fill it from a later observation.
        chosen=min(rs,key=lambda r:(r["observed_at"] is None,
                                    r["observed_at"].isoformat() if r["observed_at"] else ""))
        out.append(chosen)
    return [r for r in out if r["race_id"] not in bad],len(bad)


def collect(races):
    rows=[];counts=Counter()
    for race in races:
        cutoff=day(race.get("date"))
        names={str(h.get("horse_no")):normalize_name(h.get("horse_name")) for h in race.get("horses",[])}
        pr=race.get("prediction_result") or {}
        for h in (pr.get("overall_table") or {}).get("records",[]):
            no=str(h.get("馬番") or h.get("horse_no") or "")
            name=normalize_name(h.get("馬名") or h.get("horse_name"))
            if not name or names.get(no)!=name:continue
            for raw in h.get("_display_class_history") or []:
                counts["seen"]+=1
                row=observation(raw,name,cutoff)
                if row:rows.append(row)
        for h in (race.get("display_evidence_v1") or {}).get("observations",[]):
            no=str(h.get("horse_no"));name=normalize_name(h.get("horse_name"))
            if not name or names.get(no)!=name or str(h.get("race_id"))!=str(race.get("race_id")):continue
            observed=timestamp(h.get("observed_at"))
            for raw in h.get("past_runs") or []:
                counts["seen"]+=1
                row=observation(raw,name,cutoff,observed)
                if row:rows.append(row)
    rows,bad=deduplicate(rows)
    counts.update(unique=len(rows),conflicting_races=bad,exact_known=sum(r["exact"] is not None for r in rows))
    return rows,dict(counts)


def race_groups(rows):
    g=defaultdict(list)
    for r in rows:g[r["race_id"]].append(r)
    return [rs for rs in g.values()
            if len({(r["day"],r["broad"],r["heads"]) for r in rs})==1]


def podiums(rows, kind="exact"):
    for rs in race_groups(rows):
        p=[r for r in rs if r["finish"]<=3]
        if sorted(r["finish"] for r in p)!=[1,2,3]:continue
        if len({r["name"] for r in p})!=3:continue
        if kind=="exact" and (None in {r["exact"] for r in rs} or len({r["exact"] for r in rs})!=1):continue
        yield p


def summarize(rows, cutoff, *, kind="exact", observed_before=None, min_races=MIN_RACES, ignore_pace=False):
    if kind not in ("exact","broad") or not isinstance(cutoff,date):raise ValueError("Invalid scope")
    eligible=[r for r in rows if r["day"]<cutoff and
              (observed_before is None or (r["observed_at"] and r["observed_at"]<observed_before))]
    b=defaultdict(list)
    for p in podiums(eligible,kind):
        k=p[0][kind]
        if ignore_pace:k=k[:-1]
        b[k].append(p)
    out={}
    for k,groups in b.items():
        rr=[r for g in groups for r in g]
        t=median(r["time"] for r in rr);l=median(r["late"] for r in rr)
        out[k]=dict(races=len(groups),horses=len(rr),
                    time_median=t if len(groups)>=min_races else None,
                    late_median=l if len(groups)>=min_races else None,
                    time_scale=max(.3,1.4826*median(abs(r["time"]-t) for r in rr)),
                    late_scale=max(.2,1.4826*median(abs(r["late"]-l) for r in rr)))
    return out


def venue_table(rows, cutoff):
    # Broad tables are descriptive, including small samples; NOT scored.
    out=[]
    for kind in ("broad","exact"):
        for k,v in sorted(summarize(rows,cutoff,kind=kind,min_races=1).items(),key=lambda x:str(x[0])):
            out.append(dict(scope="class_age_mixed_reference" if kind=="broad" else "exact_class_research",
                            condition=k,**v,qualified=v["races"]>=MIN_RACES and kind=="exact"))
    return out


def corner_report(rows):
    """Within-race contrast, one vote per race, selected history sample."""
    groups=defaultdict(list)
    for rs in race_groups(rows):
        front=[];back=[]
        for r in rs:
            if not r["corner"] or r["heads"]<=1:continue
            relative=(r["corner"]-1)/(r["heads"]-1)
            if relative<=1/3:front.append(r)
            elif relative>=2/3:back.append(r)
        if front and back:
            groups[rs[0]["mode"],rs[0]["broad"][0],rs[0]["broad"][-1]].append(
                (mean(r["late"] for r in back)-mean(r["late"] for r in front),
                 mean(r["finish"] for r in back)-mean(r["finish"] for r in front)))
    return [dict(mode=m,venue=v,pace=p,races=len(a),back_minus_front_late=median(x[0] for x in a),
                 back_minus_front_finish=median(x[1] for x in a))
            for (m,v,p),a in sorted(groups.items())]


def day_adjustments(rows, cutoff, observed_before=None):
    """Retrospective same-day track offset. Never include the target race.

    Other races from that historical day must be observable before the
    current forecast, and each uses its own *earlier-date* exact baseline.
    """
    eligible=[r for r in rows if r["day"]<cutoff and
              (observed_before is None or (r["observed_at"] and r["observed_at"]<observed_before))]
    by_day=defaultdict(list);cache={}
    for p in podiums(eligible):
        r=p[0];d=r["day"];k=r["exact"]
        if d not in cache:cache[d]=summarize(eligible,d)
        base=cache[d].get(k,{})
        if base.get("time_median") is None:continue
        # Same surface/layout/going, scale total offset per kilometre.
        venue,surface,dist,layout,going,_=r["broad"]
        group=(d,venue,surface,layout,going)
        by_day[group].append((r["race_id"],(median(x["time"] for x in p)-base["time_median"])*1000/dist))
    return by_day


def day_offset(row, offsets):
    venue,surface,dist,layout,going,_=row["broad"]
    other=[v for rid,v in offsets.get((row["day"],venue,surface,layout,going),[]) if rid!=row["race_id"]]
    return median(other)*dist/1000 if len(other)>=MIN_DAY_RACES else None


def feature(row, base, offset=None):
    if not base or base.get("time_median") is None:return None
    # Positive means faster than reference. Day adjustment is available
    # for overall time only; late 3F receives no invented daily offset.
    d=base["time_median"]-row["time"]
    l=base["late_median"]-row["late"]
    return dict(time_delta=d,late_delta=l,time_z=d/base["time_scale"],late_z=l/base["late_scale"],
                day_delta=d+offset if offset is not None else None,
                day_z=(d+offset)/base["time_scale"] if offset is not None else None)


def safe_corr(a,b):
    if len(a)<3:return None
    try:return correlation(a,b)
    except (ValueError,ZeroDivisionError):return None


def compare(races, rows):
    """Strict outcome review with complete result fields and pre-start evidence.

    Candidate offsets are fixed hypotheses, not learned on these outcomes.
    Only common complete-coverage races are compared for each candidate.
    """
    from .race_result_review import KEY,identity,validate
    from .independent_ai_sabcd import _source_is_prestart,_name
    from .race_explorer_trial_audit import verified_place_audit
    from .sabcd_fixed_candidate import coherent_scores,grade
    from math import log,exp
    counts=Counter();metrics=defaultdict(list);correlations=defaultdict(list)
    for race in sorted(races,key=lambda r:str(r.get("date"))):
        rid,mode,names=identity(race);counts[mode,"races"]+=1
        if KEY not in race:counts[mode,"missing_results"]+=1;continue
        actual=validate(race,race[KEY])["runners"]
        if len(actual)!=len(names) or any(r["finish"] is None for r in actual):
            counts[mode,"incomplete_results"]+=1;continue
        result={r["horse_no"]:r["finish"] for r in actual if type(r["finish"]) is int}
        if not {1,2,3}.issubset(result.values()):continue
        pr=race.get("prediction_result") or {};pred=(pr.get("debug_info") or {}).get("independent_ai_v3") or {}
        if not _source_is_prestart(pred,mode,rid):counts[mode,"unverified_prediction"]+=1;continue
        packet=pred["input"];post=timestamp(packet["post_time"]);target=day(race.get("date"))
        src={str(h["horse_no"]):(_name(h.get("name")),h.get("place")) for h in pred.get("horses",[])}
        ins={str(h["horse_no"]):h for h in packet.get("horses",[])}
        if set(src)!=set(names) or set(ins)!=set(names) or any(src[n][0]!=names[n] for n in names) or not verified_place_audit(pred,ins,src):
            counts[mode,"unverified_prediction"]+=1;continue
        age_header=str((pr.get("race_info") or {}).get("race_data2") or "").translate(str.maketrans("２３","23"))
        age="2yo" if re.search(r"サラ系\s*2歳(?!以上|上)",age_header) else "older" if re.search(r"サラ系\s*(?:3歳|4歳|一般)",age_header) else "unknown"
        # Build reference from observations available before this forecast.
        # The trial is a separate pre-start update, not a claim that the
        # historical model saw these observations at its generation time.
        before=post
        if not target or not before:continue
        available=[r for r in rows if r["observed_at"] and r["observed_at"]<before]
        offsets=day_adjustments(available,target,before)
        by_no={};cache={}
        for no in result:
            ob=_prestart_observation(race.get("display_evidence_v1") or {},no,names[no],pred,post)
            obs=timestamp(ob.get("observed_at"))
            if not obs or obs>=before:continue
            run_features=[]
            runs=sorted(ob.get("past_runs") or [],key=lambda r:str(r.get("run_date") or ""),reverse=True)[:3]
            for raw in runs:
                row=observation(raw,names[no],target,obs)
                if not row or not row["exact"]:continue
                d=row["day"]
                if d not in cache:cache[d]=(summarize(available,d),summarize(available,d,ignore_pace=True))
                base,plain=cache[d]
                f=feature(row,base.get(row["exact"]),day_offset(row,offsets))
                f0=feature(row,plain.get(row["exact"][:-1]))
                if f and f0:run_features.append(dict(f,plain_z=f0["time_z"]))
            if not run_features:continue
            by_no[no]={k:mean(f[k] for f in run_features if f[k] is not None)
                       for k in ("time_z","late_z","plain_z","day_z")
                       if any(f[k] is not None for f in run_features)}
        counts[mode,"matched_horses"]+=len(by_no)
        counts[mode,"eligible_horses"]+=len(result)
        if set(by_no)!=set(result) or len(result)<=3:continue
        pure={n:ins[n].get("pure") for n in result}
        if not all(type(x) in (int,float) and isfinite(x) for x in pure.values()):continue
        order=list(result)
        for candidate in ("time_z","late_z","plain_z","day_z"):
            if any(candidate not in by_no[n] for n in order):continue
            x=[by_no[n][candidate] for n in order];y=[pure[n] for n in order]
            c=safe_corr(x,y)
            if c is not None:correlations[mode,age,candidate].append(c)
            # Remove the within-race linear overlap with pure ability.
            mx,my=mean(x),mean(y);den=sum((v-my)**2 for v in y)
            beta=sum((a-mx)*(b-my) for a,b in zip(x,y))/den if den>0 else 0.
            residual=[a-mx-beta*(b-my) for a,b in zip(x,y)]
            p=[min(1-1e-6,max(1e-6,float(src[n][1]))) for n in order]
            def adjusted(q,r):
                z=log(q/(1-q))+.25*max(-2,min(2,r))
                return 1/(1+exp(-max(-25,min(25,z))))
            variants={"baseline":p,"clock_residual":[adjusted(q,r) for q,r in zip(p,residual)]}
            for label,values in variants.items():
                coherent=coherent_scores(values)
                top=sorted(range(len(order)),key=lambda i:(-values[i],int(order[i])))[:5]
                outcomes=[int(result[n]<=3) for n in order]
                grades=Counter()
                for value,outcome in zip(coherent,outcomes):
                    grades[grade(value,mode),outcome]+=1
                metrics[mode,age,str(race["date"]),candidate,label].append(dict(n=len(order),captured=sum(outcomes[i] for i in top),
                     podium=sum(outcomes),brier=sum((a-b)**2 for a,b in zip(coherent,outcomes)),grades=grades))
    output=[]
    for (m,a,d,c,label),rs in sorted(metrics.items()):
        n=sum(r["n"] for r in rs);g=Counter()
        for r in rs:g.update(r["grades"])
        output.append(dict(mode=m,age=a,date=d,candidate=c,method=label,races=len(rs),n=n,
                           captured=sum(r["captured"] for r in rs),podium=sum(r["podium"] for r in rs),
                           brier=sum(r["brier"] for r in rs)/n,grades=[dict(grade=k,n=g[k,0]+g[k,1],top3=g[k,1]) for k in "SABCD"]))
    return dict(coverage=[dict(mode=m,item=k,n=n) for (m,k),n in sorted(counts.items())],
                correlations=[dict(mode=m,age=a,candidate=c,races=len(v),median_correlation=median(v)) for (m,a,c),v in sorted(correlations.items())],
                comparisons=output)


def report(races):
    rows,coverage=collect(races)
    cutoff=max((day(r.get("date")) for r in races if day(r.get("date"))),default=date.min)
    if cutoff<date.max:cutoff+=timedelta(days=1)
    return dict(version=VERSION,coverage=coverage,venue_references=venue_table(rows,cutoff),
                corner=corner_report(rows),outcomes=compare(races,rows))
