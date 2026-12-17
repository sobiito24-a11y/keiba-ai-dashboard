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
    pattern=re.compile(r"("+"|".join(map(re.escape,bases))+r")")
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
            ctx.get("race_name"))
    title=parse_class(venue,ctx.get("race_name"))
    # A youth group title is direct race evidence; the legacy profile may
    # have inferred B2 from a calendar/age token. Never compare that adult
    # tier against a verified age-limited race.
    if not (venue in NAR_CLASSES and title and title["kind"]=="age_limited"):
        labels=labels+(profile.get("current_class"),)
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


# Display-only comparison; keep the original research comparator and models frozen.
DISPLAY_COMPARISON_VERSION = "venue-class-display-20261204-v7"

def _display_venue(value):
    return _text(value).removesuffix("競馬場").removesuffix("ば")

def _choose_context(parsed):
    """Accept identical explicit facts or a compatible less-specific label."""
    if not parsed:
        return None
    def base(x):
        return tuple(x[k] for k in ("venue","kind","classes","age","flags","grade"))
    if any(base(p)!=base(parsed[0]) for p in parsed):
        return None
    def specific(p):
        return any(groups for _,groups in p["groups"]) if p["kind"]=="nar_general" else bool(p["groups"])
    precise=[p for p in parsed if specific(p)]
    if precise and any(p["groups"]!=precise[0]["groups"] for p in precise):
        return None
    return precise[0] if precise else parsed[0]

def _joined_nankan_groups(raw):
    """Recover only unambiguous consecutive kanji groups in Nankan labels."""
    def expand(match):
        token=match[0]
        if _group_number(token) is not None:
            return token
        candidates=[]
        def walk(rest,values,parts):
            if not rest:
                if len(values)>1:
                    candidates.append(parts)
                return
            for size in range(1,min(3,len(rest))+1):
                piece=rest[:size]
                number=_group_number(piece)
                if number is not None and (not values or number==values[-1]+1):
                    walk(rest[size:],values+[number],parts+[piece])
        walk(token,[],[])
        return " ".join(candidates[0]) if len(candidates)==1 else token
    return re.sub(r"[一二三四五六七八九十]{2,}",expand,raw)

def _jra_display_class(venue, label):
    """Explicit condition from saved race title, grade or race_data2.
    Never interpret an isolated sponsor name or the legacy NAR-like C級.
    """
    raw=_text(label)
    if not raw:
        return None
    text=re.sub(r"\s+"," ",raw).strip()
    text=re.sub(r"^サラ系","",text)
    # race_data2 is a full condition sentence, e.g. 5回 京都 8日目
    # サラ系２歳 １勝クラス (混) 牝(特指) 馬齢 ...
    m=re.search(r"(?:サラ系|障害)\s*([234]歳(?:以上|上)?)\s*(未勝利|新馬|[123]勝クラス|オープン|OP|[Gg][123]|[Ll])(?=\s|[（(]|$)",text)
    if m:
        prefix="障害" if m[0].startswith("障害") else ""
        parsed=parse_class(venue,prefix+m[1]+m[2])
        return dict(parsed,raw=m[1]+prefix+m[2]) if parsed else None
    # Explicit title/label variants, including age before 障害 and old 万下.
    simple=re.sub(r"^([234]歳(?:以上|上)?)障害",r"障害\1",text)
    simple=re.sub(r"\s*牝馬限定$","",simple)
    simple=re.sub(r"(?i)^(.*?)(?:\s*[\(（]((?:G|J・G|J-G)[123ⅠⅡⅢ]|L|OP)[\)）])$",r"\2",simple)
    simple=simple.replace("J・G","JG").replace("J-G","JG")
    if re.fullmatch(r"[234]歳(?:以上|上)?\s*[123]勝クラス\s*牝",simple):
        simple=simple.removesuffix("牝").strip()
    # 旧表記の「万円以下」は賞金条件なので flags=範囲 を付けない。
    simple=re.sub(r"(500|1000|1600)万円以下$",lambda m:{"500":"1勝クラス","1000":"2勝クラス","1600":"3勝クラス"}[m[1]],simple)
    direct=parse_class(venue,simple)
    if direct:
        return direct
    # Saved netkeiba histories append a whitespace-delimited class token
    # to the race name: e.g. 若潮ステークス 3勝, NHKマイルC G1.
    # Never infer a tier from the name of a race without an explicit token.
    suffix=re.search(r"\s+((?:[234]歳(?:以上|上)?\s*)?(?:[123]勝(?:クラス)?|(?:500|1000|1600)万下|未勝利|新馬|オープン|OP|L|(?:G|JG)(?:[123]|III|II|I)))$",simple,re.I)
    if suffix:
        prefix=simple[:suffix.start()].strip()
        if prefix and not re.search(r"(?:障害|交流|[123]勝|未勝利|新馬|(?:G|JG)[123])(?:\s|$)",prefix,re.I):
            return parse_class(venue,suffix[1])
    return None

