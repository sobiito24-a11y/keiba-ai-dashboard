"""Read-only dated career condition counts. Never infer completeness from five runs."""
from concurrent.futures import ThreadPoolExecutor, wait
from collections.abc import Mapping
from time import monotonic
from datetime import date
import re
from urllib.parse import urlparse, parse_qs
from bs4 import BeautifulSoup
from .game_ui_frames import normalize_name
from .candidate_profile import day
from .condition_fit import _venue_key, _distance_int
from .recent_condition_facts import surface
from .class_index_context import NAR_CLASSES, JRA_VENUES
import unicodedata


def _compact(value):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(value or "")))

KEYS=("record_venue","record_distance","record_venue_distance","record_turn")
SKIP={"取消","除外","取止","取止め","競走取止","出走取消","競走除外","中止前"}
OTHER={"中止","競走中止","失格"}
VERSION="career-condition-v1"


def _finish(v):
    v=_compact(v)
    if v in SKIP:
        return 0
    if v in OTHER:
        return 4
    m=re.fullmatch(r"([1-9]\d*)(?:着)?",v)
    return min(int(m[1]),4) if m else None


def totals(rows):
    counts=[0,0,0,0]
    for r in rows:
        counts[r["finish"]-1]+=1
    return tuple(counts)


def nar_card(html,names,target,venue,race_no):
    soup=BeautifulSoup(html,"html.parser")
    page=_compact(soup.get_text(" ",strip=True))
    if (not any(x in page for x in (target.isoformat(),target.strftime("%Y/%m/%d"),
                 f"{target.year}年{target.month}月{target.day}日",target.strftime("%Y年%m月%d日")))
            or venue not in page or not any(x in page for x in (f"{race_no}R",f"第{race_no}競走"))):
        return {}
    result={}
    for tr in soup.select("tr"):
        cells=tr.find_all(["td","th"],recursive=False)
        for i,cell in enumerate(cells):
            if not i:
                continue
            no=_compact(cells[i-1].get_text())
            if no not in names:
                continue
            for a in cell.select("a[href]"):
                u=urlparse(a["href"])
                if u.hostname not in (None,"www.keiba.go.jp","sp.keiba.go.jp","keiba.go.jp") or not any(p in u.path for p in ("RaceHorseInfo","HorseMarkInfo")):
                    continue
                code=parse_qs(u.query).get("k_lineageLoginCode",[])
                if len(code)!=1 or not re.fullmatch(r"\d{10,12}",code[0]) or normalize_name(a.get_text(" ",strip=True))!=normalize_name(names[no]):
                    continue
                # The published total certifies the completeness of dated rows.
                m=re.search(r"全(\d+)[-－](\d+)[-－](\d+)[-－](\d+)",_compact(tr.get_text(" ",strip=True)))
                if m:
                    value=(code[0],tuple(map(int,m.groups())))
                    if no in result and result[no]!=value:
                        return {}
                    result[no]=value
    return result if len({x[0] for x in result.values()})==len(result) else {}


def nar_rows(html,name,cutoff,expected):
    soup=BeautifulSoup(html,"html.parser")
    if not any(normalize_name(h.get_text(" ",strip=True))==normalize_name(name)
               for h in soup.select("h1,h2,h3,h4,h5,caption,li,span") if not h.find("table")):
        return None
    required=("年月日","競馬場","R","距離","着順")
    rows=[]
    seen=set()
    found=False
    for table in soup.select("table"):
        ix=None
        for tr in table.select("tr"):
            vals=[]
            for cell in tr.find_all(["td","th"],recursive=False):
                try:
                    span=max(1,min(20,int(cell.get("colspan",1))))
                except (ValueError,TypeError):
                    span=1
                vals.extend([_compact(cell.get_text(" ",strip=True))]*span)
            if all(k in vals for k in required):
                ix={k:vals.index(k) for k in required}
                found=True
                continue
            if ix is None or not vals:
                continue
            if len(vals)<=max(ix.values()):
                return None
            v=lambda k: vals[ix[k]]
            dt=day(v("年月日"))
            if not dt:
                return None
            f=_finish(v("着順"))
            if f==0:
                continue
            if f is None:
                return None
            venue=v("競馬場").removeprefix("J").removesuffix("競馬場")
            d=re.fullmatch(r"(芝|ダート|ダ|障)?(\d+)",v("距離"))
            if not d or not venue or not re.fullmatch(r"[1-9]|1[0-2]",v("R")) or dt in seen:
                return None
            seen.add(dt)
            # Numeric distance alone is not proof of surface at mixed tracks.
            ground=surface(d[1]) or ("障" if d[1]=="障" else None)
            if not ground and venue in NAR_CLASSES and venue not in ("盛岡","帯広"):
                ground="ダ"
            rows.append(dict(date=dt,venue=venue,surface=ground,distance=int(d[2]),finish=f))
    return certified_prefix(rows,cutoff,expected) if found else None


