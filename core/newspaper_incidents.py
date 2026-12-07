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
    for node in past.select(".Data20, .Data24, .Data20 [title], .Data20 [alt]"):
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
                if text == "B" or "ブリンカー" in explicit:
                    if re.search(r"color\s*:\s*(?:red|#f00(?:000)?)\b", node.get("style") or "", re.I):
                        return "初B"
                    return "B"
            if text == "B" and re.search(r"color\s*:\s*(?:red|#f00(?:000)?)\b", node.get("style") or "", re.I):
                return "初B"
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
