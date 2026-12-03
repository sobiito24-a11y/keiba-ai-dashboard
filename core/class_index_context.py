"""Versioned class vocabulary and pre-race index evidence (read-only).

General-class vocabulary: NAR https://www.keiba.go.jp/beginner/ (2026-12-01).
JRA: https://www.jra.go.jp/keiba/rules/class.html
Ordering is administrative, NOT a learned performance-point conversion.
Do not use legacy scalar class_rank or infer a class from sponsor titles.
"""
from collections.abc import Mapping
from datetime import date
from html import escape
from math import isfinite
import re
import unicodedata

VERSION = "venue-class-index-20261201-v1"
NAR_CLASSES = {
    "帯広": ("OP","A1","A2","B1","B2","B3","B4","C1","C2"),
    "門別": ("A1","A2","A3","A4","B1","B2","B3","B4","C1","C2","C3","C4"),
    **{v: ("A","B1","B2","C1","C2") for v in ("盛岡","水沢")},
    **{v: ("A1","A2","B1","B2","B3","C1","C2","C3") for v in ("浦和","船橋","大井","川崎")},
    "金沢": ("A1","A2","B1","B2","C1","C2"),
    **{v: ("A","B","C") for v in ("名古屋","笠松")},
    **{v: ("A1","A2","B1","B2","C1","C2","C3") for v in ("園田","姫路")},
    "高知": ("A","B","C1","C2","C3上","C3下"),
    "佐賀": ("A1","A2","B","C1","C2"),
}
JRA_VENUES = frozenset(("札幌","函館","福島","新潟","東京","中山","中京","京都","阪神","小倉"))
JRA_CLASSES = ("G1","G2","G3","L","OP","3勝","2勝","1勝","未勝利","新馬")
LOCAL_GRADES = {
    "帯広": "BG", "門別": "H", "盛岡": "M", "水沢": "M",
    **{v:"S" for v in ("浦和","船橋","大井","川崎")},
    **{v:"SP" for v in ("名古屋","笠松")},
    **{v:"重賞" for v in ("園田","姫路")},
}
_MISSING = {"","未取得","不明","—","―","-","None","nan"}
_NUM = r"(?:[1-9]\d?|[一二三四五六七八九十]+)"
_GROUP = re.compile(rf"({_NUM})([abAB])?")
_KANJI = dict(zip("一二三四五六七八九",range(1,10)))

def _text(v):
    return unicodedata.normalize("NFKC", str(v if v is not None else "")).strip()

def _group_number(s):
    if s.isdecimal():
        return int(s)
    if s in _KANJI:
        return _KANJI[s]
    if s.count("十")==1:
        a,b=s.split("十")
        if (not a or a in _KANJI) and (not b or b in _KANJI):
            return (_KANJI.get(a,1)*10 + _KANJI.get(b,0))
    return None

def _groups(s):
    """Explicit separators only; do not split ambiguous strings like 1112."""
    s = s.strip().removeprefix("級").strip()
    s = re.sub(r"[()]", " ", s).replace("組"," ").strip()
    s = s.lstrip("-ー‐−–").strip()
    if not s:
        return ()
    if re.search(r"[~〜～]",s):
        return None  # interval is not a single group
    tokens = re.split(r"[\s、・,]+",s)
    values=[]
    for token in tokens:
        m=_GROUP.fullmatch(token)
        if not m or (n:=_group_number(m[1])) is None:
            return None
        values.append((n,(m[2] or "").lower()))
    return tuple(values)

def _record(venue, raw, kind, classes=(), groups=(), age=None, flags=(), grade=None):
    return dict(version=VERSION,venue=venue,raw=raw,kind=kind,
                classes=tuple(classes),groups=tuple(groups),age=age,
                flags=tuple(flags),grade=grade)

