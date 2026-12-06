"""Historical timing references, never a prediction input.

Only complete 1/2/3 podiums (one observed horse at each rank) are used.
Archive/newspaper observations are a selected sample, not an official
full-results population. Do not deploy these references as model scores.
"""
from collections import Counter, defaultdict
from datetime import date
from statistics import median
from .class_index_reference_research import class_key
from .class_index_context import display_past_class
from .past_clock_evidence import facts, seconds
from .game_ui_frames import normalize_name
from .youth_past_evidence import positive_integer
import re
import unicodedata

VERSION="past-clock-reference-v1"
MIN_RACES=10

def day(value):
    try: return date.fromisoformat(str(value)[:10])
    except (ValueError,TypeError): return None

def course_layout(value):
    raw = re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(value or "")))
    # Preserve rail A/B/C/D and inner/outer courses rather than merging them.
    return raw if re.fullmatch(r"(?:左|右)(?:内|外)?(?:[ABCD])?|直(?:[ABCD])?",raw) else None

def key(run):
    c=class_key(run)
    f=facts(run)
    turn=course_layout(run.get("past_turn"))
    # Do not silently merge different course layouts; unknown is not a key.
    if not c or not f["past_pace"] or not f["past_going"] or not turn:
        return None
    return (*c,turn,f["past_going"],f["past_pace"])

def collect(races):
    rows, conflicts, coverage={},set(),Counter()
    for race in races:
        cutoff=day(race.get("date"))
        names={str(h.get("horse_no")):normalize_name(h.get("horse_name")) for h in race.get("horses",[])}
        pr=race.get("prediction_result") or {}
        records=(pr.get("overall_table") or {}).get("records",[])
        observations=(race.get("display_evidence_v1") or {}).get("observations",[])
        histories=[]
        for h in records:
            no=str(h.get("馬番") or h.get("horse_no") or "")
            name=normalize_name(h.get("馬名") or h.get("horse_name"))
            if name and names.get(no)==name:
                histories.append((name,h.get("_display_class_history") or []))
        for h in observations:
            no=str(h.get("horse_no"))
            name=normalize_name(h.get("horse_name"))
            if name and names.get(no)==name and str(h.get("race_id"))==str(race.get("race_id")):
                histories.append((name,h.get("past_runs") or []))
        for name,runs in histories:
            for raw in runs:
                coverage["seen"]+=1
                when=day(raw.get("run_date") or raw.get("date"))
                rid=str(raw.get("race_id") or "")
                finish=positive_integer(raw.get("finish"))
                if not cutoff or not when or when>=cutoff or not re.fullmatch(r"20\d{10}",rid) or not finish:
                    coverage["invalid_identity"]+=1
                    continue
                run=dict(raw)
                if not run.get("class_context"):
                    run["class_context"]=display_past_class(run)
                k=key(run)
                f=facts(run)
                t=seconds(f["finish_time"])
                late=f["past_late3f_seconds"]
                if k is None or t is None or late is None or not 0<late<t:
                    coverage["missing_exact_condition_or_time"]+=1
                    continue
                identity=(rid,name)
                v=dict(race_id=rid,horse_name=name,day=when,key=k,finish=finish,
                       finish_time=t,late3f=late,early_section=t-late)
                if identity in rows and rows[identity]!=v:
                    conflicts.add(rid)
                else: rows[identity]=v
    output=[v for v in rows.values() if v["race_id"] not in conflicts]
    coverage["conflicting_races"]=len(conflicts)
    coverage["unique_rows"]=len(output)
    return output,dict(coverage)

def complete_podiums(rows):
    groups=defaultdict(list)
    for r in rows: groups[r["race_id"]].append(r)
    output=[]
    for rs in groups.values():
        if len({(r["day"],r["key"]) for r in rs})!=1: continue
        podium=[r for r in rs if r["finish"]<=3]
        if sorted(r["finish"] for r in podium)==[1,2,3] and len({r["horse_name"] for r in podium})==3:
            output.extend(podium)
    return output

def references(rows, cutoff, *, min_races=MIN_RACES):
    if not isinstance(cutoff,date): raise ValueError("Explicit cutoff date required")
    buckets=defaultdict(list)
    for r in complete_podiums(rows):
        if r["day"]<cutoff: buckets[r["key"]].append(r)
    out=[]
    for k,rs in sorted(buckets.items(),key=lambda x:str(x[0])):
        n=len({r["race_id"] for r in rs})
        qualified=n>=min_races
        out.append(dict(condition=k,races=n,horses=len(rs),
                        finish_median=median(r["finish_time"] for r in rs) if qualified else None,
                        late3f_median=median(r["late3f"] for r in rs) if qualified else None,
                        early_section_median=median(r["early_section"] for r in rs) if qualified else None))
    return out

def report(races):
    rows,coverage=collect(races)
    # Each compared start uses only earlier race dates; acquisition timing
    # is not verified, so this is explicitly a retrospective reference.
    dates=sorted({r["day"] for r in rows})
    reference_cache={d:{tuple(r["condition"]):r for r in references(rows,d)} for d in dates}
    comparison=[]
    for r in rows:
        base=reference_cache[r["day"]].get(r["key"],{})
        t=base.get("finish_median")
        late=base.get("late3f_median")
        comparison.append(dict(race_id=r["race_id"],horse_name=r["horse_name"],race_date=r["day"].isoformat(),
                               condition=r["key"],finish_seconds=r["finish_time"],late3f_seconds=r["late3f"],
                               reference_races=base.get("races",0),
                               finish_delta=round(t-r["finish_time"],3) if t is not None else None,
                               late3f_delta=round(late-r["late3f"],3) if late is not None else None))
    coverage["complete_podium_races"]=len({r["race_id"] for r in complete_podiums(rows)})
    coverage["reference_available"]=sum(r["finish_delta"] is not None for r in comparison)
    return dict(version=VERSION,scope="retrospective_newspaper_selected_sample_only",
                min_races=MIN_RACES,coverage=coverage,rows=comparison)