def certified_prefix(rows,cutoff,expected):
    """Accept a complete dated prefix, never a total older than the target.
    
    All four result counts must agree. Newer dated starts may be absent from
    the summary while the result list already includes them.
    """
    before=[r for r in rows if r["date"]<cutoff]
    ordered=sorted(rows,key=lambda r:r["date"])
    if totals(ordered)==tuple(expected):
        return before
    # The summary can be the pre-target total or any complete prefix between
    # that date and today. Do not accept a summary missing a pre-target start.
    for n in range(len(before),len(ordered)):
        if totals(ordered[:n])==tuple(expected):
            return before
    return None


def jra_rows(html,url,hid,name,cutoff):
    """Sportsnavi totals certify JRA scope only; do not assert overseas/NAR completeness."""
    from .jra_past_history_refresh import profile_runs
    from .jra_body_weight_alternates import _norm
    soup=BeautifulSoup(html,"html.parser")
    expected=[]
    for table in soup.select("table"):
        heads=[_norm(h.get_text(" ",strip=True)) for h in table.select("thead th")]
        if not all(k in heads for k in ("種別","1着","2着","3着","4着~","出走")):
            continue
        for tr in table.select("tbody tr"):
            vals=[_norm(c.get_text(" ",strip=True)) for c in tr.find_all(["td","th"],recursive=False)]
            if not vals or vals[0]!="合計" or len(vals)<=max(heads.index(k) for k in ("1着","2着","3着","4着~","出走")):
                continue
            raw=[vals[heads.index(k)] for k in ("1着","2着","3着","4着~","出走")]
            if all(re.fullmatch(r"\d+|[-―—]",v) for v in raw):
                nums=[int(v) if v.isdecimal() else 0 for v in raw]
                if sum(nums[:4])==nums[4]:
                    expected.append(nums[:4])
    if not expected:
        return None
    # Summary and individual results are updated on different schedules.
    # Require a certified complete prefix that covers every pre-target start.
    # A newer result must never be counted in the historical condition totals.
    all_runs=profile_runs(html,url,hid,name,date.max)
    if not all_runs or len({r["date"] for r in all_runs})!=len(all_runs):
        return None
    rows=[dict(date=day(r["date"]),venue=_venue_key(r["venue"]),surface=r["surface"],
               distance=r["distance"],finish=min(r["finish"],4)) for r in all_runs]
    if any(not r["date"] for r in rows):
        return None
    return certified_prefix(rows,cutoff,tuple(map(sum,zip(*expected))))


# Modern flat-course directions. Unknown/overseas and obstacle courses
# are not silently counted as either direction.
_LEFT = {"東京","中京","新潟","盛岡","浦和","船橋","川崎"}
_RIGHT = {"札幌","函館","福島","中山","京都","阪神","小倉","門別","水沢",
          "金沢","笠松","名古屋","園田","姫路","高知","佐賀"}


def course_turn(venue, ground, distance):
    venue = _venue_key(venue)
    if ground not in ("芝", "ダ"):
        return None
    distance = _distance_int(distance)
    if venue == "新潟" and ground == "芝":
        if distance is None:
            return None
        if distance == 1000:
            return "直線"
    if venue == "大井":
        if ground != "ダ" or distance is None:
            return None
        if distance == 1650:
            return "左"
        if distance in (1000, 1200, 1400, 1500, 1600, 1700, 1800, 2000, 2400, 2600):
            return "右"
        return None
    if venue in _LEFT:
        return "左"
    if venue in _RIGHT:
        return "右"
    return None