def parse_class(venue, label):
    """Parse an explicit class label, not arbitrary page text. Unknown -> None."""
    venue, raw = _text(venue), _text(label)
    if raw in _MISSING or venue not in NAR_CLASSES and venue not in JRA_VENUES:
        return None
    s=raw
    flags=[]
    age=None
    multi=re.match(r"3歳?[・、]4歳(?:限定)?\s*",s)
    a=re.match(r"([234])歳(以上|上)?\s*",s)
    if multi:
        age="3・4歳限定"
        s=s[multi.end():].strip()
    elif a:
        age=a[1]+("歳以上" if a[2] else "歳限定")
        s=s[a.end():].strip()
    # An age floor is not a mixed-class range.
    for pattern, flag in ((r"選抜(?:牝馬|馬)?","選抜"),(r"牝馬限定|牝馬","牝馬"),
                          (r"交流","交流"),(r"以下|以上","範囲")):
        if re.search(pattern,s):
            flags.append(flag)
    # Separate grades, open and special competitions from general tiers.
    g=re.sub(r"(?i)(III|II|I)$",lambda m:{"I":"1","II":"2","III":"3"}[m[0].upper()],s)
    g=g.upper().replace(" ","").replace("・","").replace(".","")
    local=LOCAL_GRADES.get(venue)
    if re.fullmatch(r"(?:G|JPN)[123]",g) or (local and re.fullmatch(re.escape(local)+r"[123]",g)):
        return _record(venue,raw,"grade",age=age,flags=flags,grade=g)
    if venue in JRA_VENUES:
        if re.fullmatch(r"JG[123]",g):
            return _record(venue,raw,"jump_grade",age=age,flags=flags,grade=g)
        if s.startswith("障害"):
            rest=s.removeprefix("障害").strip()
            rest=re.sub(r"^[234]歳(?:以上|上)?","",rest).strip()
            if rest in ("未勝利","オープン","OP"):
                return _record(venue,raw,"jump",("OP" if rest in ("オープン","OP") else rest,),age=age,flags=flags)
            return None
        aliases={"リステッド":"L","Listed":"L","L":"L","オープン特別":"OP","オープン":"OP","OP":"OP",
                 "新馬":"新馬","メイクデビュー":"新馬","未勝利":"未勝利"}
        for n,old in ((1,500),(2,1000),(3,1600)):
            for x in (f"{n}勝",f"{n}勝クラス",f"{old}万円以下",f"{old}万下"):
                aliases[x]=f"{n}勝"
        if s in aliases:
            return _record(venue,raw,"jra_flat",(aliases[s],),age=age,flags=flags)
        return None
    if age and age.endswith("限定"):
        if s in ("新馬","未勝利","認定","オープン","OP","選抜馬","選抜牝馬",""):
            return _record(venue,raw,"age_limited",((s or age),),age=age,flags=flags)
        # Age-group suffixes are retained as written, including known
        # explicit ranges, but never converted into adult tiers.
        subtype=re.match(r"^(新馬|未勝利|認定|オープン|OP|選抜牝馬|選抜馬)\s*",s)
        group_text=s[subtype.end():] if subtype else s
        range_match=re.fullmatch(rf"\s*({_NUM})\s*[-ー~〜～]\s*({_NUM})(?:組)?\s*",group_text)
        if range_match:
            ends=tuple((_group_number(n),"") for n in range_match.groups())
            if all(n is not None for n,_ in ends):
                return _record(venue,raw,"age_limited",((subtype[1] if subtype else age),),ends,age,flags+["範囲"])
        groups=_groups(group_text)
        if groups:
            return _record(venue,raw,"age_limited",((subtype[1] if subtype else age),),groups,age,flags)
        # Do not map a youth race into adult A/B/C tiers.
        return None
    if s in ("重賞","準重賞","特別","オープン重賞","オープン準重賞"):
        return _record(venue,raw,"special",(s,),age=age,flags=flags)
    if s in ("OP","オープン","オープン特別"):
        return _record(venue,raw,"nar_general",("OP",),age=age or "一般",flags=flags)
    # Venue-dependent bases: in Tokai, C29 means C + group 29.
    # Elsewhere C2九 is C2 + group 9. Preserve mixed conditions as multiple tiers.
    s=s.replace("C3(上)","C3上").replace("C3(下)","C3下")
    if venue=="高知":
        s=s.replace("C3上","C3上").replace("C3下","C3下")
    bases=sorted(NAR_CLASSES[venue],key=len,reverse=True)
    if venue=="高知":
        bases.append("C3")  # upper/lower unspecified, not ordinal-comparable
    pattern=re.compile(r"(?<![A-Za-z])("+"|".join(map(re.escape,bases))+r")")
    matches=list(pattern.finditer(s))
    if not matches or matches[0].start()!=0:
        return None
    tiers=[]; sections=[]
    for i,m in enumerate(matches):
        tier=m[1]
        end=matches[i+1].start() if i+1<len(matches) else len(s)
        tail=s[m.end():end].strip()
        tail=re.sub(r"(選抜(?:牝馬|馬)?|牝馬限定|牝馬|交流|以下|以上|特別)$","",tail).strip()
        if re.search(r"[~〜～]$",tail):
            flags.append("範囲")
            tail=tail[:-1].strip()
        # A2 in a venue supporting only A is parsed as A group 2.
        # For numbered tiers a joined Arabic suffix is ambiguous; reject.
        if tier[-1:].isdigit() and re.match(r"\d",tail):
            return None
        groups=_groups(tail)
        if groups is None:
            return None
        tiers.append(tier)
        sections.append((tier,groups))
    return _record(venue,raw,"nar_general",tiers,sections,age or "一般",flags)

