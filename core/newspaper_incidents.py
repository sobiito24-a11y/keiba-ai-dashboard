"""Read published equipment and past incident text without inferring missing facts."""
import re
import unicodedata
from urllib.parse import urlparse, parse_qs

from bs4 import BeautifulSoup

from .game_ui_frames import normalize_name


def valid_blinker(value):
    return value if isinstance(value, str) and value in ("初B", "B", "なし") else None


def _text(value):
    return unicodedata.normalize("NFKC", str(value or "")).strip()


def incident_labels(past):
    # Position annotations are separate from the numeric passing positions.
    candidates = []
    for node in past.select(".Data20, .Data20 [title], .Data20 [alt], .Data24, .Data24 [title], .Data24 [alt], .Corner [title], .Corner [alt]"):
        text = " ".join((node.get_text(" ", strip=True), node.get("title") or "", node.get("alt") or ""))
        for label in re.findall(r"出遅れ|出遅|スタート不利|発馬不利|直線不利|進路不利|前詰まり|接触|落鉄|躓く|つまずく|挟まれる", _text(text)):
            label = "出遅れ" if label == "出遅" else label
            if label not in candidates:
                candidates.append(label)
    return "／".join(candidates)


def _equipment(entry):
    # Current horse header only. Never use a past-start B or trainer opinion.
    for header in entry.select("dt.HorseName, .Horse_Info, td.HorseInfo, td.Horse_Info"):
        for node in [header, *header.find_all(True)]:
            classes = " ".join(node.get("class") or [])
            attrs = " ".join(str(node.get(k) or "") for k in ("title", "alt", "aria-label", "data-blinker"))
            explicit = _text(attrs)
            text = _text(node.get_text(" ", strip=True))
            if re.search(r"初ブリンカー|ブリンカー初(?:着用|装着)?", explicit) or text in ("初ブリンカー", "ブリンカー初着用", "初B", "B初"):
                return "初B"
            if re.search(r"ブリンカー(?:非着用|なし|未着用|非装着)", explicit) or text in ("ブリンカーなし", "ブリンカー非着用"):
                return "なし"
            if re.search(r"ブリンカー(?:着用|装着)", explicit) or text in ("ブリンカー", "ブリンカー着用", "ブリンカー装着"):
                return "B"
            if re.search(r"blink(?:er)?", classes, re.I) and text in ("B", ""):
                if re.search(r"first|initial", classes, re.I):
                    return "初B"
                if text == "B" or "ブリンカー" in explicit or re.search(r"\b(?:Icon_Blinker|blinker|Blinker)\b", classes, re.I):
                    if re.search(r"color\s*:\s*(?:red|#f00(?:000)?)\b", node.get("style") or "", re.I):
                        return "初B"
                    return "B"
            if text == "B" and node.name in ("span", "i", "b", "em", "strong"):
                red = re.search(r"color\s*:\s*(?:red|#f00(?:000)?|rgb\(255,\s*0,\s*0\))", node.get("style") or "", re.I)
                return "初B" if red or re.search(r"(?:^|\s)(?:Txt_Red|Color_Red|Red)(?:\s|$)", classes, re.I) else "B"
    return None


def newspaper_blinkers(html, rid, names):
    soup = BeautifulSoup(html or "", "html.parser")
    ids=set()
    for tag in soup.select('link[rel="canonical"], meta[property="og:url"]'):
        u=urlparse(tag.get("href") or tag.get("content") or "")
        if u.hostname in ("race.netkeiba.com", "nar.netkeiba.com"):
            ids.update(parse_qs(u.query).get("race_id", []))
    if ids != {str(rid)}:
        return {}
    expected={str(no):normalize_name(name) for no,name in names.items()}
    seen=set()
    out={}
    for entry in soup.select("dl.HorseList, tr.HorseList"):
        number=entry.select_one("dt.Waku_Horse, td.Umaban, td[class*='Umaban']")
        name=entry.select_one("dt.HorseName a, .Horse_Info .Horse02 a, td.HorseInfo a, td.Horse_Info a")
        if not number or not name:
            continue
        no=normalize_name(number.get_text())
        if no in seen:
            out.pop(no,None)
            continue
        seen.add(no)
        if expected.get(no)!=normalize_name(name.get_text(" ",strip=True)):
            continue
        value=_equipment(entry)
        if value:
            out[no]=value
    return out