def _jra_context(venue, labels):
    candidates=[p for label in labels if (p:=_jra_display_class(venue,label))]
    if not candidates:
        return None
    def key(p):
        return p["grade"] if p["kind"] in ("grade","jump_grade") else p["classes"][0] if len(p["classes"])==1 else None
    # An explicit grade is more precise than an OP condition sentence.
    grades=[p for p in candidates if p["kind"]=="grade" or (p["kind"]=="jra_flat" and key(p)=="L")]
    if grades and all(key(p)==key(grades[0]) for p in grades):
        if all(key(p) in (key(grades[0]),"OP") and p["kind"] in ("grade","jra_flat") for p in candidates):
            chosen=grades[0]
            age=next((p["age"] for p in candidates if p["age"]),None)
            return dict(chosen,age=age)
    if any((p["kind"],key(p))!=(candidates[0]["kind"],key(candidates[0])) for p in candidates):
        return None
    known={p["age"] for p in candidates if p["age"]}
    if len(known)>1:
        return None
    return next((p for p in candidates if p["age"]),candidates[0])

def display_parse_class(venue,label):
    """Additional explicitly published age-restricted tiers, display only."""
    raw=_text(label)
    venue=_display_venue(venue)
    if venue in JRA_VENUES:
        return _jra_display_class(venue,raw)
    # Official NAR titles often append the general age floor to the class.
    # Keep 2/3-year-old restricted races separate; general 3+ is not a tier.
    if venue in NAR_CLASSES:
        # A literal mixed-class suffix is administrative evidence, not a tier.
        if raw.endswith("混合") and (p:=parse_class(venue,raw.removesuffix("混合"))):
            if p["kind"]=="nar_general" and len(p["classes"])>1:
                return dict(p,raw=raw)
        normalized=re.sub(r"\s*(?:3歳以上|3歳上)(?=\s*(?:特別)?$)","",raw).strip()
        normalized=re.sub(r"^3歳(?:以上|上)\s*","",normalized)
        normalized=normalized.replace("選抜特別","選抜")
        if normalized != raw and normalized:
            if parsed:=display_parse_class(venue,normalized):
                return dict(parsed,raw=raw)
        if raw=="2歳初出走":
            return dict(parse_class(venue,"2歳新馬"),raw=raw)
        # Retain selection conditions on restricted age group titles.
        m=re.fullmatch(r"([23]歳.+?)(?:選抜(?:特別)?|選定馬)",raw)
        if m and (p:=parse_class(venue,m[1])):
            return dict(p,raw=raw,flags=tuple(p["flags"])+("選抜",))
    # Kasamatsu C1-1/C1-2 are subdivisions of group one, not C11/C12.
    if venue=="笠松":
        special=re.fullmatch(r"([ABC])1[-ー－]([12])(?:組|特別)?",raw)
        if special:
            p=_record(venue,raw,"nar_general",(special[1],),((special[1],((1,""),)),),"一般")
            p["subdivision"]=special[2]
            return p
    # Hyogo has a separate A/B/C1/C2 system for three-year-olds.
    # Kanazawa has three-year-old A/B, each with independently numbered groups.
    if venue in ("園田","姫路","金沢"):
        m=re.fullmatch(r"3歳\s*(A|B|C1|C2)(?:級)?(?:\s*[-ー－]?\s*([1-9]\d?|[一二三四五六七八九十]+)(?:組)?)?",raw)
        if m and (venue!="金沢" or m[1] in ("A","B")):
            groups=() if not m[2] else ((_group_number(m[2]),""),)
            if not groups or groups[0][0] is not None:
                return _record(venue,raw,"age_tier",(m[1],),groups,"3歳限定")
    parsed=parse_class(venue,label)
    if not parsed and venue in ("浦和","船橋","大井","川崎"):
        expanded=_joined_nankan_groups(raw)
        if expanded!=raw and (parsed:=display_parse_class(venue,expanded)):
            return dict(parsed,raw=raw)
    return parsed

