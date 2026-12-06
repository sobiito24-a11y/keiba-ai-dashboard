"""Independent display-only prior result sources.

Route by the historical race, never the horse's current jurisdiction.
Require the final source URL and published date/venue to agree with the
saved historical coordinates before accepting the named result table.
"""
import re
from urllib.parse import urlparse,parse_qs,urlencode
from bs4 import BeautifulSoup
from .game_ui_frames import normalize_name
from .race_matchup_display import observed_time,_day
from .past_clock_evidence import going,corner4,initial_position,last_position
from .youth_past_evidence import parse_late3f
from .nar_class_history_official import VENUES

JRA={"01":"札幌","02":"函館","03":"福島","04":"新潟","05":"東京","06":"中山","07":"中京","08":"京都","09":"阪神","10":"小倉"}


def alternate_url(rid,run):
    d=_day(run.get("date"));code=rid[4:6]
    if not d or rid[:4]!=str(d.year):return None
    if code in JRA and run.get("venue")==JRA[code]:
        return "https://sports.yahoo.co.jp/keiba/race/result/"+rid[2:]
    if code in VENUES:
        baba,venue=VENUES[code]
        if run.get("venue")==venue and rid[6:10]==d.strftime("%m%d"):
            return "https://www.keiba.go.jp/KeibaWeb/TodayRaceInfo/RaceMarkTable?"+urlencode(dict(
                k_babaCode=baba,k_raceDate=d.strftime("%Y/%m/%d"),k_raceNo=int(rid[-2:])))
    return None


