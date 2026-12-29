"""Read-only compact history for central/overseas starts in a local field.

An old snapshot may contain the newspaper's dated run and raw position
sequence only in a research shadow. Use observed fields, never scores or
predicted positions. The current NAR race does not make a prior JRA ID a
calendar-coded ID. Overseas starts without IDs require the original dated
slot and identical condition, plus independent newspaper evidence.
"""
from collections.abc import Mapping
from copy import deepcopy
import re
from .candidate_profile import day
from .game_ui_frames import normalize_name, _identity_value, _known, _fill_class_fields
from .past_race_date import VENUES
from .past_finish_margin import finish_margin
from .past_corner_slots import parse as parse_slots
from .youth_past_evidence import parse_head_count
from .running_evidence import _runs, _finish


def _id(r):
    value = str(r.get("race_id") or "")
    return value if re.fullmatch(r"20\d{10}", value) else None


def _match(a, b, fields, *, required=True):
    for k in fields:
        x, y = _identity_value(a,k), _identity_value(b,k)
        if (required and (x is None or y is None)) or (x is not None and y is not None and x != y):
            return False
    return True


def _one(seq, predicate):
    hits = [r for r in seq if isinstance(r, Mapping) and predicate(r)]
    return hits[0] if len(hits) == 1 else None


def _shadow_run(run, source, structured, cutoff):
    audit=structured.get("audit") or {}
    paper=audit.get("newspaper") or {}
    saved=audit.get("saved") or {}
    label=run.get("label")
    # Some overseas cards omit the race-number suffix; the historic parser
    # then lost the venue even though the literal Data01 still contains it.
    header=(paper.get("raw") or {}).get("Data01") or ""
    m=re.fullmatch(r"(\d{1,2}/\d{1,2})\s+([^\s\d]+)(?:\s+\d+R)?",str(header).strip())
    if not _id(paper) and not paper.get("venue") and m:
        paper=dict(paper,venue=m[2])
    if (source.get("source")!="saved_newspaper_past_block" or paper.get("source")!="newspaper_past_block"
            or paper.get("identity_conflict") or audit.get("field_conflicts")
            or source.get("label")!=label or paper.get("label")!=label or saved.get("label")!=label
            or not _match(source,paper,("venue","surface","distance","finish"))):
        return None
    when=day(run.get("date"))
    if not when or when>=cutoff or str(source.get("date")) not in (when.strftime("%m/%d"),when.isoformat()) or not m or m[1]!=when.strftime("%m/%d") or m[2]!=paper.get("venue"):
        return None
    if not _match(run,paper,("surface","distance")):
        return None
    rid=_id(paper)
    if rid:
        if (_id(run)!=rid or _id(saved)!=rid or VENUES.get(rid[4:6])!=paper.get("venue")
                or day(paper.get("date"))!=when
                or not _match(run,paper,("venue","finish")) or not _match(saved,paper,("venue","surface","distance","finish"))):
            return None
        conflicts=set(audit.get("identity_conflicts") or [])
        if conflicts:
            # Only the known JRA meeting/day-as-calendar legacy error is
            # acceptable; the explicit newspaper month/day independently
            # agrees with the already-corrected display date.
            legacy=day(f"{rid[:4]}-{rid[6:8]}-{rid[8:10]}")
            if conflicts!={"date"} or not legacy or day(saved.get("date"))!=legacy:
                return None
        elif day(saved.get("date"))!=when:
            return None
    else:
        # No ID for overseas cards. Recover only the exact existing dated
        # slot, never invent an ID/year or a missing index.
        from .class_index_context import NAR_CLASSES
        if (_id(run) or _id(saved) or day(saved.get("date"))!=when or paper.get("date")
                or audit.get("identity_conflicts") or paper.get("venue") in set(VENUES.values())|set(NAR_CLASSES)
                or not _match(saved,paper,("surface","distance"))
                or not _match(run,paper,("venue","finish"),required=False)
                or not _match(saved,paper,("venue","finish"),required=False)
                or not paper.get("race_name") or not paper.get("horse_id")):
            return None
    finish=_finish(paper.get("finish"))
    if not finish:
        return None
    heads=parse_head_count(paper.get("head_count"),finish)
    if heads is not None and heads!=parse_head_count(source.get("head_count"),finish):
        return None
    extra=dict(run)
    # Explicit newspaper values, without modifying a stored numeric index.
    if not rid:
        extra.update(venue=paper["venue"],finish=f"{finish}着",race_name=paper["race_name"],mixed_newspaper_overseas=True)
    for k,v in (("class_grade_raw",paper.get("race_grade") or paper.get("class_badge_raw")),
                ("class_raw",paper.get("race_data2")),("past_head_count",heads)):
        if not _known(extra.get(k)) and _known(v):extra[k]=v
    margin=finish_margin(source.get("margin"),finish)
    if finish_margin(extra.get("finish_margin"),finish) is None and margin is not None:
        extra["finish_margin"]=margin
    # Older shadow flattened the nested explicit start incident '出';
    # removing only that standalone note recovers the four published slots.
    raw=source.get("passing_order")
    if isinstance(raw,str):
        tokens=raw.split()
        if len(tokens)==5 and tokens.count("出")==1:
            raw=" ".join(t for t in tokens if t!="出")
    slots=parse_slots(raw,heads)
    if slots is not None and heads is not None:
        from .past_corner_slots import observed
        old=observed(extra)
        proposed=dict(extra,past_corner_slots=slots)
        if not extra.get("past_corner_slots_conflict") and not old and observed(proposed):
            extra["past_corner_slots"]=slots
    return extra