def summarize(rows,current, *, partial=None):
    venue=_venue_key(current.get("venue"))
    distance=_distance_int(current.get("distance"))
    ground=surface(current.get("surface"))
    if rows is None:
        return {}
    target=dict(venue=venue,surface=ground,distance=distance)
    result={}
    for key,fields in zip(KEYS,(("venue",),("surface","distance"),("venue","surface","distance"))):
        if not all(target[k] for k in fields):
            continue
        matched=[]
        unknown=False
        for r in rows:
            if any(r.get(k) is not None and r[k]!=target[k] for k in fields):
                continue
            if not all(r.get(k) is not None for k in fields):
                unknown=True
                continue
            matched.append(r)
        if not unknown:
            result[key]=list(totals(matched))
    # Same surface and same direction; distance and venue may differ.
    turn=course_turn(venue,ground,distance)
    if turn in ("左","右"):
        matched=[]
        unknown=False
        for row in rows:
            rg=row.get("surface")
            if rg is not None and rg!=ground:
                continue
            rt=course_turn(row.get("venue"),rg,row.get("distance"))
            if rg is None or rt is None:
                unknown=True
            elif rt==turn:
                matched.append(row)
        if not unknown:
            result["record_turn"]=list(totals(matched))
        elif partial is not None and matched:
            partial["partial_turn"] = list(totals(matched))
    return result


def partial_turn(h):
    """Display-only evidence. Never write partial results to the career totals."""
    from .condition_evidence_capture import past_rows
    from .condition_fit import _turn_key

    facts = h.get("explorer_facts") or {}
    cur = facts.get("current_condition") or {}
    venue, ground = _venue_key(cur.get("venue")), surface(cur.get("surface"))
    turn = course_turn(venue, ground, cur.get("distance"))
    ctx = h.get("race_context") or {}
    cutoff = day(ctx.get("race_date") or ctx.get("date") or ctx.get("開催日"))
    if not cutoff or turn not in ("左", "右"):
        return None

    record = h.get("career_condition_records")
    valid = overlay([h], {str(h.get("no")): record})[0].get("career_condition_records") or {}
    counts = valid.get("counts") or {}

    def positive(v):
        return isinstance(v, list) and len(v) == 4 and all(type(n) is int and n >= 0 for n in v) and sum(v) > 0

    if positive(valid.get("partial_turn")):
        return valid["partial_turn"], "全履歴のうち馬場と回りを確認できた分"

    # A venue total is usable only on single-surface, single-direction tracks.
    # Else only the exact surface and distance are guaranteed to match.
    single = (venue in NAR_CLASSES and venue not in ("大井", "盛岡", "帯広") and ground == "ダ")
    base = counts.get("record_venue") if single else None
    whole_venue = positive(base)
    if not whole_venue:
        base = counts.get("record_venue_distance")
    has_base = positive(base)
    extra = []
    for r in past_rows(h, cutoff):
        v, dist, f = r["venue"], r["distance"], _finish(r["finish"])
        if not f or r["surface"] != ground or course_turn(v, ground, dist) != turn:
            continue
        if h.get("mode") == "jra" and v not in JRA_VENUES:
            continue
        if _turn_key(r.get("past_turn")) in ({"左","右","直"} - {turn}):
            continue
        if has_base and v == venue and (whole_venue or not isinstance(dist, int)
                                         or dist == _distance_int(cur.get("distance"))):
            continue
        extra.append(dict(finish=f))
    if has_base or extra:
        result = [a+b for a,b in zip(base if has_base else [0]*4, totals(extra))]
        source = ("同場" if whole_venue else "同場同距離") + "の成績" if has_base else ""
        if extra:
            source += ("と重複しない" if has_base else "") + "保存済みの近走"
        return result, source
    return None