def _nar_saved_header(venue, ctx):
    """Explicit class in the saved race condition sentence / title suffix.

    Do not guess a class from prize money, sponsor names or legacy rank.
    """
    candidates=[]
    header=_text(ctx.get("race_data2"))
    m=re.search(r"サラ系\s*(一般|[23]歳(?:以上|上)?)\s*(.*?)\s*\d+頭(?=\s|$)",header)
    if m:
        age, label=m.groups()
        label=label.strip()
        if age in ("2歳","3歳"):
            if not label or label==age:
                label=age
            elif not label.startswith(age):
                label=age+" "+label
        if label and (p:=display_parse_class(venue,label)):
            candidates.append(p)
    title=_text(ctx.get("race_name"))
    suffix=re.search(r"\(([^()]+)\)$",title)
    if suffix and (p:=display_parse_class(venue,suffix[1])):
        candidates.append(p)
    return candidates


def display_current_class(horse):
    ctx=horse.get("race_context") or {}
    facts=horse.get("explorer_facts") or {}
    if not isinstance(ctx,Mapping) or not isinstance(facts,Mapping):
        return None
    condition=facts.get("current_condition") or {}
    if not isinstance(condition,Mapping):
        return None
    venue=_display_venue(condition.get("venue") or ctx.get("racecourse") or ctx.get("venue"))
    if venue in JRA_VENUES:
        # Saved condition sentence is authoritative for ordinary races.
        # A valid explicit grade refines an OP sentence; reject legacy C級.
        primary=(ctx.get("race_data2"),ctx.get("raw_class_text"),ctx.get("race_grade"),ctx.get("race_name"))
        saved_grade=_jra_display_class(venue,ctx.get("class_label"))
        if saved_grade and (saved_grade["kind"]=="grade" or saved_grade["classes"]==("L",)):
            primary=primary+(ctx.get("class_label"),)
        return _jra_context(venue,primary) or (_jra_context(venue,(ctx.get("class_label"),)) if not any(_jra_display_class(venue,v) for v in primary) else None)
    if venue in NAR_CLASSES:
        title=display_parse_class(venue,ctx.get("race_name"))
        youth=title if title and title["kind"]=="age_limited" else None
        official=horse.get("official_current_class_display")
        if isinstance(official,Mapping) and official.get("venue")==venue and _day(official.get("date"))==_day(ctx.get("race_date") or ctx.get("date")):
            if parsed:=display_parse_class(venue,official.get("label")):
                if not youth or parsed["age"]==youth["age"]:
                    return _choose_context([youth,parsed]) if youth else parsed
        from .nar_past_class_display import official_class
        saved,_=official_class(dict(race_id=ctx.get("race_id"),date=ctx.get("race_date") or ctx.get("date"),venue=venue))
        if saved and (parsed:=display_parse_class(venue,saved)):
            if not youth or parsed["age"]==youth["age"]:
                return _choose_context([youth,parsed]) if youth else parsed
    # Do not promote the model's broad inferred profile class to an exact group.
    labels=(ctx.get("raw_class_text"),ctx.get("race_data2"),ctx.get("race_grade"),ctx.get("race_name"))
    parsed=[p for label in labels if (p:=display_parse_class(venue,label))]
    if venue in NAR_CLASSES:
        from .nar_current_class_official import label_from_title
        title=label_from_title(venue,ctx.get("race_name"))
        if title and (p:=display_parse_class(venue,title)):
            parsed.append(p)
        parsed.extend(_nar_saved_header(venue,ctx))
    return _choose_context(parsed)

