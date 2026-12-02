"""Display-only class labels from dated NAR official race lists and saved text.

No network access, model inputs, or archived prediction values are modified.
Source: https://www.keiba.go.jp/KeibaWeb/TodayRaceInfo/RaceList
for the race's date and venue; Morioka 2026-11-08 10R: RaceMarkTable.
Only confirmed competition class/section is retained, not sponsor titles.
"""
import re
import unicodedata

_VERIFIED = {
    "202635110810": "C1五組",
    "202644102601": "3歳五 六",
    "202644102602": "3歳五 六",
    "202644102606": "C2十四 十五 十六",
    "202644102608": "C2十一 十二 十三",
    "202644102610": "C2十一 十二 十三",
    "202644102702": "2歳八 九",
    "202644102704": "3歳三 四",
    "202644102705": "3歳三 四",
    "202644102706": "C2九 十",
    "202644102710": "C2",
    "202644102711": "A2以下",
    "202644102712": "C2九 十",
    "202644102801": "2歳六 七",
    "202644102802": "2歳六 七",
    "202644102812": "B3三",
    "202644102912": "B2三 B3一",
    "202644103006": "C2一 二 三",
    "202644103007": "C2一 二 三",
    "202644103011": "B3四",
    "202644111605": "3歳五",
    "202644111608": "C2十三 十四",
    "202644111610": "C2一",
    "202644111704": "3歳三 四",
    "202644111705": "3歳三 四",
    "202644111708": "C2十 十一 十二",
    "202644111712": "B3一",
    "202644111901": "2歳五 六",
    "202644111902": "2歳五 六",
    "202644111910": "B3二",
    "202644112008": "C1四 五 六",
    "202644112011": "B1二 B2二"
}
_VERIFIED.update({
    "202648101412": "C",
    "202647082603": "3歳1-2",
    "202646101803": "C1十四",
    "202644102905": "C2四 五 六",
    "202644100404": "C2十八 十九",
    "202644100406": "C2二",
    "202644100506": "C2十五 十六 十七",
    "202644100508": "B3一",
    "202644100510": "C2十五 十六 十七",
    "202644100608": "C2十二 十三 十四",
    "202644100609": "C2十二 十三 十四",
    "202644100812": "C1十 C2一",
    "202644102805": "C2七 八"
})
# 2026-12-01 Oi 11R: exact past-race identities, verified in NAR official records.
_VERIFIED.update({
    "202644091511": "A2以下",
    "202645101211": "A2 B1一",
    "202644111711": "3歳以上OP",
    "202643110611": "A2 B1一",
})
_VENUE = {"43": ("船橋", "19"), "45": ("川崎", "21"), "44": ("大井", "20"), "35": ("盛岡", "10"), "48": ("名古屋", "24"), "47": ("笠松", "23"), "46": ("金沢", "22")}
_GROUP = r"(?:[一二三四五六七八九十百]+|\d{1,2})"
_SUB = rf"(?:\s*[-ー－‐−]\s*{_GROUP}|\s*{_GROUP}(?:\s+{_GROUP})*)?"
_CLASS = rf"[ABC][1-9]\d?{_SUB}(?:\s*組)?(?:以下|以上)?"
_CLASS_RE = re.compile(rf"(?<![A-Za-z0-9]){_CLASS}(?:\s*{_CLASS})*(?![A-Za-z0-9])")
_AGE_RE = re.compile(rf"(?<!\d)[23]歳\s*(?:{_GROUP}(?:\s+{_GROUP})*(?:\s*組)?|新馬|未勝利|選抜牝馬|選抜馬)")
_OP_RE = re.compile(r"(?:[234]歳?(?:上|以上)\s*)?オープン(?:重賞|準重賞)?")


def official_class(run):
    rid = str(run.get("race_id") or "")
    if not re.fullmatch(r"20\d{10}", rid) or rid not in _VERIFIED:
        return None, None
    venue, baba = _VENUE[rid[4:6]]
    date = rid[:4] + "-" + rid[6:8] + "-" + rid[8:10]
    if str(run.get("date") or "")[:10] != date or run.get("venue") != venue:
        return None, None
    url = ("https://www.keiba.go.jp/KeibaWeb/TodayRaceInfo/RaceMarkTable"
           f"?k_babaCode={baba}&k_raceDate={date.replace('-', '/')}&k_raceNo={int(rid[-2:])}")
    return _VERIFIED[rid], url


def saved_class(run):
    if not run.get("venue") or run.get("venue") == "未取得":
        return None
    def explicit(value):
        raw = unicodedata.normalize("NFKC", str(value or "")).strip()
        raw = re.sub(r"(?<![A-Za-z0-9])([ABC])\s+([1-9])", r"\1\2", raw)
        if re.fullmatch(r"OP", raw) or re.search(r"\(\s*OP\s*\)\s*$", raw):
            return "OP"
        if re.fullmatch(r"[ABC](?:級)?", raw):
            return raw
        for pattern in (_CLASS_RE, _AGE_RE, _OP_RE):
            found = pattern.search(raw)
            if found:
                return found.group(0).strip()
        return None
    supplemental = explicit(run.get("display_class_label"))
    if supplemental:
        return supplemental
    raw = explicit(run.get("class_raw"))
    title = explicit(run.get("race_name"))
    # Do not let a broad saved label swallow a more specific explicitly
    # saved race title, but do not interpret C15 as a numerical class.
    if raw and title and re.fullmatch(r"[ABC][1-9]?", raw) and title != raw:
        if title.startswith(raw) and re.match(r"^(?:組|級|[一二三四五六七八九十百]|[0-9]|[-ー－\s])", title[len(raw):]):
            return title
    return raw or title


def display_class(run):
    label, source = official_class(run)
    return (label, source) if label else (saved_class(run), None)
