"""Observed historical race facts. Never infer current pace or grade."""
import re
import unicodedata
from html import escape
from .youth_past_evidence import parse_late3f, parse_head_count, positive_integer

def text(value):
    return unicodedata.normalize("NFKC", str(value if value is not None else "")).strip()

def pace(value):
    v = text(value)
    return v if v in ("S", "M", "H") else None

def going(value):
    return {"良":"良", "稍":"稍重", "稍重":"稍重", "重":"重", "不":"不良", "不良":"不良"}.get(text(value))

def clock(value):
    v = text(value)
    m = re.fullmatch(r"(\d{1,2}):([0-5]\d\.\d{1,2})", v)
    if not m:
        return None
    sec = int(m[1])*60+float(m[2])
    return v if 30 <= sec <= 420 else None

def seconds(value):
    t=clock(value)
    if t is None: return None
    m,s=t.split(":")
    return int(m)*60+float(s)

def corner4(value, heads=None):
    # Newspaper has four positional slots (including '-' for unpassed turns).
    # A two-token string is not enough to establish which corners were passed.
    v=text(value).split()
    if len(v)!=4 or not all(re.fullmatch(r"[1-9]\d*|-|―|—", t) for t in v):
        return None
    n=positive_integer(v[-1])
    field=positive_integer(heads)
    return n if n and n<=40 and (field is None or n<=field) else None

def published_corner_labels(soup):
    """Explicit labels on result tables; NAR publishes ３角/４角."""
    corners=set()
    for node in soup.select("th,td"):
        label=re.sub(r"\s+","",text(node.get_text(" ",strip=True)))
        match=re.fullmatch(r"(?:第)?([1-4])(?:コーナー|角)",label)
        if match:
            corners.add(int(match[1]))
    return corners


def result_corner4(value, corners=(), heads=None):
    """Map two/three recorded positions only if the published turns agree.

    A bare short sequence is not proof of 4角. A four-slot sequence stays
    eligible under the existing position-slot convention.
    """
    raw=text(value)
    if re.fullmatch(r"\d+(?:\s*[-－]\s*\d+){1,3}",raw):
        parts=re.split(r"\s*[-－]\s*",raw)
    elif re.fullmatch(r"\d+(?:\s+\d+){1,3}",raw):
        parts=raw.split()
    else:
        return corner4(raw,heads)
    field=positive_integer(heads)
    vals=[int(x) for x in parts]
    if not all(1<=x<=40 and (field is None or x<=field) for x in vals):
        return None
    known=set(corners)
    return vals[-1] if len(vals)==4 or (4 in known and len(vals)==len(known)) else None


def passing_endpoints(value, heads=None):
    """First and last recorded positions; neither is a sectional time."""
    raw=text(value)
    if re.fullmatch(r"\d+(?:\s*[-－]\s*\d+){1,3}",raw):
        parts=re.split(r"\s*[-－]\s*",raw)
    else:
        parts=raw.split()
    if not 2<=len(parts)<=4 or not all(re.fullmatch(r"\d+|-|―|—",p) for p in parts):
        return None,None
    known=[int(p) for p in parts if p.isdigit()]
    field=positive_integer(heads)
    # One recorded position cannot establish persistence between two points.
    if len(known)<2 or not all(1<=p<=40 and (not field or p<=field) for p in known):
        return None,None
    return known[0],known[-1]

def initial_position(value, heads=None):
    return passing_endpoints(value,heads)[0]

def last_position(value, heads=None):
    return passing_endpoints(value,heads)[1]

def historical_jra(run):
    rid=text(run.get("race_id"))
    if re.fullmatch(r"20\d{10}",rid):
        return rid[4:6] in {f"{i:02d}" for i in range(1,11)}
    return text(run.get("venue")).removesuffix("競馬場") in ("札幌","函館","福島","新潟","東京","中山","中京","京都","阪神","小倉")

def early3f(value):
    raw=re.sub(r"\s+","",text(value))
    return parse_late3f(raw[1:]) if raw.startswith("前") else None

