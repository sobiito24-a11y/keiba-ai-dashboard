"""Display-only historical class clock sample. Not a model feature.

175 complete podiums reconstructed from user-supplied newspaper archives
(10/17 and 11/25–30). Explicit class labels, not necessarily full age/group
conditions. Date-only provenance; all sample races and observation dates
must precede the relevant cutoff. The sample is not an official population.
"""
from functools import lru_cache
from pathlib import Path
from datetime import date
from statistics import median
import base64,json,zlib,re,unicodedata
from .past_clock_evidence import facts,seconds
from .past_clock_reference import course_layout,day
from .class_index_context import display_past_class,JRA_VENUES

@lru_cache(maxsize=1)
def sample():
    raw=Path(__file__).with_name("clock_reference_sample_20261206.b64").read_text().strip()
    rows=json.loads(zlib.decompress(base64.b64decode(raw,validate=True)))
    if len(rows)!=175 or len({r[0] for r in rows})!=175:
        raise ValueError("Invalid historical clock sample")
    return tuple(rows)

def norm(x):
    return re.sub(r"\s+","",unicodedata.normalize("NFKC",str(x or ""))).replace("ー","-").replace("－","-")

def literal_class(run):
    venue=norm(run.get("venue")).removesuffix("競馬場")
    parsed=display_past_class(run)
    if not parsed:return None
    if venue in JRA_VENUES:
        if parsed.get("kind")!="jra_flat" or len(parsed.get("classes",()))!=1:return None
        cl=norm(parsed["classes"][0])
        if re.fullmatch("[123]勝",cl):cl+="クラス"
        return cl if re.fullmatch(r"新馬|未勝利|[123]勝クラス|オープン|OP",cl) else None
    # Do not collapse different NAR subdivisions into a general class.
    raw=norm(run.get("official_class_label") or run.get("display_class_label") or run.get("class_raw"))
    return raw if re.fullmatch(r"[ABC][1-9]?(?:-?[0-9]+組?|[一二三四五六七八九十]+組?)?|[23]歳(?:以上)?(?:-?[0-9]+組?|新馬|未勝利)?",raw) else None

def reference(run, target_date, *, rows=None):
    d=day(run.get("date"))
    cutoff=day(target_date)
    f=facts(run)
    venue=norm(run.get("venue")).removesuffix("競馬場")
    surf={"ダート":"ダ","ダ":"ダ","芝":"芝"}.get(norm(run.get("surface")))
    try:dist=int(float(str(run.get("distance")).removesuffix("m")))
    except (ValueError,TypeError,OverflowError):return None
    layout=course_layout(run.get("past_turn") or run.get("turn"))
    cl=literal_class(run)
    if not d or not cutoff or d>=cutoff or not all((venue,surf,layout,cl,f["past_going"],f["past_pace"])):return None
    key=(venue,surf,dist,layout,f["past_going"],f["past_pace"],cl)
    # The age-unconfirmed JRA sample uses its literal broad label; age-specific
    # rows are not silently pooled. All outputs are descriptive reference only.
    eligible=[r for r in (sample() if rows is None else rows)
              if tuple(r[3:10])==key and day(r[1]) and day(r[1])<d
              and day(r[2]) and day(r[2])<cutoff and str(r[0])!=str(run.get("race_id"))]
    n=len(eligible)
    if not n:return dict(races=0)
    t=median(v/10 for r in eligible for v in r[10])
    l=median(v/10 for r in eligible for v in r[11])
    actual=seconds(f["finish_time"])
    return dict(races=n,time=t,late=l,delta=round(t-actual,1) if n>=3 and actual is not None else None)

def clock_text(sec):
    m,s=divmod(round(sec*10),600)
    return f"{m}:{s/10:04.1f}"

def label(ref):
    if not ref or not ref.get("races"):return "クラス別基準不足"
    return f"参考中央値 {clock_text(ref['time'])}（{ref['races']}R）"

def delta_label(ref):
    if not ref or ref.get("delta") is None:return None
    return f"参考比 {ref['delta']:+.1f}秒"