def compare_admin(a,b):
    """Compare only single explicit tiers at the same venue/age. No point value."""
    if not a or not b or a["venue"]!=b["venue"] or a["age"]!=b["age"] or a["kind"]!=b["kind"]:
        return None
    if any(len(x["classes"])!=1 or x["flags"] for x in (a,b)):
        return None
    order = NAR_CLASSES.get(a["venue"]) if a["kind"]=="nar_general" else JRA_CLASSES if a["kind"]=="jra_flat" else ()
    if not order or any(x["classes"][0] not in order for x in (a,b)):
        return None
    i,j=(order.index(x["classes"][0]) for x in (a,b))
    if i!=j:
        return "上位級" if i<j else "下位級"
    if a["kind"]=="nar_general":
        ga,gb=(x["groups"][0][1] if x["groups"] else () for x in (a,b))
        if len(ga)==len(gb)==1 and not ga[0][1] and not gb[0][1]:
            return "上位組" if ga[0][0]<gb[0][0] else "下位組" if ga[0][0]>gb[0][0] else "同一組"
        return "同級・組比較不能"
    return "同級"

def _day(v):
    try:
        return date.fromisoformat(str(v)[:10])
    except (ValueError,TypeError):
        return None

def past_class_index_rows(horse):
    """Preserve class and actual raw time index; require strictly prior date."""
    facts=horse.get("explorer_facts")
    ctx=horse.get("race_context")
    if not isinstance(facts,Mapping) or not isinstance(ctx,Mapping):
        return []
    today=_day(ctx.get("race_date") or ctx.get("date"))
    if today is None:
        return []
    from .nar_past_class_display import official_class
    rows=[]
    for run in facts.get("runs") or ():
        if not isinstance(run,Mapping):
            continue
        when=_day(run.get("date"))
        if when is None or when>=today:
            continue
        venue=_text(run.get("venue"))
        saved, source=official_class(run) if venue in NAR_CLASSES else (None,None)
        parsed=parse_class(venue,saved) if saved else None
        provenance=source if parsed else None
        if not parsed:
            # Prefer precise race title when itself a class label.
            # Legacy NAR class_raw alone may be lossy/misclassified; never use it
            # as proof of a numbered group or class in research.
            keys=("race_name",) if venue in NAR_CLASSES else ("race_name","class_raw","class_grade_raw")
            for key in keys:
                parsed=parse_class(venue,run.get(key))
                if parsed:
                    provenance="保存:"+key
                    break
        index=run.get("time_index")
        try:
            index=float(index) if not isinstance(index,bool) else None
            if index is not None and not isfinite(index):
                index=None
        except (ValueError,TypeError,OverflowError):
            index=None
        rows.append(dict(label=run.get("label"),date=when.isoformat(),venue=venue,
                         class_context=parsed,source=provenance,index=index))
    return rows

def current_class_context(horse):
    """Use explicit saved race labels only; ambiguous tiers stay unknown."""
    ctx=horse.get("race_context")
    facts=horse.get("explorer_facts")
    if not isinstance(ctx,Mapping) or not isinstance(facts,Mapping):
        return None
    condition=facts.get("current_condition") or {}
    if not isinstance(condition,Mapping):
        return None
    venue=_text(condition.get("venue") or ctx.get("racecourse") or ctx.get("venue")).removesuffix("競馬場")
    profile=horse.get("profile") or {}
    if not isinstance(profile,Mapping):
        profile={}
    labels=(ctx.get("raw_class_text"),ctx.get("race_data2"),ctx.get("race_grade"),
            ctx.get("race_name"),profile.get("current_class"))
    parsed=[p for label in labels if (p:=parse_class(venue,label))]
    if not parsed:
        return None
    def identity(x):
        return tuple(x[k] for k in ("venue","kind","classes","groups","age","flags","grade"))
    # Different specificity is not automatically a valid equivalence.
    return parsed[0] if all(identity(x)==identity(parsed[0]) for x in parsed) else None


def class_index_coverage(view):
    """Count known class/index pairs; never treat running time as index."""
    rows=[row for h in view for row in past_class_index_rows(h)]
    return dict(runs=len(rows),classes=sum(row["class_context"] is not None for row in rows),
                paired=sum(row["class_context"] is not None and row["index"] is not None for row in rows))


def class_index_html(horse):
    rows=past_class_index_rows(horse)
    body=['<details class="detail-class-index-research"><summary>クラス別指数（参考・ランク補正なし）</summary>']
    current=current_class_context(horse)
    body.append("<p>今回クラス："+escape(current["raw"] if current else "未確認")+"。</p>")
    if not rows:
        body.append('<p>日付を確認できる過去走なし。</p>')
    for row in rows:
        parsed=row["class_context"]
        label=parsed["raw"] if parsed else "クラス未確認"
        index="未取得" if row["index"] is None else f'{row["index"]:g}'
        source=row["source"] or "根拠未確認"
        relation=compare_admin(parsed,current)
        comparison="今回との級・組比較："+(relation or "比較不能")
        body.append('<p>'+escape(str(row["label"])+' '+row["date"]+' '+row["venue"]+' / '+label+' / 指数 '+index)
                    +' <small>'+escape(source+' / '+comparison)+'</small></p>')
    body.append('<p>クラス・組は会場別体系で保持。指数の価値や昇降級による補正量は未学習。独立AI点・ランクは変更しません。</p></details>')
    return ''.join(body)
