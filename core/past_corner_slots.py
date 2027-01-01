"""Display-only exact four corner slots from saved newspaper; no guessed alignment."""
from __future__ import annotations
import re
import unicodedata
from .past_clock_evidence import positive_integer
from .youth_past_evidence import parse_head_count


def parse(value, heads=None):
    """Four explicit ordered slots. Two/three points cannot determine 1–4角."""
    if isinstance(value,(list,tuple)):
        values=list(value)
    elif isinstance(value,str):
        text=unicodedata.normalize("NFKC",value).strip()
        values=text.split("-") if re.fullmatch(r"\d+(?:-\d+){3}",text) else re.split(r"\s+",text)
    else:
        return None
    if len(values)!=4:return None
    field=positive_integer(heads)
    out=[]
    for item in values:
        if item is None or str(item).strip() in ("-","－","—","―","–"):
            out.append(None)
            continue
        n=positive_integer(item)
        if n is None or n>40 or (field is not None and n>field):
            return None
        out.append(n)
    return out if any(n is not None for n in out) else None


def observed(run):
    if run.get("past_corner_slots_conflict"):
        return None
    heads=parse_head_count(run.get("past_head_count"),run.get("finish"))
    values=parse(run.get("past_corner_slots"),heads)
    if not values:
        return None
    first=positive_integer(run.get("past_initial_position"))
    four=positive_integer(run.get("past_corner4"))
    # An initial position is the first recorded point, not necessarily
    # the first *corner*. In particular, Kawasaki 900m's official result
    # records 向正面, 3角, 4角, while the saved newspaper records - - 3角 4角.
    # Do not compare 向正面 with the first populated corner (or fill a
    # missing 1/2角 slot with it). If 1角 is explicitly present, retain the
    # existing consistency check; an explicit conflicting 4角 still abstains.
    if (first is not None and values[0] is not None and first!=values[0]) or (four is not None and four!=values[-1]):
        return None
    return values


def overlay_saved_shadow(view, debug_info, target_date):
    """Recover four explicit saved newspaper positions in a display-only copy.

    Old snapshots may have the newspaper's full sequence only in the V2
    structured evidence, not in the compact historical display. Never recover
    from a predicted path or a mismatched horse/date/past race.
    """
    from .candidate_profile import day
    from .game_ui_frames import normalize_name, _same_start
    from .running_evidence import _runs
    from copy import deepcopy
    target = day(target_date)
    if not target or not isinstance(debug_info, dict):
        return view
    indexed={}
    for mode in ("jra","nar"):
        packet=debug_info.get(f"{mode}_newspaper_v2_input_enriched_shadow") or {}
        rows={}
        for h in packet.get("horses") or []:
            if not isinstance(h,dict):
                continue
            no=str(h.get("horse_no") or "")
            rows[no]=h if no not in rows else None
        indexed[mode]=rows
    out=[]
    for h in view:
        horse=indexed.get(h.get("mode"),{}).get(str(h.get("no")))
        if not horse or normalize_name(horse.get("horse_name"))!=normalize_name(h.get("name")):
            out.append(h);continue
        runs={r["label"]:r for r in _runs(h)}
        extras={}
        for src in horse.get("recent_runs") or []:
            if not isinstance(src,dict) or src.get("source")!="saved_newspaper_past_block":continue
            label=src.get("label");run=runs.get(label)
            if not run or run.get("past_corner_slots_conflict"):continue
            date=day(run.get("date"))
            rid=str(run.get("race_id") or "")
            if not date or date>=target or not re.fullmatch(r"20\d{10}",rid):continue
            if str(src.get("date") or "") not in (date.strftime("%m/%d"),date.isoformat()):continue
            candidates=[]
            for item in horse.get("structured_recent_runs") or []:
                if not isinstance(item,dict):continue
                v=item.get("values") or {}
                audit=item.get("audit") or {}
                if audit.get("identity_conflicts") or audit.get("field_conflicts"):continue
                if str(v.get("race_id") or "")!=rid or day(v.get("date"))!=date:continue
                if not _same_start(run,v) or not _same_start(v,src):continue
                candidates.append(v)
            if len(candidates)!=1:continue
            source=candidates[0]
            count=src.get("head_count")
            if count is None or positive_integer(count)!=positive_integer(source.get("head_count")):continue
            values=parse(src.get("passing_order"),count)
            if values is None:continue
            existing=observed(run)
            if existing and existing!=values:
                extras[label]={"past_corner_slots_conflict":True}
            elif not existing and observed(dict(run,past_corner_slots=values)):
                extras[label]={"past_corner_slots":values}
        if not extras:out.append(h);continue
        copy=deepcopy(h)
        for run in copy.get("explorer_facts",{}).get("runs",[]):
            extra=extras.get(run.get("label"))
            if extra:
                if extra.get("past_corner_slots_conflict"):run.pop("past_corner_slots",None)
                run.update(extra)
        out.append(copy)
    return out
