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
    return dict(finish_time=t, past_late3f_seconds=late,
                past_pace=pace(run.get("past_pace")),past_going=going(run.get("past_going")),
                past_corner4=c if c and c<=40 and (heads is None or c<=heads) else None,
                past_early3f_seconds=parse_late3f(run.get("past_early3f_seconds")))

def compact_html(cells,key):
    """Two short lines, only for observed fields; no guessed baseline."""
    r=facts({k:cells.get(key+"_"+k) for k in
        ("finish_time","past_late3f_seconds","past_pace","past_going","past_corner4","past_early3f_seconds")})
    first=[]
    if r["finish_time"]: first.append(escape(r["finish_time"]))
    if r["past_late3f_seconds"] is not None: first.append("上"+format(r["past_late3f_seconds"],".1f"))
    second=[]
    if r["past_pace"]: second.append('<span class="past-pace-'+r["past_pace"]+'">'+r["past_pace"]+'</span>')
    if r["past_going"]: second.append(escape(r["past_going"]))
    if r["past_corner4"] is not None: second.append("4角"+str(r["past_corner4"]))
    return "".join('<small class="run-observed-clock" title="'+title+'">'+" / ".join(parts)+'</small>'
                   for parts,title in ((first,"実測走破タイム・上がり3F（秒）"),(second,"過去走の実績ペース・馬場・実4角"))
                   if parts)
