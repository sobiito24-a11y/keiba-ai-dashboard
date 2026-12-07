"""NAR official horse-history fallback for the user-triggered class refresh."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import re
import unicodedata
from urllib.parse import urlparse, parse_qs

import requests
from bs4 import BeautifulSoup

from .game_ui_frames import normalize_name

# netkeiba venue code -> NAR official baba code and venue.
VENUES = {
    "30": ("36", "門別"), "35": ("10", "盛岡"), "36": ("11", "水沢"),
    "42": ("18", "浦和"), "43": ("19", "船橋"), "44": ("20", "大井"),
    "45": ("21", "川崎"), "46": ("22", "金沢"), "47": ("23", "笠松"),
    "48": ("24", "名古屋"), "50": ("27", "園田"), "51": ("28", "姫路"),
    "54": ("31", "高知"), "55": ("32", "佐賀"),
}
BASE = "https://sp.keiba.go.jp"
HISTORY = "https://sp.keiba.go.jp/KeibaWeb_IPAT/DataRoom/HorseMarkInfo_ipat"


def _norm(v):
    return unicodedata.normalize("NFKC", str(v or "")).strip()


def _compact(v):
    return re.sub(r"\s+", "", _norm(v))


def _date(v):
    try:
        return date.fromisoformat(_norm(v).replace("/", "-")[:10])
    except ValueError:
        return None


def horse_links(html, names, day, venue, race_no):
    """Match the official current entry number AND exact horse name."""
    soup = BeautifulSoup(html, "html.parser")
    page = _compact(soup.get_text(" ", strip=True))
    day_jp = f"{day.year}年{day.month}月{day.day}日"
    day_jp_padded = day.strftime("%Y年%m月%d日")
    if not (day_jp in page or day_jp_padded in page or day.isoformat() in page or day.strftime("%Y/%m/%d") in page):
        return {}
    if venue not in page or not any(x in page for x in (f"{race_no}R",f"第{race_no}競走")):
        return {}
    found, conflicts = {}, set()
    for tr in soup.select("tr"):
        cells = tr.find_all(["td", "th"], recursive=False)
        for i, cell in enumerate(cells):
            if not i:
                continue
            for a in cell.select("a[href]"):
                url = urlparse(a.get("href", ""))
                if url.hostname not in (None, "www.keiba.go.jp", "sp.keiba.go.jp", "keiba.go.jp"):
                    continue
                if not any(p in url.path for p in ("RaceHorseInfo","HorseMarkInfo")):
                    continue
                code = parse_qs(url.query).get("k_lineageLoginCode", [])
                if len(code) != 1 or not re.fullmatch(r"\d{10,12}", code[0]):
                    continue
                no = _compact(cells[i-1].get_text())
                if no not in names:
                    continue
                expected = normalize_name(names[no])
                # The mobile entry link includes sex, trainer and weight after
                # the name. The leading visible text must match the horse.
                raw = _norm(a.get_text(" ", strip=True))
                explicit_name = a.select_one(".name-overflow, .name-width")
                first = explicit_name.get_text(" ", strip=True) if explicit_name else next(iter(a.stripped_strings), "")
                if normalize_name(first) != expected and not re.match(
                    r"^"+re.escape(expected)+r"(?=\s|[牡牝セ]|$)", raw):
                    continue
                if no in found and found[no] != code[0]:
                    conflicts.add(no)
                found[no] = code[0]
    return {no: code for no, code in found.items() if no not in conflicts}


def parse_history(html, expected_name, cutoff):
    """Read only the official 格組 table; exclude current/future starts."""
    soup = BeautifulSoup(html, "html.parser")
    if not any(normalize_name(h.get_text(" ", strip=True)) == normalize_name(expected_name)
               for h in soup.select("h1,h2,h3,h4,h5,caption,li,span") if not h.find("table")):
        return []
    from .race_matchup_display import official_race_id, observed_time
    result = []
    for table in soup.select("table"):
        rows = table.select("tr")
        indices = None
        for tr in rows:
            cells = tr.find_all(["td","th"], recursive=False)
            # Expand colspan to preserve the physical column offsets (the
            # official weather/going header covers multiple data cells).
            vals = []
            literal = []
            for cell in cells:
                try:
                    span = max(1, min(20, int(cell.get("colspan", 1))))
                except (ValueError, TypeError):
                    span = 1
                vals.extend([_compact(cell.get_text(" ", strip=True))] * span)
                literal.extend([_norm(cell.get_text(" ", strip=True))] * span)
            required = ("年月日", "競馬場", "R", "競走名", "格組", "距離", "着順")
            if all(k in vals for k in required):
                indices = {k: vals.index(k) for k in required}
                if "タイム" in vals:
                    indices["タイム"] = vals.index("タイム")
                if "差" in vals:
                    indices["差"] = vals.index("差")
                for label in ("頭数","上3F","上がり3F"):
                    if label in vals:indices[label]=vals.index(label)
                continue
            if not indices or len(vals) <= max(indices.values()):
                continue
            v = lambda k: vals[indices[k]]
            when = _date(v("年月日"))
            if not when or when >= cutoff:
                continue
            distance = re.fullmatch(r"(?:芝|ダ|障)?(\d+)", v("距離"))
            if not distance or not all(re.fullmatch(r"\d+", v(k)) for k in ("R","着順")):
                continue
            if not 1 <= int(v("R")) <= 12 or int(v("着順")) < 1 or int(distance[1]) < 600:
                continue
            klass = literal[indices["格組"]]
            if not klass or klass in ("-", "―", "未取得", "不明"):
                # Central starts have a blank 格組; the explicit race title is evidence.
                if v("競馬場").startswith("J") and re.search(r"新馬|未勝利|[123]勝クラス|オープン|OP|G[123]", v("競走名")):
                    klass = v("競走名")
                else:
                    continue
            from .past_finish_margin import finish_margin
            from .youth_past_evidence import parse_head_count,parse_late3f
            result.append(dict(date=when.isoformat(), venue=v("競馬場").removeprefix("J"),
                past_head_count=parse_head_count(v("頭数"),v("着順")) if "頭数" in indices else None,
                past_late3f_seconds=parse_late3f(v("上3F" if "上3F" in indices else "上がり3F")) if "上3F" in indices or "上がり3F" in indices else None,
                finish_margin=finish_margin(v("差"),v("着順"),unsigned=True) if "差" in indices else None,
                distance=int(distance[1]), finish=int(v("着順")), race_name=literal[indices["競走名"]],
                race_id=official_race_id(when, v("競馬場"), v("R")),
                finish_time=observed_time(v("タイム")) if "タイム" in indices else None,
                surface=v("距離")[0] if v("距離")[0] in "芝ダ障" else ("ダ" if official_race_id(when, v("競馬場"), v("R")) and v("競馬場") != "盛岡" else None),
                class_raw=klass, official_class_label=klass, source="nar_official_horse_history",
                time_index=None))
    result.sort(key=lambda r:r["date"], reverse=True)
    dates = [r["date"] for r in result]
    return [r for r in result if dates.count(r["date"]) == 1][:5]


def fetch_histories(rid, names, target_date, *, headers=None, timeout=12):
    day = _date(target_date)
    venue = VENUES.get(rid[4:6]) if re.fullmatch(r"20\d{10}", rid) else None
    if not day or not venue or rid[:4]+rid[6:10] != day.strftime("%Y%m%d"):
        return {}, ["NAR公式：開催情報を照合できません"]
    baba, venue_name = venue
    race_no = int(rid[-2:])
    def get(url, params):
        response = requests.get(url, params=params, headers=headers, timeout=min(timeout, 12))
        response.raise_for_status()
        # Official pages can declare their Japanese encoding in the HTML.
        # Use bytes/BeautifulSoup to honor that declaration instead of an
        # unreliable HTTP default or short-page encoding guess.
        if getattr(response, "content", None):
            return str(BeautifulSoup(response.content, "html.parser"))
        if response.apparent_encoding:
            response.encoding = response.apparent_encoding
        return response.text
    try:
        card = get(BASE+"/KeibaWebSP/TodayRaceInfo/S_DebaTable",
                   dict(k_babaCode=baba,k_raceDate=day.strftime("%Y/%m/%d"),k_raceNo=race_no))
        codes = horse_links(card, names, day, venue_name, race_no)
    except requests.RequestException:
        codes = {}
    if len(codes)<len(names):
        try:
            desktop=get("https://www.keiba.go.jp/KeibaWeb/TodayRaceInfo/DebaTable",
                        dict(k_babaCode=baba,k_raceDate=day.strftime("%Y/%m/%d"),k_raceNo=race_no))
            extra=horse_links(desktop,names,day,venue_name,race_no)
            codes={**extra,**codes}
        except requests.RequestException:
            pass
    if not codes:
        return {}, ["NAR公式：馬番・馬名の照合0頭"]
    def one(pair):
        no, code = pair
        try:
            html = get(HISTORY, dict(k_activeCode=2,k_lineageLoginCode=code))
            return no, parse_history(html, names[no], day)
        except requests.RequestException:
            return no, []
    with ThreadPoolExecutor(max_workers=4) as pool:
        histories = {no: runs for no, runs in pool.map(one, codes.items()) if runs}
    return histories, [f"NAR公式：馬名照合 {len(codes)}/{len(names)}頭、格組取得 {len(histories)}頭"]