def capture_history(html, rid, names, date):
    """Existing verified newspaper reader + explicitly ID-less overseas slots.

    Foreign data has month/day only here; it is not given a year until the
    saved current horse's dated slot independently supplies it.
    """
    from bs4 import BeautifulSoup
    from urllib.parse import urlparse, parse_qs
    from .game_ui_frames import newspaper_class_history
    from .class_index_context import NAR_CLASSES
    from .past_clock_evidence import clock, early3f, pace, going
    from .youth_past_evidence import parse_late3f
    from .past_finish_margin import short_note
    if not html or not day(date):
        return {}
    parsed,_=newspaper_class_history(html,rid,names,date,display_rank=True)
    domestic={no:matches for no,rows in parsed.items()
              if (matches:=[r for r in rows if _id(r) and VENUES.get(_id(r)[4:6])==r.get("venue")])}
    soup=BeautifulSoup(html,"html.parser")
    ids=set()
    for n in soup.select('link[rel="canonical"],meta[property="og:url"]'):
        url=urlparse(n.get("href") or n.get("content") or "")
        if url.hostname in ("nar.netkeiba.com","race.netkeiba.com"):
            ids.update(parse_qs(url.query).get("race_id",[]))
    if ids!={str(rid)}:
        return {}
    for no,name in names.items():
        no=str(no)
        blocks=[b for b in soup.select("dl.HorseList") if b.select_one("dt.Waku_Horse")
                and normalize_name(b.select_one("dt.Waku_Horse").get_text())==no]
        if len(blocks)!=1:
            continue
        block=blocks[0]
        hn=block.select_one("dt.HorseName a")
        if not hn or normalize_name(hn.get_text())!=normalize_name(name):
            continue
        for label,past in zip(("前走","2走前","3走前"),block.select(".Past_Wrapper li.Past")[:3]):
            if any(re.search(r"(?:/race/|race_id=)20\d{10}",a.get("href","")) for a in past.select("a[href]")):
                continue
            def t(sel):
                n=past.select_one(sel)
                return n.get_text(" ",strip=True) if n else ""
            m=re.fullmatch(r"(\d{1,2}/\d{1,2})\s+([^\s\d]+)(?:\s+\d+R)?",t(".Data01"))
            cond=re.fullmatch(r"(芝|ダ|障)\s*(\d{3,4})",t(".Data09"))
            finish=_finish(t(".Data04 .Num"))
            if not m or not cond or not finish or m[2] in set(VENUES.values())|set(NAR_CLASSES) or not t(".RaceName"):
                continue
            heads=parse_head_count(t(".Data05"),finish)
            slots=parse_slots(["".join(c.find_all(string=True,recursive=False)).strip()
                for c in past.select(".Data20 .Corner")],heads)
            fact=dict(label=label,month_day=m[1],venue=m[2],surface=cond[1],distance=int(cond[2]),
                finish=finish,race_name=t(".RaceName"),past_head_count=heads,
                finish_time=clock(t(".Data12")),past_early3f_seconds=early3f(t(".Data19")),
                past_late3f_seconds=parse_late3f(t(".Data21")),past_going=going(t(".Data11")),
                past_pace=pace(t(".Data13")),finish_margin=finish_margin(t(".Data23"),finish),
                past_newspaper_comment=short_note(t(".Data24")),source="newspaper_past_block")
            if slots is not None and heads is not None:
                fact["past_corner_slots"]=slots
            domestic.setdefault(no,[]).append(fact)
    return domestic


