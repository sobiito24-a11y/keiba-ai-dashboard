"""Racecard pedigree facts, outside all prediction and training inputs."""
from datetime import datetime, timezone
from hashlib import sha256
from urllib.parse import urlsplit, parse_qs
import re
import unicodedata

KEY = "pedigree_reference_v1"


def clean(value):
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).split())


def name(value):
    return clean(value).replace(" ", "")


def field_names(pairs):
    out = {}
    for no, horse in pairs:
        n, h = clean(no), name(horse)
        if not re.fullmatch(r"[1-9][0-9]?", n) or n in out or not h or h in out.values():
            return {}
        out[n] = h
    return out


def parse(raw, rid, mode, names, *, sports=False):
    from lxml import html, etree
    if (not names or mode not in ("jra", "nar") or not re.fullmatch(r"20\d{10}", rid)
            or not raw or len(raw) > 12000000):
        return {}
    try:
        doc = html.fromstring(raw, parser=html.HTMLParser(no_network=True))
    except (etree.ParserError, ValueError, TypeError):
        return {}
    rows = {}
    def add(no, horse, father, dam, damsire):
        no, horse = clean(no), name(horse)
        if not no or not horse or names.get(no) != horse or no in rows:
            raise ValueError("roster mismatch")
        parents = list(map(clean, (father, dam, damsire)))
        if not all(0 < len(x) <= 70 and re.search(r"[A-Za-zぁ-んァ-ヶ一-龯]", x)
                   and x not in ("不明", "未取得", "非公開") for x in parents):
            raise ValueError("incomplete pedigree")
        rows[no] = dict(name=horse, sire=parents[0], dam=parents[1], damsire=parents[2])

    def one(node, xpath):
        found = node.xpath(xpath)
        return clean(found[0].text_content()) if len(found) == 1 else ""

    urls = doc.xpath('//link[@rel="canonical"]/@href | //meta[@property="og:url"]/@content')
    if sports:
        url = "https://sports.yahoo.co.jp/keiba/race/denma/" + rid[2:]
        if mode != "jra" or any(u.split("?")[0] != url for u in urls):
            return {}
        for tr in doc.xpath("//tr[td]"):
            cells = tr.xpath("./td")
            if len(cells) < 6:
                continue
            fields = clean(" ".join(cells[5].itertext()))
            match = re.fullmatch(r"父\s*:\s*(.+?)\s*母\s*:\s*(.+?)\s*\(\s*母父\s*:\s*(.+?)\s*\)", fields)
            if match:
                add(cells[1].text_content(), one(cells[2], ".//a[1]"), *match.groups())
    else:
        host = "race.netkeiba.com" if mode == "jra" else "nar.netkeiba.com"
        if not urls:
            return {}
        for url in urls:
            parts = urlsplit(url)
            if (parts.hostname != host or parts.path != "/race/newspaper.html"
                    or parse_qs(parts.query).get("race_id") != [rid]):
                return {}
        url = f"https://{host}/race/newspaper.html?race_id={rid}"
        for block in doc.xpath('//dl[contains(concat(" ",normalize-space(@class)," ")," HorseList ")]'):
            no = one(block, './dt[contains(@class,"Waku_Horse")]')
            if not no:
                continue
            info = block.xpath('./dl[.//*[contains(@class,"Horse01")]] | ./dt[contains(@class,"Horse_Info")][.//*[contains(@class,"Horse01")]]')
            if len(info) != 1:
                continue
            def label(num, link=""):
                return one(info[0], './/*[contains(concat(" ",normalize-space(@class)," ")," Horse0'+num+' ")]'+link)
            mother_father = re.fullmatch(r"\((.+)\)", label("4"))
            if not mother_father:
                continue
            horse = label("2", "//a")
            title = one(block, './dt[contains(@class,"HorseName")]//a')
            if title and name(title) != name(horse):
                return {}
            add(no, horse, label("1"), label("3"), mother_father[1])
    if rows.keys() != names.keys():
        return {}
    return dict(race_id=rid, mode=mode, source=url, horses=rows,
                imported_at=datetime.now(timezone.utc).isoformat(),
                input_sha256=sha256(raw if isinstance(raw, bytes) else raw.encode()).hexdigest(),
                timing="unverified")


def capture(raw, rid, mode, names, **options):
    try:
        return parse(raw, rid, mode, names, **options)
    except (TypeError, ValueError, AttributeError, IndexError, UnicodeError):
        return {}


def valid(packet, rid, mode, names):
    if not names or not isinstance(packet, dict) or packet.get("race_id") != rid or packet.get("mode") != mode:
        return False
    rows = packet.get("horses")
    return (isinstance(rows, dict) and rows.keys() == names.keys()
            and all(isinstance(v, dict) and v.get("name") == names[n]
                    and all(isinstance(v.get(k), str) and v[k] for k in ("sire", "dam", "damsire"))
                    for n, v in rows.items()))


def comparison_panel(view):
    """Render only text from a verified display projection, never raw markup."""
    from html import escape
    data = view[0].get("_nar_pedigree_display") if view else None
    if not data or view[0].get("mode") != "nar":
        return ""
    status, lines = data
    return ('<details class="basic-detail-panel" id="nar-pedigree" data-persist-panel>'
            '<summary>血統 ｜ ' + escape(status) + '</summary>'
            + ''.join('<p class="help">' + escape(line) + '</p>' for line in lines)
            + '</details>')