def display_past_class(run):
    if not isinstance(run,Mapping):
        return None
    venue=_display_venue(run.get("venue"))
    if venue in NAR_CLASSES:
        # Jpn grades in saved Japanese race titles are explicit. A legacy
        # generic G rank is not substituted for a published Jpn grade.
        labels=(run.get("official_class_label"),run.get("race_name"),run.get("class_raw"),run.get("class_grade_raw"))
        grades=set()
        for label in labels:
            match=re.search(r"(?<![A-Za-z0-9])Jpn\s*(III|II|I|[123])(?=\s|[)）]|$)",_text(label),re.I)
            if match:grades.add("JPN"+{"I":"1","II":"2","III":"3"}.get(match[1].upper(),match[1]))
        if len(grades)==1:return parse_class(venue,next(iter(grades)))
        if len(grades)>1:return None
        if (run.get("official_class_source")=="nar_official_horse_history" or run.get("source")=="nar_official_horse_history"):
            return display_parse_class(venue,run.get("official_class_label"))
        from .nar_past_class_display import official_class
        official,_=official_class(run)
        if official:
            return display_parse_class(venue,official)
        from .nar_current_class_official import label_from_title
        title=label_from_title(venue,run.get("race_name"))
        candidates=[p for label in (title,run.get("display_class_label"),run.get("class_raw"))
                    if (p:=display_parse_class(venue,label))]
        # The broad class and a compatible explicit group are complementary.
        # Conflicting specific labels remain unconfirmed.
        return _choose_context(candidates)
    if venue in JRA_VENUES:
        return _jra_context(venue,(run.get("race_name"),run.get("class_raw"),run.get("class_grade_raw"),run.get("official_class_label")))
    return None

def display_relation(past,current,*,past_date=None,current_date=None):
    """Past race relative to today's race; never a horse's formal regrading."""
    if not past or not current or past["flags"] or current["flags"]:
        return None
    a,b=past,current
    # JRA flat races share a national condition system across venues.
    if a["venue"] in JRA_VENUES and b["venue"] in JRA_VENUES:
        def jra_key(p):
            if p["kind"]=="grade" and p["grade"] in ("G1","G2","G3"):
                return p["grade"]
            if p["kind"]=="jra_flat" and len(p["classes"])==1:
                return p["classes"][0]
            return None
        x,y=jra_key(a),jra_key(b)
        if x not in JRA_CLASSES or y not in JRA_CLASSES:
            return None
        # Flat class is a national tier. Age/sex eligibility remains separate.
        # Newcomer and maiden are the same entry tier, not a promotion.
        i,j=(JRA_CLASSES.index("未勝利" if k=="新馬" else k) for k in (x,y))
        return "上位" if i<j else "下位" if i>j else "同級"
    if a["age"]!=b["age"]:
        return None
    if a["venue"]!=b["venue"]:
        from .annual_class_rules import rule_for,shared_region
        # Shared regional administrative tiers, not cross-track group rank.
        if not rule_for(a["venue"],past_date) or not rule_for(b["venue"],current_date):
            return None
        if shared_region(a["venue"])!=shared_region(b["venue"]):
            return None
        if a["kind"]!=b["kind"] or a["kind"]!="nar_general" or any(len(p["classes"])!=1 for p in (a,b)):
            return None
        order=NAR_CLASSES[a["venue"]]
        x,y=a["classes"][0],b["classes"][0]
        if x not in order or y not in order:
            return None
        i,j=order.index(x),order.index(y)
        return "上位" if i<j else "下位" if i>j else None
    if a["kind"]==b["kind"]=="grade" and a["grade"]==b["grade"]:
        return "同級"
    if a["kind"]==b["kind"]=="age_tier":
        order=("A","B") if a["venue"]=="金沢" else ("A","B","C1","C2")
        i,j=(order.index(p["classes"][0]) for p in (a,b))
        if i!=j:
            return "上位" if i<j else "下位"
        ga,gb=a["groups"],b["groups"]
        if len(ga)==len(gb)==1:
            return "上位" if ga[0][0]<gb[0][0] else "下位" if ga[0][0]>gb[0][0] else "同級"
        return "同級" if not ga and not gb and a["venue"]!="金沢" else None
    if a["kind"]==b["kind"]=="age_limited" and a["classes"]==b["classes"]:
        ga,gb=a["groups"],b["groups"]
        if len(ga)==len(gb)==1 and not ga[0][1] and not gb[0][1]:
            return "上位" if ga[0][0]<gb[0][0] else "下位" if ga[0][0]>gb[0][0] else "同級"
        return None
    # Mixed groups/tiers can be ordered only when their complete ranges
    # are disjoint. Never claim an exact group from a bare tier.
    if a["kind"]==b["kind"]=="nar_general" and (len(a["classes"])>1 or len(b["classes"])>1 or any(len(g)>1 for p in (a,b) for _,g in p["groups"])):
        order=NAR_CLASSES[a["venue"]]
        def bounds(p):
            values=[]
            for tier,groups in p["groups"]:
                if tier not in order or any(suffix for _,suffix in groups):
                    return None
                i=order.index(tier)
                values.extend((i,n) for n,_ in groups) if groups else values.extend(((i,0),(i,100)))
            return (min(values),max(values)) if values else None
        x,y=bounds(a),bounds(b)
        if not x or not y:
            return None
        if a["groups"]==b["groups"] and all(g for _,g in a["groups"]):
            return "同級"
        return "上位" if x[1]<y[0] else "下位" if x[0]>y[1] else None
    relation=compare_admin(a,b)
    if relation=="同一組" and (a.get("subdivision") or b.get("subdivision")) and a.get("subdivision")!=b.get("subdivision"):
        return None
    if relation=="同級・組比較不能":
        # Tokai A/B/C alone cannot establish equality of the actual groups.
        if a["venue"] in ("笠松","名古屋"):
            return None
        ga,gb=(p["groups"][0][1] if p["groups"] else () for p in (a,b))
        return "同級" if not ga and not gb else None
    return {"上位級":"上位","上位組":"上位","下位級":"下位","下位組":"下位","同一組":"同級","同級":"同級"}.get(relation)

