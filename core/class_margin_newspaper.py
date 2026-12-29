"""Capture only published prior-run facts from the already acquired newspaper.
No network, model recalculation, or changes to the existing prediction tables.
"""
from datetime import date
from collections.abc import Mapping
import re
from bs4 import BeautifulSoup
from .class_margin_comparison import signed_margin, text, late_rank
from .course_evidence_comparison import day, integer, seconds, current_condition, condition
from .past_race_date import VENUES
from .newspaper_v2_past_headers import NAR_ID_VENUES

VERSION = "class-margin-newspaper-v1"

def node_text(node, selector):
    found = node.select_one(selector)
    return text(found.get_text(" ", strip=True)) if found else ""

def name_key(value):
    return "".join(text(value).split())

def capture(html, race_id, race_date, mode):
    cutoff = day(race_date)
    if not isinstance(html,(str,bytes)) or not html or not cutoff or not re.fullmatch(r"20\d{10}",str(race_id)) or mode not in ("jra","nar"):
        return {}
    soup = BeautifulSoup(html,"lxml")
    ids = set()
    for node in soup.select('link[rel="canonical"],meta[property="og:url"]'):
        ids.update(re.findall(r'(?:race_id=|/race/)(20\d{10})(?!\d)', str(node.get("href") or node.get("content") or "")))
    if ids != {str(race_id)}:
        return {}
    horses = {}
    duplicate = set()
    for block in soup.select("dl.HorseList"):
        no = integer(node_text(block,"dt.Waku_Horse"))
        name = name_key(node_text(block,"dt.HorseName a, .Horse_Info .Horse02 a") or node_text(block,"dt.HorseName"))
        if not no or not name:
            continue
        key = str(no)
        if key in horses:
            duplicate.add(key)
            continue
        runs = []
        seen = set()
        ambiguous = set()
        for i,cell in enumerate(block.select(".Past_Wrapper li.Past")[:3]):
            links = {pid for a in cell.select("a[href]") for pid in re.findall(r'(?:/race/|race_id=)(20\d{10})(?!\d)',str(a.get("href") or ""))}
            mm = re.fullmatch(r'(\d{1,2})/(\d{1,2})\s*([^\d]+?)\s*(?:(\d{1,2})R)?',node_text(cell,".Data01"))
            surface = re.fullmatch(r'(芝|ダ)(\d{3,4})(?:m)?',node_text(cell,".Data09"))
            finish = integer(node_text(cell,".Data04"))
            if len(links)!=1 or not mm or not surface or not finish:
                continue
            pid = next(iter(links))
            try:
                when = date(int(pid[:4]),int(mm[1]),int(mm[2]))
            except ValueError:
                continue
            if (mm[4] and int(mm[4])!=int(pid[-2:])) or when>=cutoff:
                continue
            # The past race itself determines ID semantics, not the current field.
            code = pid[4:6]
            if mode=="nar" and code in VENUES and VENUES[code] != mm[3].strip():
                continue
            if mode=="nar" and code not in VENUES and (pid[6:10]!=when.strftime("%m%d") or
                    (code in NAR_ID_VENUES and NAR_ID_VENUES[code] != mm[3].strip())):
                continue
            if when in seen:
                ambiguous.add(when.isoformat())
                continue
            seen.add(when)
            margin = signed_margin(node_text(cell,".Data23"),finish)
            clock = node_text(cell,".Data12")
            going = node_text(cell,".Data11")
            going = {"稍":"稍重","不":"不良"}.get(going,going)
            heads_match = re.match(r'(\d+)頭',node_text(cell,".Data05"))
            heads = int(heads_match[1]) if heads_match else None
            late_node = cell.select_one(".Data21")
            rank_match = re.search(r'\bRankData_(\d+)\b'," ".join(late_node.get("class",[]))) if late_node else None
            late_match = re.fullmatch(r"(?:後\s*)?(\d{2}\.\d)",node_text(cell,".Data21"))
            late_seconds = late_match[1] if late_match else None
            corners = [integer(c.get_text(strip=True)) for c in cell.select(".Corner")]
            corner = corners[-1] if corners and corners[-1] and heads and corners[-1]<=heads else None
            item = dict(label=("前走","2走前","3走前")[i],date=when.isoformat(),race_id=pid,
                        venue=mm[3].strip(),surface=surface[1],distance=int(surface[2]),finish=str(finish),
                        race_name=node_text(cell,".RaceName"),finish_margin=str(margin) if margin is not None else None,
                        finish_time=clock if seconds(clock) is not None else None,past_going=going if going in ("良","稍重","重","不良") else None,
                        past_head_count=heads,past_corner4=corner,
                        past_late3f_seconds=late_seconds,past_late3f_rank=int(rank_match[1]) if rank_match else None,
                        past_late3f_field=heads)
            if late_rank(item) is None:
                item["past_late3f_rank"]=None
            runs.append(item)
        horses[key] = {"name":name,"runs":[r for r in runs if r["date"] not in ambiguous]}
    for key in duplicate:
        horses.pop(key,None)
    return dict(version=VERSION,race_id=str(race_id),date=cutoff.isoformat(),mode=mode,horses=horses)

def attach(result, html_files):
    from .newspaper_v2_inputs import race_id
    info = getattr(result,"race_info",{}) or {}
    html = (html_files or {}).get("newspaper") or (html_files or {}).get("newspaper_context") or ""
    packet = capture(html,race_id(result),info.get("race_date") or info.get("date") or info.get("開催日"),getattr(result,"race_mode",None))
    if packet and packet["horses"]:
        debug = dict(getattr(result,"debug_info",{}) or {})
        debug["class_margin_observations"] = packet
        result.debug_info = debug
    return result

def overlay(view, result, rid):
    packet = (getattr(result,"debug_info",{}) or {}).get("class_margin_observations") or {}
    if not isinstance(packet,Mapping) or packet.get("version")!=VERSION or packet.get("race_id")!=str(rid):
        return view
    horses = packet.get("horses") or {}
    if not isinstance(horses,Mapping):
        return view
    new=[]
    for horse in view:
        item = horses.get(str(horse.get("no"))) or {}
        ctx = horse.get("race_context") or {}
        cutoff = day(ctx.get("race_date") or ctx.get("date") or ctx.get("開催日"))
        if (not isinstance(item,Mapping) or not cutoff or packet.get("date")!=cutoff.isoformat()
                or packet.get("mode")!=horse.get("mode") or item.get("name")!=name_key(horse.get("name"))):
            new.append(horse)
            continue
        runs = item.get("runs")
        if not isinstance(runs,list):
            new.append(horse)
            continue
        # Preserve existing past-class evidence on the same dated, same horse run.
        # Never overwrite an observed newspaper fact with an inferred value.
        originals = (horse.get("explorer_facts") or {}).get("runs") or ()
        merged=[]
        for run in runs[:3]:
            if not isinstance(run,Mapping):
                continue
            when=day(run.get("date"))
            if not when or when>=cutoff:
                continue
            exact=[r for r in originals if isinstance(r,Mapping) and day(r.get("date"))==when and
                   condition(r)==condition(run) and integer(r.get("finish"))==integer(run.get("finish"))
                   and (not r.get("race_id") or str(r["race_id"])==str(run.get("race_id")))]
            extra = dict(exact[0]) if len(exact)==1 else {}
            extra.update({k:v for k,v in run.items() if v is not None and v!=""})
            merged.append(extra)
        new.append(dict(horse,class_margin_runs=merged) if merged else horse)
    return new
