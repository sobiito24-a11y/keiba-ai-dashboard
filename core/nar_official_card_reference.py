"""One dated public NAR card, shared by reference-only refresh paths."""
from datetime import date, datetime
import re
import unicodedata
from urllib.parse import urlparse, parse_qs, urlencode
from bs4 import BeautifulSoup
from .game_ui_frames import normalize_name
from .nar_past_reference import location
from .nar_class_history_official import VENUES
from .past_clock_evidence import passing_endpoints, going, clock
from .youth_past_evidence import parse_late3f

BASE="https://www.keiba.go.jp/KeibaWeb/TodayRaceInfo/DebaTable"

def _text(v):
    return unicodedata.normalize("NFKC",str(v or "")).strip()

def _compact(v):
    return re.sub(r"\s+","",_text(v))

def _link(a):
    u=urlparse(a.get("href",""))
    if u.hostname not in (None,"www.keiba.go.jp","sp.keiba.go.jp","keiba.go.jp"):
        return None,None
    return u,parse_qs(u.query)

def _grid(table):
    pending={}
    for tr in table.find_all("tr"):
        if tr.find_parent("table") is not table:
            continue
        row={}
        for i,(cell,n) in list(pending.items()):
            row[i]=cell
            if n<=1:del pending[i]
            else:pending[i]=(cell,n-1)
        pos=0
        for cell in tr.find_all(["td","th"],recursive=False):
            while pos in row:pos+=1
            try:
                span=int(cell.get("colspan",1));height=int(cell.get("rowspan",1))
            except (ValueError,TypeError):return
            if not 1<=span<=32 or not 1<=height<=32:return
            for i in range(pos,pos+span):
                if i in row:return
                row[i]=cell
                if height>1:pending[i]=(cell,height-1)
            pos+=span
        yield row

def _groups(soup,names):
    """Horse link + adjacent explicit number. Rowspan retains physical columns."""
    for table in soup.find_all("table"):
        groups={};active=None
        for row in _grid(table):
            identified=[]
            for i,cell in row.items():
                if i-1 not in row:continue
                no=_compact(row[i-1].get_text())
                if no not in names:continue
                for a in cell.find_all("a",href=True):
                    u,q=_link(a)
                    if not u or not any(k in u.path for k in ("HorseMarkInfo","RaceHorseInfo")):continue
                    code=q.get("k_lineageLoginCode",[])
                    if len(code)==1 and re.fullmatch(r"\d{10,12}",code[0]) and normalize_name(a.get_text(" ",strip=True))==normalize_name(names[no]):
                        identified.append((no,code[0],i))
            if identified:
                unique=set(identified)
                if len(unique)!=1:active=None;continue
                no,hid,name_col=next(iter(unique))
                if no in groups and groups[no]["hid"]!=hid:
                    return {}
                active=no
                groups.setdefault(no,dict(hid=hid,name_col=name_col,rows=[]))
            if active is not None:groups[active]["rows"].append(row)
        if groups:
            return groups
    return {}

def _race_key(a):
    u,q=_link(a)
    if not u or "RaceMarkTable" not in u.path:return None
    try:
        day=date.fromisoformat(q["k_raceDate"][0].replace("/","-"))
        baba=q["k_babaCode"][0];rr=int(q["k_raceNo"][0])
        code,venue=next((c,v) for c,(b,v) in VENUES.items() if b==baba)
        if not 1<=rr<=12:return None
        return day,venue,f"{day:%Y}{code}{day:%m%d}{rr:02d}"
    except (KeyError,ValueError,IndexError,StopIteration):return None