def official_jra_blinkers(html, url, identity, info):
    """JRA official desktop racecard: the equipment icon is in td.num.
    No first-use inference is made from the official B icon.
    """
    from .jra_body_weight import parse_card, _norm
    # Validate race/date/meeting and each participating horse first.
    parse_card(html, url, identity, info)
    soup = BeautifulSoup(html, "html.parser")
    names = {str(int(h["horse_no"])): _norm(h["name"]) for h in identity["horses"]}
    out = {}
    for tr in soup.select("table tbody tr"):
        number = tr.select_one("td.num")
        name = tr.select_one("td.horse .name a")
        if not number or not name:
            continue
        no = _norm(number.get_text(" ", strip=True))
        if no not in names or _norm(name.get_text(" ", strip=True)) != names[no] or no in out:
            return {}
        marker = number.select_one("span.horse_icon.blinker img, img[alt='ブリンカー着用']")
        if marker is not None and _norm(marker.get("alt")) == "ブリンカー着用":
            out[no] = "B"
        elif marker is None:
            out[no] = "なし"
    # Absence is only authoritative when the full racecard is matched.
    return out if set(out) == set(names) else {no:v for no,v in out.items() if v=="B"}


def fetch_official_jra_blinkers(identity, info, *, get, headers=None, timeout=5):
    from .jra_body_weight import official_card_url, _official_variants
    try:
        urls = _official_variants(official_card_url(identity, info))
    except ValueError:
        return {}
    for url in urls:
        try:
            response = get(url, headers=headers, timeout=timeout)
            response.raise_for_status()
            if response.apparent_encoding:
                response.encoding = response.apparent_encoding
            values = official_jra_blinkers(response.text, response.url, identity, info)
            if values:
                return values
        except Exception:
            continue
    return {}


def yuma_blinkers(html, url, identity, info):
    """Read the explicitly labelled B/初B beside the name in a public racecard."""
    from .jra_body_weight import race_facts, _norm
    rid, _, day, _, _, race_no = race_facts(identity, info)
    u=urlparse(url)
    key=day+rid[4:6]+f"{race_no:02d}"
    if u.scheme!="https" or u.hostname not in ("www.keiba.jp","keiba.jp") or u.path not in (f"/db/race/{key}/",f"/db/race/{key}/index.html"):
        return {}
    soup=BeautifulSoup(html,"html.parser")
    table=soup.select_one("table.racecard-table_top")
    if not table or (table.get("data-opdt"),table.get("data-rcoursecd"),table.get("data-rno"))!=(day,rid[4:6],f"{race_no:02d}"):
        return {}
    names={str(int(h["horse_no"])):_norm(h["name"]) for h in identity["horses"]}
    out={}
    for tr in table.select("tr"):
        number=tr.select_one("td.horse-number")
        header=tr.select_one("td.horse-detail .line_1st")
        name=header.select_one("h3.name") if header else None
        if not number or not name:
            continue
        no=_norm(number.get_text(" ",strip=True))
        if no not in names or _norm(name.get_text(" ",strip=True))!=names[no] or no in out:
            return {}
        markers={_norm(x.get_text(" ",strip=True)) for x in header.select("span.bold")}
        if "初B" in markers:
            out[no]="初B"
        elif "B" in markers:
            out[no]="B"
        else:
            out[no]="なし"
    return out if set(out)==set(names) else {no:v for no,v in out.items() if v!="なし"}


def fetch_yuma_blinkers(identity, info, *, get, headers=None, timeout=5):
    from .jra_body_weight import race_facts
    try:
        rid,_,day,_,_,race_no=race_facts(identity,info)
        url=f"https://www.keiba.jp/db/race/{day}{rid[4:6]}{race_no:02d}/"
        h=dict(headers or {})
        h["User-Agent"]="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
        response=get(url,headers=h,timeout=timeout)
        response.raise_for_status()
        if response.apparent_encoding:
            response.encoding=response.apparent_encoding
        return yuma_blinkers(response.text,response.url,identity,info)
    except Exception:
        return {}