def display_run_relation(run,current,cutoff):
    when=_day(run.get("date")) if isinstance(run,Mapping) else None
    if not when or not cutoff or when>=cutoff:
        return None
    return display_relation(display_past_class(run),current,past_date=when,current_date=cutoff) or "比較不能"

def relation_description(past,current,*,past_date=None,current_date=None):
    """User-facing explanation; uncertain comparisons are not training labels."""
    strict=display_relation(past,current,past_date=past_date,current_date=current_date)
    if strict:
        return strict
    if not current:
        return "今回クラス未確認"
    if not past:
        return "過去クラス未確認"
    a,b=past,current
    if a["venue"] in JRA_VENUES and b["venue"] in NAR_CLASSES:
        return "中央経験"
    if a["venue"] in NAR_CLASSES and b["venue"] in JRA_VENUES:
        return "地方経験"
    if a["age"]!=b["age"]:
        return "年齢条件違い"
    if a["venue"]!=b["venue"]:
        from .annual_class_rules import shared_region
        if shared_region(a["venue"])==shared_region(b["venue"]):
            if a["kind"]==b["kind"]=="nar_general" and len(a["classes"])==len(b["classes"])==1 and a["classes"]==b["classes"]:
                return "同階級・別会場"
            return "同地区・別会場"
        return "他地区経験"
    if a["flags"] or b["flags"]:
        return "選抜・特殊条件"
    if a["kind"]!=b["kind"]:
        return "競走条件違い"
    if a["kind"]=="nar_general":
        order=NAR_CLASSES[a["venue"]]
        def points(p):
            if p.get("subdivision"):
                return None
            if not p["groups"] or any(t not in order or not g or any(s for _,s in g) for t,g in p["groups"]):
                return None
            return {(order.index(t),n) for t,g in p["groups"] for n,_ in g}
        x,y=points(a),points(b)
        if x and y:
            # All possible pairs; distinguish exact equality and overlap.
            signs={(i>j)-(i<j) for i in x for j in y}
            if signs=={-1,0}:
                return "上位〜同級"
            if signs=={0,1}:
                return "同級〜下位"
            if -1 in signs and 1 in signs:
                return "上位〜下位"
        if a["classes"]==b["classes"]:
            return "同階級・組未確認"
        return "混合クラス"
    if a["kind"] in ("age_limited","age_tier"):
        return "年齢限定戦"
    return "条件差未確認"