def fetch(view,rid,info,mode,*,get,timeout=10, budget=6, only_numbers=None, official_profiles=None):
    deadline=monotonic()+budget
    from .jra_body_weight_history import _response
    cutoff=day(info.get("race_date") or info.get("date") or info.get("開催日"))
    if not cutoff:
        return {}
    names={str(h.get("no")):h.get("name") for h in view}
    if len(names)!=len(view) or not all(re.fullmatch(r"[1-9]\d*",n) and normalize_name(v) for n,v in names.items()):
        return {}
    try:
        if mode=="nar":
            from .nar_class_history_official import VENUES
            meet=VENUES.get(rid[4:6]) if re.fullmatch(r"20\d{10}",rid) else None
            if not meet or rid[:4]+rid[6:10]!=cutoff.strftime("%Y%m%d"):
                return {}
            baba,venue=meet
            card=f"https://www.keiba.go.jp/KeibaWeb/TodayRaceInfo/DebaTable?k_babaCode={baba}&k_raceDate={cutoff:%Y/%m/%d}&k_raceNo={int(rid[-2:])}"
            mapping=dict(official_profiles or {})
            if not mapping:
                mapping=nar_card(_response(get,card,timeout=min(timeout,5)),names,cutoff,venue,int(rid[-2:]))
            jobs=[(no,names[no],hid,expected) for no,(hid,expected) in mapping.items()]
        elif mode=="jra":
            from .jra_body_weight_sports_history import parse_racecard_ids
            from .jra_body_weight_alternates import sources
            identity=dict(mode="jra",race_id=rid,horses=[dict(horse_no=int(n),name=v) for n,v in names.items()])
            card=dict(sources(identity,info))["sportsnavi"]
            mapping=parse_racecard_ids(_response(get,card,timeout=min(timeout,3)),card,identity,info)
            jobs=[(str(no),name,hid,None) for no,(name,hid) in mapping.items()]
        else:
            return {}
    except Exception:
        return {}
    if only_numbers is not None:
        jobs=[j for j in jobs if j[0] in only_numbers]
    by_no={str(h["no"]):h for h in view}
    def one(job):
        no,name,hid,expected=job
        try:
            url=("https://www.keiba.go.jp/KeibaWeb/DataRoom/HorseMarkInfo?k_lineageLoginCode="+hid if mode=="nar"
                 else "https://sports.yahoo.co.jp/keiba/directory/horse/"+hid)
            raw=_response(get,url,timeout=min(timeout,5))
            rows=nar_rows(raw,name,cutoff,expected) if mode=="nar" else jra_rows(raw,url,hid,name,cutoff)
            if rows is None:
                return no,None
            facts=by_no[no].get("explorer_facts") or {}
            # Source must agree with every dated saved start in its scope.
            for saved in facts.get("runs") or []:
                d=day(saved.get("date"))
                f=_finish(saved.get("finish"))
                v=_venue_key(saved.get("venue"))
                if d and d<cutoff and f and v and (mode=="nar" or v in JRA_VENUES):
                    if not any(r["date"]==d and r["venue"]==v and r["finish"]==f for r in rows):
                        return no,None
            current=facts.get("current_condition") or {}
            partial = {}
            counts=summarize(rows,current,partial=partial)
            if not counts and not partial:
                return no,None
            from datetime import datetime, timezone
            return no,dict(version=VERSION,cutoff=cutoff.isoformat(),name=normalize_name(name),
                           acquired_at=datetime.now(timezone.utc).isoformat(),
                           current=dict(current),scope="通算" if mode=="nar" else "中央通算",
                           counts=counts,source=url,starts=len(rows),**partial)
        except Exception:
            return no,None
    remaining=deadline-monotonic()
    if not jobs or remaining<=0:
        return {}
    pool=ThreadPoolExecutor(max_workers=4)
    futures=[]
    try:
        futures=[pool.submit(one,job) for job in jobs]
        done,_=wait(futures,timeout=remaining)
        output={}
        for f in done:
            try:
                no,r=f.result()
                if r:
                    output[no]=r
            except Exception:
                continue
        return output
    finally:
        pool.shutdown(wait=False,cancel_futures=True)