def _runs(group,cutoff):
    bycol={}
    for row in group["rows"]:
        for i,cell in row.items():
            if i<=group["name_col"]:continue
            bycol.setdefault(i,{})[id(cell)]=cell
    out={}
    for cells in bycol.values():
        nodes=list(cells.values())
        links={k for c in nodes for a in c.find_all("a",href=True) if (k:=_race_key(a))}
        if len(links)!=1:continue
        when,venue,rid=next(iter(links))
        if when>=cutoff:continue
        date_raw=when.strftime("%y.%m.%d")
        starts=[];measured=[]
        for c in nodes:
            s=_text(c.get_text(" ",strip=True))
            m=re.search(r"(?<!\d)([1-9]\d*)\s+"+re.escape(date_raw)+r"\s+(稍重|不良|良|重|稍|不)\s+(\d{1,2})頭",s)
            dm=re.search(re.escape(venue)+r"(?:ナ)?\s*([左右直])\s*(\d{3,4})\s+\d{1,2}番",s)
            if m and dm and 1<=int(m[1])<=int(m[3])<=40:
                starts.append((int(m[1]),int(m[3]),going(m[2]),dm[1],int(dm[2])))
            tm=re.fullmatch(r"(\d{1,2}:\d{2}\.\d{1,2})\s+([\d\-－\s]+)\s+(\d{2}\.\d)",s)
            if tm and clock(tm[1]) and parse_late3f(tm[3]) is not None:
                measured.append((tm[1],tm[2],parse_late3f(tm[3])))
        if len(set(starts))!=1 or len(set(measured))!=1:continue
        finish,heads,ground,turn,dist=starts[0];time,passing,late=measured[0]
        initial,last=passing_endpoints(passing,heads)
        run=dict(date=when.isoformat(),venue=venue,race_id=rid,distance=dist,finish=finish,
                 surface="ダ" if venue!="盛岡" else None,past_turn=turn,past_head_count=heads,
                 finish_time=time,past_going=ground,past_late3f_seconds=late,
                 past_initial_position=initial,past_last_position=last,source="nar_official_card")
        out[rid]=run
    return sorted(out.values(),key=lambda r:r["date"],reverse=True)

def parse(html,identity,info):
    baba,day,rr,venue=location(identity,info)
    cutoff=datetime.strptime(day,"%Y%m%d").date()
    soup=BeautifulSoup(html,"html.parser")
    heading="".join(_compact(x.get_text(" ",strip=True)) for x in soup.select("h1,h2,h3,h4,h5,caption"))
    day_labels=(f"{cutoff.year}年{cutoff.month}月{cutoff.day}日",cutoff.strftime("%Y年%m月%d日"),cutoff.isoformat(),cutoff.strftime("%Y/%m/%d"))
    if not any(x in heading for x in day_labels) or venue not in heading or not any(x in heading for x in (f"第{rr}競走",f"{rr}R")):
        raise ValueError("地方公式出馬表の開催日・会場・R不一致")
    names={str(h["horse_no"]):h["name"] for h in identity["horses"]}
    groups=_groups(soup,names)
    if set(groups)!=set(names):raise ValueError("地方公式出馬表の全馬番・馬名照合不足")
    weights={};histories={};profiles={}
    for no,g in groups.items():
        # Exact current-weight cell only; prior weights contain rider/odds.
        cells={id(c):c for row in g["rows"] for c in row.values()}
        candidates=set();totals=set()
        for c in cells.values():
            s=_compact(c.get_text(" ",strip=True))
            m=re.fullmatch(r"(\d{3})\(([+\-−]?\d{1,2}|±0)\)",s)
            if m and 250<=int(m[1])<=750:
                candidates.add((int(m[1]),int(m[2].replace("±","").replace("−","-"))))
            for total in re.finditer(r"全(\d+)[-－](\d+)[-－](\d+)[-－](\d+)",s):
                totals.add(tuple(map(int,total.groups())))
        if len(candidates)==1:weights[no]=next(iter(candidates))
        if len(totals)==1:profiles[no]=(g["hid"],next(iter(totals)))
        histories[no]=_runs(g,cutoff)
    url=BASE+"?"+urlencode(dict(k_babaCode=baba,k_raceDate=cutoff.strftime("%Y/%m/%d"),k_raceNo=rr))
    result=dict(weights=weights,histories=histories,profiles=profiles,url=url)
    # Same verified official response; independent color-only evidence.
    from .class_font_reference import from_card_title, KEY
    if current:=from_card_title(soup,identity["race_id"],info,url):
        result[KEY]=current
    return result

def fetch(result,*,get=None,timeout=8):
    import requests
    from .race_odds import identity_from_result
    identity=identity_from_result(result);info=result.race_info or {}
    baba,day,rr,_=location(identity,info)
    cutoff=datetime.strptime(day,"%Y%m%d").date()
    response=(get or requests.get)(BASE,params=dict(k_babaCode=baba,k_raceDate=cutoff.strftime("%Y/%m/%d"),k_raceNo=rr),
        headers={"User-Agent":"Mozilla/5.0"},timeout=timeout)
    response.raise_for_status()
    u,q=_link({"href":response.url})
    if not u or u.scheme!="https" or u.hostname!="www.keiba.go.jp" or u.path!=urlparse(BASE).path or q.get("k_babaCode")!=[baba] or q.get("k_raceNo")!=[str(rr)] or q.get("k_raceDate")!=[cutoff.strftime("%Y/%m/%d")]:
        raise ValueError("地方公式出馬表の応答URL不一致")
    return parse(response.content,identity,info)