def parse_result(html,url,rid,run,expected_heads=None):
    wanted=alternate_url(rid,run)
    if not wanted:return {}
    a,b=urlparse(url or ""),urlparse(wanted)
    if (a.scheme,a.hostname,a.path,parse_qs(a.query))!=(b.scheme,b.hostname,b.path,parse_qs(b.query)):
        return {}
    soup=BeautifulSoup(html or "","html.parser")
    d=_day(run["date"])
    # Date/venue must appear together in the published heading, not merely
    # elsewhere in an unrelated archive link or runner's profile.
    headings=[normalize_name(n.get_text(" ",strip=True)) for n in soup.select("h1,h2,h3,h4,h5,caption,.race-header,.race-info,.hr-predictRaceInfo,.raceData,.raceData01")]
    dates=(f"{d.year}年{d.month}月{d.day}日",d.strftime("%Y年%m月%d日"),d.isoformat(),d.strftime("%Y/%m/%d"))
    # Some sources split the heading and date into adjacent elements.
    combined="".join(headings)
    if not (any(v in combined for v in dates) and normalize_name(run["venue"]) in combined):
        return {}
    if a.hostname=="www.keiba.go.jp" and not any(f"第{int(rid[-2:])}競走" in h for h in headings):
        return {}
    if a.hostname=="sports.yahoo.co.jp":
        number=soup.select_one(".hr-predictRaceInfo__raceNumber")
        if not number or normalize_name(number.get_text())!=f"{int(rid[-2:])}R":return {}
    aliases={"finish":("着順",),"name":("馬名","馬名性齢/馬体重/B"),"time":("タイム","走破タイム","タイム着差"),
             "late":("上り","上がり","上り3F","上がり3F","後3F","上り3ハロン","上がり3ハロン","通過順位上がり3Fタイム"),
             "passing":("通過順","通過","コーナー通過順","通過順位上がり3Fタイム"),"no":("馬番",)}
    corner_labels={normalize_name(n.get_text(" ",strip=True)) for n in soup.select("th,td")}
    recorded_corners={i for i in range(1,5) if f"{i}コーナー" in corner_labels or f"第{i}コーナー" in corner_labels}
    tables=[]
    for table in soup.select("table"):
        ix=None;found={};bad=False;seen_no=set();provider_shape=False
        for tr in table.select("tr"):
            hs=tr.find_all("th",recursive=False)
            if hs:
                keys=[normalize_name(h.get_text(" ",strip=True)) for h in hs]
                candidate={k:next((keys.index(v) for v in vals if v in keys),None) for k,vals in aliases.items()}
                if all(candidate[k] is not None for k in ("finish","name","time","late")):
                    ix={k:v for k,v in candidate.items() if v is not None}
                    provider_shape=(a.hostname=="sports.yahoo.co.jp" and "hr-table" in table.get("class",[]) and "通過順位上がり3Fタイム" in keys) or (a.hostname=="www.keiba.go.jp" and "上がり3F" in keys and "コーナー通過順" in keys and "所属" in keys)
                continue
            if ix is None:continue
            cells=tr.find_all("td",recursive=False)
            if not cells:continue
            if len(cells)<=max(ix.values()):bad=True;continue
            def val(k):return normalize_name(cells[ix[k]].get_text(" ",strip=True))
            cell=cells[ix["name"]]
            link=cell.find("a")
            name=normalize_name(link.get_text(" ",strip=True)) if link else val("name")
            name=re.sub(r"^(?:\[J\]|\[地\]|\[外\])","",name)
            finish=val("finish")
            t=observed_time(normalize_name(next(iter(cells[ix["time"]].stripped_strings),"")))
            late_cell=cells[ix["late"]]
            late_node=late_cell.find("p") if ix.get("passing")==ix["late"] else None
            late=parse_late3f(late_node.get_text(" ",strip=True) if late_node else val("late"))
            if "no" in ix:
                no=val("no")
                if not re.fullmatch(r"[1-9]\d*",no) or no in seen_no:bad=True
                seen_no.add(no)
            if not name or name in found or not re.fullmatch(r"[1-9]\d*",finish) or not t:
                bad=True;continue
            row=dict(finish=int(finish),finish_time=t,past_late3f_seconds=late)
            if "passing" in ix:
                v=normalize_name(next(iter(cells[ix["passing"]].stripped_strings),""))
                initial=initial_position(v,expected_heads)
                if initial is not None:row["past_initial_position"]=initial
                last=last_position(v,expected_heads)
                if last is not None:row["past_last_position"]=last
                if re.fullmatch(r"0*[1-9]\d*(?:[-－]0*[1-9]\d*){3}",v):
                    c=corner4(" ".join(str(int(x)) for x in re.split(r"[-－]",v)))
                    if c:row["past_corner4"]=c
                elif 4 in recorded_corners and re.fullmatch(r"0*[1-9]\d*(?:[-－]0*[1-9]\d*){1,2}",v):
                    positions=re.split(r"[-－]",v)
                    if len(positions)==len(recorded_corners):row["past_corner4"]=int(positions[-1])
            found[name]=row
        if ix is not None:tables.append((found,bad,provider_shape and len(seen_no)==len(found)))
    if len(tables)!=1:return {}
    found,bad,provider_shape=tables[0]
    # Only explicit field sizes support a complete-field rank.
    sizes={int(n) for n in re.findall(r"(?<!\d)([1-9]\d?)頭",combined)}
    if expected_heads and 1<expected_heads<=40:sizes.add(expected_heads)
    expected=next(iter(sizes)) if len(sizes)==1 else None
    # Full published result table, unique runner numbers and intact rows.
    if not sizes and provider_shape and not bad and 1<len(found)<=40 and not soup.select(".pagination,.pager,.hr-pagination"):
        expected=len(found)
    if (not bad and expected and len(found)==expected and all(r["past_late3f_seconds"] is not None for r in found.values())
        and all(r["finish"]==1+sum(q["finish"]<r["finish"] for q in found.values()) for r in found.values())):
        for row in found.values():
            row["past_late3f_rank"]=1+sum(q["past_late3f_seconds"]<row["past_late3f_seconds"] for q in found.values())
            row["past_late3f_field"]=expected
    # Use only an explicitly labelled track condition.
    m=re.search(r"馬場[:：]?(稍重|不良|良|稍|重|不)(?![一-龥])",combined)
    if m:
        for row in found.values():row["past_going"]=going(m[1])
    return found