def display_view(st, result, view, rid, newspaper=None):
    if not view or getattr(result, "_prediction_practice_context", None):
        return view
    try:
        panel = render(st, result, view, str(rid), newspaper)
        if result.race_mode == "nar" and panel:
            return [dict(view[0], _nar_pedigree_display=panel), *view[1:]]
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Pedigree display unavailable")
        st.warning("血統欄を表示できません。通常の予想はそのまま利用できます。")
    return view


def render(st, result, view, rid, newspaper=None):
    names = field_names((h.get("no"), h.get("name")) for h in view)
    mode = result.race_mode
    if mode not in ("nar", "jra"):
        return
    if not names or not re.fullmatch(r"20\d{10}", rid):
        reason = "馬番・馬名" if not names else "レースID"
        message = reason + "を確認できないため血統を照合できません。"
        st.caption("血統 ｜ " + message)
        return "照合不可", [message]
    key = KEY + "_" + rid
    packet = (result.debug_info or {}).get(KEY)
    if not valid(packet, rid, mode, names):
        packet = st.session_state.get(key)
    if not valid(packet, rid, mode, names) and valid(newspaper, rid, mode, names):
        packet = newspaper
        st.session_state[key] = packet
        result._pedigree_import = packet
    ready = valid(packet, rid, mode, names)
    title = "地方血統 ｜ 取得・AI補正" if mode == "nar" else "血統 ｜ 父・母・母父と適性"
    missing = ("未取得", ["馬一覧の上の「地方血統」を開いて血統を取得してください。"])
    with st.expander(title + (f"　{len(names)}頭照合済み" if ready else "　未取得"), expanded=False):
        if not ready:
            st.caption("馬番・馬名が全頭一致した血統欄だけを取り込みます。")
            upload = st.file_uploader("netkeiba 競馬新聞HTML（血統欄付き）",
                                      type=["html","htm"], key=key+"_file")
            if mode == "nar" and st.button("地方の競馬新聞から血統を取得", key=key+"_nar"):
                import requests
                try:
                    url = "https://nar.netkeiba.com/race/newspaper.html?race_id=" + rid
                    response = requests.get(url, timeout=(3, 8), allow_redirects=False)
                    packet = (capture(response.content, rid, mode, names)
                              if response.status_code == 200 else {})
                except requests.RequestException:
                    packet = {}
            elif upload is not None and st.button("新聞から血統を取り込む", key=key+"_import"):
                packet = capture(upload.getvalue(), rid, mode, names)
            elif mode == "jra" and st.button("スポーツナビ出馬表から血統を取得", key=key+"_sports"):
                import requests
                try:
                    url = "https://sports.yahoo.co.jp/keiba/race/denma/" + rid[2:]
                    response = requests.get(url, timeout=(3, 8), allow_redirects=False)
                    packet = (capture(response.content, rid, mode, names, sports=True)
                              if response.status_code == 200 else {})
                except requests.RequestException:
                    packet = {}
            else:
                return missing
            if not valid(packet, rid, mode, names):
                st.warning("全頭照合できませんでした。同じレースの血統欄付き新聞HTMLを指定してください。")
                return missing
            st.session_state[key] = packet
            result._pedigree_import = packet
        rows = packet["horses"]
        st.dataframe([{"馬番": int(n), "馬名": names[n], "父": rows[n]["sire"],
                       "母": rows[n]["dam"], "母父": rows[n]["damsire"]}
                      for n in sorted(names, key=int)], hide_index=True, use_container_width=True)
        st.caption("出典 " + str(packet.get("source", "")) + " ｜ 取込 " +
                   str(packet.get("imported_at", "")) + " ｜ 取得時刻は発走前未確認・通常評価は維持")
        from .pedigree_fit import show
        from .prediction_table_ui import horse_key
        table = getattr(result, "overall_table", None)
        records = table.to_dict("records") if table is not None else []
        past = {horse_key(row):row.get("_past_runs") for row in records
                if isinstance(row.get("_past_runs"), (list,tuple))}
        if mode == "nar":
            from .nar_blood import render as compare_blood
            comparisons = compare_blood(st, result, view, packet, past, rid) or []
            by_no = {r["馬番"]: r for r in comparisons}
            lines = [] if comparisons else ["AI補正は馬一覧の上の「地方血統」で「公式3年分で比較する」を確認してください。"]
            for n in sorted(rows, key=int):
                h = rows[n]
                line = f"{n} {names[n]} ｜ 父 {h['sire']} ・ 母 {h['dam']} ・ 母父 {h['damsire']}"
                r = by_no.get(int(n))
                if r:
                    line += f" ｜ AI 3着内 {r['AI']} → {r['補正後']}（{r['対象理由']}）"
                lines.append(line)
            panel = (f"{len(rows)}頭照合済み" + (" ・ AI補正比較" if comparisons else ""), lines)
            if not st.checkbox("保存近走だけの適性も見る（別集計）", key=key+"_past"):
                return panel
        show(st, packet, result.race_info or {}, past,
             st.session_state.get("dashboard_event_snapshot"))
    return panel if mode == "nar" else None