def run_relation_description(run,current,cutoff):
    when=_day(run.get("date")) if isinstance(run,Mapping) else None
    if not when or not cutoff or when>=cutoff:
        return None
    return relation_description(display_past_class(run),current,past_date=when,current_date=cutoff)

def class_display_evidence(horse):
    """Dated recent-five comparison, separate from exact-condition career facts."""
    ctx=horse.get("race_context") or {}
    facts=horse.get("explorer_facts") or {}
    cutoff=_day(ctx.get("race_date") or ctx.get("date"))
    current=display_current_class(horse)
    from .game_ui_frames import _same_start
    by_date={}; conflicts=set()
    for run in list(facts.get("saved_class_history") or [])+list(facts.get("runs") or []):
        if not isinstance(run,Mapping):
            continue
        when=_day(run.get("date"))
        if not when or not cutoff or when>=cutoff:
            continue
        if str(run.get("finish")) in ("取消","除外"):
            continue
        old=by_date.get(when)
        if old:
            if not _same_start(old,run):
                conflicts.add(when)
                continue
            first,second=display_past_class(old),display_past_class(run)
            if first and second and _choose_context([first,second]) is None:
                conflicts.add(when)
                continue
            merged=dict(old)
            for k,v in run.items():
                if merged.get(k) in (None,"") and v not in (None,""):
                    merged[k]=v
            by_date[when]=merged
        else:
            by_date[when]=dict(run)
    rows=[]
    for when in sorted(by_date,reverse=True)[:5]:
        if when in conflicts:
            rows.append(dict(date=when.isoformat(),relation="比較不能",relation_display="履歴不一致",class_label=None,finish=None))
            continue
        run=by_date[when]
        parsed=display_past_class(run)
        m=re.fullmatch(r"([1-9][0-9]*)(?:\.0)?(?:着)?",_text(run.get("finish")))
        rows.append(dict(date=when.isoformat(),relation=display_run_relation(run,current,cutoff),
                         relation_display=run_relation_description(run,current,cutoff),
                         venue=parsed["venue"] if parsed else None,
                         class_label=parsed["raw"] if parsed else None,finish=int(m[1]) if m else None))
    previous=rows[0]["relation"] if rows else None
    move={"上位":"今回下位","下位":"今回上位","同級":"同級継続"}.get(previous)
    groups=[("同級好走あり","同級",1,3),("同級凡走あり","同級",4,999),
            ("上位好走あり","上位",1,3),("上位善戦あり","上位",4,6),
            ("下位好走あり","下位",1,3)]
    hits=[]
    for label,rel,lo,hi in groups:
        matched=[row for row in rows if row["relation"]==rel and row["finish"] is not None and lo<=row["finish"]<=hi]
        if matched:
            hits.append(dict(label=label,count=len(matched),example=matched[0]))
    if not current or not rows:
        label="未確認"
    elif hits:
        label=hits[0]["label"]
    elif all(row["relation"] in ("上位","下位") and row["finish"] is not None for row in rows):
        label="近5走内同級なし"
    elif all(row["relation"]=="比較不能" for row in rows):
        labels={row["relation_display"] for row in rows}
        label=next(iter(labels)) if len(labels)==1 else "条件差あり"
    else:
        label="同級実績未確認"
    note=[]
    if hits:
        x=hits[0]["example"]
        note.append(f'{x["class_label"]}・{x["finish"]}着')
        if len(hits)>1:
            note.append("／".join(x["label"] for x in hits[1:]))
    if move:
        note.append(move)
    elif rows and rows[0].get("relation_display"):
        note.append("前走："+rows[0]["relation_display"])
    if not any(row["relation"]=="同級" for row in rows) and rows and all(row["relation"] in ("上位","下位") for row in rows):
        if label!="近5走内同級なし":
            note.append("近5走内同級なし")
    from .annual_class_rules import evidence_for
    annual=evidence_for(current["venue"],cutoff) if current else None
    return dict(version=DISPLAY_COMPARISON_VERSION,annual_rule=annual,current=current,current_source=horse.get("official_current_class_display"),rows=rows,signals=hits,
                movement=move,label=label,note="・".join(note) or "近5走・確認済み履歴のみ")