def facts(run):
    t=clock(run.get("finish_time"))
    late=parse_late3f(run.get("past_late3f_seconds"))
    if t and late is not None and late>=seconds(t):
        late=None
    heads=parse_head_count(run.get("past_head_count"),run.get("finish"))
    c=positive_integer(run.get("past_corner4"))
    rank=positive_integer(run.get("past_late3f_rank"))
    field=positive_integer(run.get("past_late3f_field"))
    valid_rank=late is not None and rank and field and 1<field<=40 and rank<=field and (heads is None or heads==field)
    early=parse_late3f(run.get("past_early3f_seconds"))
    if t and early is not None and early>=seconds(t):early=None
    erank=positive_integer(run.get("past_early3f_rank"))
    efield=positive_integer(run.get("past_early3f_field"))
    valid_early=early is not None and erank and efield and 1<efield<=40 and erank<=efield and (heads is None or heads==efield)
    initial=positive_integer(run.get("past_initial_position"))
    last=positive_integer(run.get("past_last_position")) or c
    return dict(finish_time=t, past_late3f_seconds=late,
                past_initial_position=initial if initial and initial<=40 and (heads is None or initial<=heads) else None,
                past_last_position=last if last and last<=40 and (heads is None or last<=heads) else None,
                past_early3f_rank=erank if valid_early else None,
                past_early3f_field=efield if valid_early else None,
                past_late3f_rank=rank if valid_rank else None,
                past_late3f_field=field if valid_rank else None,
                past_pace=pace(run.get("past_pace")),past_going=going(run.get("past_going")),
                past_corner4=c if c and c<=40 and (heads is None or c<=heads) else None,
                past_early3f_seconds=early)

def late_rank_html(run):
    r=facts(run)
    n,field=r["past_late3f_rank"],r["past_late3f_field"]
    if n is None:return ""
    css="late3f-top" if n<=3 else "late3f-other"
    return f' <span class="{css}" title="当時の全{field}頭の上がり3F順位（同タイムは同順位）">{n}位</span>'

def late_label(run):
    r=facts(run)
    if r["past_late3f_seconds"] is None:return None
    n,field=r["past_late3f_rank"],r["past_late3f_field"]
    return format(r["past_late3f_seconds"],".1f")+(f"秒（{n}位/{field}頭）" if n is not None else "秒（順位未確認）")

def early_label(run):
    r=facts(run)
    v,n,field=r["past_early3f_seconds"],r["past_early3f_rank"],r["past_early3f_field"]
    if v is None:return None
    return f"{v:.1f}秒"+(f"（{n}位/{field}頭）" if n is not None else "（順位未確認）")

def compact_html(cells,key):
    """Two short lines, only for observed fields; no guessed baseline."""
    r=facts({k:cells.get(key+"_"+k) for k in
        ("finish_time","past_late3f_seconds","past_late3f_rank","past_late3f_field","past_pace","past_going","past_corner4","past_initial_position","past_last_position","past_early3f_seconds","past_early3f_rank","past_early3f_field")})
    first=[]
    central_front=bool(cells.get(key+"_historical_jra") and r["past_early3f_seconds"] is not None)
    if r["finish_time"]: first.append(escape(r["finish_time"]))
    if r["past_late3f_seconds"] is not None and not central_front:
        first.append("上"+format(r["past_late3f_seconds"],".1f")+late_rank_html(r))
    early_line=[]
    rear_line=[]
    if central_front:
        early_line.append(f"前{r['past_early3f_seconds']:.1f}")
        rank=r["past_early3f_rank"]
        if rank is not None:
            css="late3f-top" if rank<=3 else "late3f-other"
            field=r["past_early3f_field"]
            early_line[0]+=f' <span class="{css}" title="当時の全{field}頭の前半3F順位">{rank}位</span>'
    if central_front and r["past_late3f_seconds"] is not None:
        rear_line.append("後"+format(r["past_late3f_seconds"],".1f")+late_rank_html(r))
    second=[]
    if r["past_pace"]: second.append('<span class="past-pace-'+r["past_pace"]+'">'+r["past_pace"]+'</span>')
    if r["past_going"]: second.append(escape(r["past_going"]))
    first_pos,last_pos=r["past_initial_position"],r["past_last_position"]
    last_label="4角" if r["past_corner4"] is not None and r["past_corner4"]==last_pos else "終盤"
    if first_pos is not None and last_pos is not None:
        second.append(f"序盤{first_pos}→{last_label}{last_pos}")
    elif first_pos is not None:second.append("序盤"+str(first_pos))
    elif last_pos is not None:second.append(last_label+str(last_pos))
    html = "".join('<small class="run-observed-clock" title="'+title+'">'+" / ".join(parts)+'</small>'
                   for parts,title in ((first,"実測走破タイム・上がり3F（秒）"),(early_line,"当該馬の前半3F（新聞掲載値等）。順位は全頭確認時のみ"),(rear_line,"当該馬の後半3F・上がり順位"),(second,"最初と最後の実測通過順位（4角が明示される場合は4角）"))
                   if parts)
    if r["finish_time"] and (cells.get(key+"_clock_reference") or {}).get("races"):
        from .clock_reference_display import label,delta_label
        ref=cells.get(key+"_clock_reference")
        text=label(ref)
        delta=delta_label(ref)
        html+='<small class="run-observed-clock" title="同条件の過去3着内馬の参考値。年齢・組等に未確認の条件あり。評価点には不使用。">'+escape(text)+(' / '+escape(delta) if delta else '')+'</small>'
    return html


