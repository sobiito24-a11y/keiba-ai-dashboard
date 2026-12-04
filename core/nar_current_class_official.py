"""NAR current race class, from the official pre-race menu only.

No odds, results or model inputs are read. Identity is exact date/venue/race.
The verified menu is also available for already saved 2026-12-04 Kasamatsu races.
"""
from datetime import date
from urllib.parse import urlparse, parse_qs
import re
import unicodedata
from bs4 import BeautifulSoup
from .nar_class_history_official import VENUES

BASE="https://www.keiba.go.jp/KeibaWeb/TodayRaceInfo/RaceList"
CODES={**VENUES,"65":("3","帯広")}
VERIFIED_KASAMATSU={"01":"C11","02":"C10","03":"C9","04":"C8","05":"A3","06":"C7",
                    "07":"C6","08":"C5","09":"C4","10":"A2"}

# Official 2026-12-04 menu titles, with original mixed group membership.
VERIFIED_DAY = {
    "2026471204": VERIFIED_KASAMATSU,
    "2026441204": {"01":"C2二","02":"C2三 四 五","03":"2歳新馬","04":"2歳新馬",
        "05":"C2三 四 五","06":"C2三 四 五","07":"2歳一選抜","08":"C1二 三 四",
        "09":"C1二 三 四","10":"C1二 三 四選抜特別","11":"B3四選抜特別","12":"B3三選抜特別"},
    "2026501204": {"01":"C3二3歳以上","02":"2歳初出走","03":"2歳未勝利","04":"C3一3歳以上",
        "05":"C3 3歳以上","06":"C2 3歳以上","07":"C2二3歳以上","08":"C2一3歳以上",
        "09":"C1 3歳以上特別","10":"C1 3歳以上特別","11":"A2B1 3歳以上","12":"B2 3歳以上特別"},
}

def compact(value):
    return re.sub(r"\s+","",unicodedata.normalize("NFKC",str(value or "")))

def identity(rid,info):
    rid=str(rid or "")
    if not re.fullmatch(r"20\d{10}",rid) or rid[4:6] not in CODES:
        return None
    baba,venue=CODES[rid[4:6]]
    try:
        day=date.fromisoformat(rid[:4]+"-"+rid[6:8]+"-"+rid[8:10])
        stated=date.fromisoformat(str(info.get("race_date") or info.get("date"))[:10].replace("/","-"))
    except (ValueError,TypeError):
        return None
    if stated!=day or compact(info.get("racecourse") or info.get("venue") or info.get("競馬場")).removesuffix("競馬場").removesuffix("ば")!=venue:
        return None
    no=int(rid[-2:])
    return (baba,venue,day,no) if 1<=no<=12 else None

def source_url(baba,day,no):
    return BASE+"?k_babaCode="+baba+"&k_raceDate="+day.strftime("%Y/%m/%d")+"&k_raceNo="+str(no)

def label_from_title(venue,title):
    """Extract complete class suffix, never a partial mixed-class fragment."""
    from .class_index_context import display_parse_class
    text=unicodedata.normalize("NFKC",str(title or "")).strip()
    if not text:
        return None
    if display_parse_class(venue,text):
        return text
    # Full-width letters are normalized above. Official special class labels
    # may end with a selection suffix; retain it rather than force an order.
    if venue=="笠松" and re.fullmatch(r"[ABC]級サバイバル選抜",text):
        return text
    # Explicit suffix at the end of the official race title; start with the
    # longest possible valid suffix, preserving age and mixed tiers.
    for m in re.finditer(r"(?<![A-Za-z0-9])(?:[234]歳|[ABC](?=[1-9一二三四五六七八九十級])|オープン)",text):
        tail=text[m.start():].strip()
        if display_parse_class(venue,tail):
            prefix=text[:m.start()]
            if re.search(r"[ABC][1-9]|[234]歳|交流|選抜|未勝利",prefix):
                return None
            return tail
    return None

def evidence(rid,loc,label):
    baba,venue,day,no=loc
    return dict(race_id=str(rid),venue=venue,date=day.isoformat(),race_no=no,
                label=label,source=source_url(baba,day,no))

def verified(rid,info):
    loc=identity(rid,info)
    if loc:
        label=VERIFIED_DAY.get(str(rid)[:10],{}).get(str(rid)[-2:])
        if label:
            return evidence(rid,loc,label)
    return None

def parse_menu(html,rid,info):
    loc=identity(rid,info)
    if not loc:
        return None
    baba,venue,day,no=loc
    soup=BeautifulSoup(html,"html.parser")
    page=compact(soup.get_text(" ",strip=True))
    if venue not in page or not any(d in page for d in (f"{day.year}年{day.month}月{day.day}日",day.strftime("%Y年%m月%d日"),day.isoformat(),day.strftime("%Y/%m/%d"))):
        return None
    titles=set()
    for a in soup.select("a[href]"):
        u=urlparse(a["href"])
        if u.hostname not in (None,"www.keiba.go.jp","keiba.go.jp","sp.keiba.go.jp") or not u.path.endswith(("/DebaTable","/S_DebaTable")):
            continue
        q=parse_qs(u.query)
        if q.get("k_babaCode") not in ([baba],[str(int(baba))]) or q.get("k_raceNo") not in ([str(no)],[f"{no:02d}"]):
            continue
        if q.get("k_raceDate") not in ([day.strftime("%Y/%m/%d")],[day.isoformat()]):
            continue
        if label:=label_from_title(venue,a.get_text(" ",strip=True)):
            titles.add(label)
    return evidence(rid,loc,next(iter(titles))) if len(titles)==1 else None

def fetch(rid,info,*,get=None,headers=None,timeout=8):
    import requests
    loc=identity(rid,info)
    if not loc:
        return None
    try:
        r=(get or requests.get)(source_url(loc[0],loc[2],loc[3]),headers=headers,timeout=min(timeout,8))
        r.raise_for_status()
        return parse_menu(r.content,rid,info)
    except (requests.RequestException,ValueError,TypeError):
        return None

def overlay(view,rid,info,record=None):
    from copy import deepcopy
    loc=identity(rid,info)
    record=record or verified(rid,info)
    if not loc or not record or any(record.get(k)!=v for k,v in
        dict(race_id=str(rid),venue=loc[1],date=loc[2].isoformat(),race_no=loc[3]).items()):
        return view
    if not record.get("label"):
        return view
    shown=deepcopy(view)
    for horse in shown:
        horse["official_current_class_display"]=dict(record)
    return shown