def overlay(view,cache):
    out=[]
    for h in view:
        item=dict(h)
        item.pop("career_condition_records",None)
        r=cache.get(str(h.get("no")))
        ctx=h.get("race_context") or {}
        cutoff=day(ctx.get("race_date") or ctx.get("date") or ctx.get("開催日"))
        current=(h.get("explorer_facts") or {}).get("current_condition") or {}
        if (isinstance(r,dict) and isinstance(r.get("counts"),Mapping)
                and r.get("version")==VERSION and cutoff
                and r.get("cutoff")==cutoff.isoformat() and r.get("name")==normalize_name(h.get("name"))
                and r.get("current")==current):
            item["career_condition_records"]=r
        out.append(item)
    return out


def display_cells(h):
    r=h.get("career_condition_records") or {}
    valid=overlay([h],{str(h.get("no")):r})[0].get("career_condition_records") or {}
    scope=valid.get("scope")
    out={}
    for key in KEYS:
        counts=(valid.get("counts") or {}).get(key)
        out[key]=("-".join(map(str,counts))+"（"+scope+"）"
                  if scope in ("通算","中央通算") and isinstance(counts,list) and len(counts)==4
                  and all(type(n)==int and n>=0 for n in counts) else None)
    out["condition_record_scope"]=scope
    current=(h.get("explorer_facts") or {}).get("current_condition") or {}
    out["condition_turn"]=course_turn(current.get("venue"),surface(current.get("surface")),current.get("distance"))
    return out


def safe_refresh(view,rid,info,mode,cache,*,get,requested=False,timeout=3,budget=6,fetcher=None):
    """Optional read-only enrichment must never block the primary view."""
    cache=dict(cache) if isinstance(cache,Mapping) else {}
    status="unchanged"
    if requested:
        pool=ThreadPoolExecutor(max_workers=1)
        future=None
        try:
            future=pool.submit(fetcher or fetch,view,rid,info,mode,get=get,timeout=timeout,budget=budget)
            fresh=future.result(timeout=budget+0.2)
            if isinstance(fresh,Mapping):
                for k,v in fresh.items():
                    if isinstance(v,dict):
                        key=str(k)
                        prior=cache.get(key)
                        if isinstance(prior,dict) and all(prior.get(x)==v.get(x) for x in ("version","cutoff","name","current","scope")):
                            v=dict(v,counts={**(prior.get("counts") or {}),**(v.get("counts") or {})})
                        cache[key]=v
                status="updated" if fresh else "unavailable"
            else:
                status="unavailable"
        except Exception:
            status="unavailable"
        finally:
            pool.shutdown(wait=False,cancel_futures=True)
    try:
        shown=overlay(view,cache)
        return shown,cache,status
    except Exception:
        return view,{},"unavailable"


def restore_record(horse, observation):
    """Recover dated career totals from already identity-matched observation."""
    c=observation.get("career") or {}
    current=(horse.get("explorer_facts") or {}).get("current_condition") or {}
    saved=observation.get("condition") or {}
    if not isinstance(c,Mapping) or not isinstance(saved,Mapping):
        return None
    if not all(current.get(k) for k in ("venue","surface","distance")):
        return None
    if (_venue_key(saved.get("venue")) != _venue_key(current.get("venue"))
            or surface(saved.get("surface")) != surface(current.get("surface"))
            or _distance_int(saved.get("distance")) != _distance_int(current.get("distance"))):
        return None
    scope=c.get("scope")
    if scope != ("中央通算" if horse.get("mode")=="jra" else "通算"):
        return None
    counts=c.get("counts") or {}
    if not isinstance(counts,Mapping) or not counts or any(
        k not in KEYS or not isinstance(v,list) or len(v)!=4 or any(type(n)!=int or n<0 for n in v)
        for k,v in counts.items()):
        return None
    record=dict(version=VERSION,cutoff=observation.get("race_date"),
                name=normalize_name(horse.get("name")),current=dict(current),scope=scope,
                counts={k:list(v) for k,v in counts.items()},source=c.get("source"),acquired_at=c.get("acquired_at"))
    return overlay([horse],{str(horse.get("no")):record})[0].get("career_condition_records")