def restore_observations(view, archive, race_id, target_date):
    """Restore only dated, identity-matched historical facts; never grades.
    Observations made after the race remain reference-only on reopening.
    """
    from copy import deepcopy
    from .candidate_profile import day
    from .game_ui_frames import normalize_name, supplement_class_facts
    if not isinstance(archive,dict) or str(archive.get("race_id"))!=str(race_id):
        return view
    data=archive.get("display_evidence_v1")
    if not isinstance(data,dict) or str(data.get("race_id"))!=str(race_id):
        return view
    target=day(target_date)
    if target is None:return view
    result=deepcopy(view)
    for h in result:
        history=[]
        from .career_condition_records import restore_record
        for ob in data.get("observations",[]):
            if (not isinstance(ob,dict) or str(ob.get("race_id"))!=str(race_id)
                or ob.get("mode")!=h.get("mode") or day(ob.get("race_date"))!=target
                or str(ob.get("horse_no"))!=str(h.get("no"))
                or normalize_name(ob.get("horse_name"))!=normalize_name(h.get("name"))):
                continue
            from .newspaper_incidents import valid_blinker
            blink=valid_blinker(ob.get("current_blinker"))
            if blink:
                h["current_blinker"]=blink
            restored = restore_record(h, ob)
            if restored:
                prior = h.get("career_condition_records") or {}
                if not prior or (restored.get("acquired_at") or "") >= (prior.get("acquired_at") or ""):
                    h["career_condition_records"] = restored
            for raw in ob.get("past_runs",[]):
                if not isinstance(raw,dict):continue
                d=day(raw.get("run_date"))
                if not d or d>=target:continue
                history.append(dict(date=d.isoformat(),race_id=raw.get("race_id"),
                    venue=raw.get("venue"),surface=raw.get("surface"),distance=raw.get("distance"),
                    finish=raw.get("finish"),past_head_count=raw.get("past_head_count"),
                    past_turn=raw.get("past_turn"),past_short_note=raw.get("past_short_note"),
                    **({"past_newspaper_comment_conflict": True} if raw.get("past_newspaper_comment_conflict") else
                       {"past_newspaper_comment": raw["past_newspaper_comment"]} if raw.get("past_newspaper_comment") else {}),
                    finish_margin=raw.get("finish_margin"),
                    **({"past_corner_slots_conflict": True} if raw.get("past_corner_slots_conflict") else {"past_corner_slots": raw["past_corner_slots"]} if raw.get("past_corner_slots") else {}),
                    race_name=raw.get("race_name"),class_raw=raw.get("class_raw"),
                    class_grade_raw=raw.get("class_grade_raw"),
                    display_class_label=raw.get("display_class_label"),display_class_source=raw.get("display_class_source"),
                    official_class_label=raw.get("official_class_label"),official_class_source=raw.get("official_class_source"),
                    source=raw.get("source"),source_url=raw.get("source_url"),
                    finish_time_source_url=raw.get("finish_time_source_url"),**facts(raw)))
        if history and isinstance(h.get("explorer_facts"),dict):
            supplement_class_facts(h["explorer_facts"],history,target_date)
    return result


def coverage(view):
    """Count the same dated three slots shown in the table, not other races."""
    from .candidate_profile import day
    total=0
    counts=dict(finish_time=0,past_late3f_seconds=0,past_late3f_rank=0,past_pace=0,past_going=0,past_corner4=0,past_initial_position=0,past_last_position=0,past_early3f_seconds=0,past_early3f_rank=0)
    for h in view:
        ctx=h.get("race_context") or {}
        cutoff=day(ctx.get("race_date") or ctx.get("date") or ctx.get("開催日"))
        for run in (h.get("explorer_facts") or {}).get("runs",[]):
            if not isinstance(run,dict) or not cutoff:continue
            d=day(run.get("date"))
            if not d or d>=cutoff or not positive_integer(run.get("finish")):continue
            total+=1
            f=facts(run)
            for k in counts:counts[k]+=f[k] is not None
    return total,counts