def combine_histories(old,new,date):
    """Merge domestic dated data; retain unique foreign slots separately."""
    from .game_ui_frames import merge_class_history
    old=[r for r in old or [] if isinstance(r,Mapping)]
    new=[r for r in new or [] if isinstance(r,Mapping)]
    merged=merge_class_history([r for r in old if day(r.get("date"))],
                               [r for r in new if day(r.get("date"))],date)
    # If the same foreign label is supplied twice with conflicting evidence,
    # withhold it instead of selecting by upload order.
    for label in ("前走","2走前","3走前"):
        hits=[r for r in old+new if r.get("month_day") and r.get("label")==label]
        if hits and all(x==hits[0] for x in hits):
            merged.append(hits[0])
    return merged


def attach(view, debug, rid, date, *, newspaper_history=None):
    """Attach reference-only copy; no model, mark, summary or archive changes."""
    cutoff=day(date)
    if not cutoff:
        return view
    packet=(debug or {}).get("nar_newspaper_v2_input_enriched_shadow") or {}
    if not isinstance(packet,Mapping):packet={}
    packet_ok=(packet.get("race_id")==str(rid) and packet.get("race_mode")=="nar")
    source_horses=packet.get("horses") or [] if packet_ok else []
    if not isinstance(source_horses,list):source_horses=[]
    out=[]
    for h in view:
        if h.get("mode")!="nar":
            out.append(h);continue
        no=str(h.get("no"))
        horse=_one(source_horses,lambda x: str(x.get("horse_no"))==no)
        if horse and normalize_name(horse.get("horse_name"))!=normalize_name(h.get("name")):
            horse=None
        past=horse.get("recent_runs") or [] if horse else []
        structured=horse.get("structured_recent_runs") or [] if horse else []
        supplied=(newspaper_history or {}).get(no) or []
        if not isinstance(supplied,(list,tuple)):supplied=[]
        updates={}
        for run in _runs(h):
            label=run["label"]
            src=_one(past,lambda x:x.get("label")==label)
            st=_one(structured,lambda x:(x.get("audit") or {}).get("newspaper",{}).get("label")==label)
            enriched=_shadow_run(run,src,st,cutoff) if src and st else None
            base=enriched or run
            # Saved newspaper HTML route already checked current race and horse
            # identity. A domestic historical ID and all explicit fields must
            # still agree before applying its original short comment/clock.
            extra=_one(supplied,lambda x: _id(x) and _id(x)==_id(base)
                       and VENUES.get(_id(x)[4:6])==x.get("venue")
                       and day(x.get("date"))==day(base.get("date"))
                       and _match(x,base,("venue","surface","distance","finish")))
            if extra:
                enriched=_fill_class_fields(base,extra)
            elif base.get("mixed_newspaper_overseas"):
                when=day(base.get("date"))
                foreign=_one(supplied,lambda x: not _id(x) and x.get("label")==label
                    and when and x.get("month_day")==when.strftime("%m/%d")
                    and _match(x,base,("venue","surface","distance","finish"))
                    and x.get("race_name")==base.get("race_name"))
                if foreign:
                    enriched=_fill_class_fields(base,dict(foreign,date=str(when)))
            if enriched and enriched!=run:
                updates[label]=enriched
        out.append(dict(h,mixed_newspaper_display_runs=updates) if updates else h)
    return out


def presentation(h,row):
    """Only the per-run display gets enriched; original table/marks remain."""
    updates=h.get("mixed_newspaper_display_runs") or {}
    if not updates:
        return h,row
    facts=deepcopy(h.get("explorer_facts") or {})
    facts["runs"]=[updates.get(r.get("label"),r) for r in facts.get("runs",[])]
    facts["saved_class_history"]=[next((x for x in updates.values() if x.get("date")==r.get("date")
        and _match(x,r,("venue","surface","distance","finish","race_id"),required=False)), r)
        for r in facts.get("saved_class_history",[])]
    from .race_explorer_columns import _past_class
    shown=dict(row)
    for key,label in (("run_old","3走前"),("run_middle","2走前"),("run_latest","前走")):
        r=updates.get(label)
        if r:
            shown[key+"_finish"]=f'{_finish(r.get("finish"))}着'
            shown[key+"_margin"]=finish_margin(r.get("finish_margin"),r.get("finish"))
            cls=_past_class(r,"nar")
            if not cls and not _id(r) and r.get("class_grade_raw") in ("G1","G2","G3"):
                cls=r["class_grade_raw"]
            shown[key+"_class"]=cls or shown.get(key+"_class")
            shown[key+"_date"]=r.get("date")
    # Remove the supplemental key so nested calls are idempotent.
    return dict(h,explorer_facts=facts,mixed_newspaper_display_runs={}),shown
