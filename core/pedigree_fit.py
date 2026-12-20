"""Descriptive family evidence. Never feed the production model."""
import json
import re
import unicodedata
from collections import defaultdict
from datetime import date

FORMAT = "family-runs-v1"
CENTRAL = frozenset("札幌 函館 福島 新潟 東京 中山 中京 京都 阪神 小倉".split())
LOCAL = frozenset("門別 盛岡 水沢 浦和 船橋 大井 川崎 金沢 笠松 名古屋 園田 姫路 高知 佐賀".split())


def norm(value):
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).split())


def surface(x):
    return {"芝":"芝", "ダート":"ダ", "ダ":"ダ"}.get(x, "")


def day(x):
    try:
        return date.fromisoformat(str(x)[:10]).isoformat()
    except ValueError:
        return ""


def distance(x):
    m = re.fullmatch(r"(\d{3,4})(?:\.0|m)?", norm(x))
    return int(m[1]) if m and 600 <= int(m[1]) <= 5000 else 0


def venue_mode(v):
    return "jra" if v in CENTRAL else "nar" if v in LOCAL else ""


def change(diff):
    return "延長" if diff > 0 else "短縮" if diff < 0 else "同距離"


def collect(info, packet, past):
    observed = day(info.get("race_date") or info.get("date") or info.get("開催日"))
    if not observed:
        return
    for n, horse in packet["horses"].items():
        runs = sorted((p for p in past.get(n, []) or [] if isinstance(p, dict)
                       and "" < day(p.get("race_date")) < observed),
                      key=lambda p: day(p["race_date"]))
        prev = None
        for p in runs:
            when, track = day(p["race_date"]), norm(p.get("racecourse"))
            dist, turf = distance(p.get("distance")), surface(p.get("surface"))
            pos, rid = str(p.get("position")), str(p.get("race_id"))
            kind = venue_mode(track)
            move = ""
            if (prev and day(prev["race_date"]) < when and distance(prev.get("distance"))
                    and surface(prev.get("surface")) and
                    (prev.get("label"), p.get("label")) in (("3走前","2走前"), ("2走前","前走"))):
                move = change(dist-distance(prev["distance"])) if surface(prev["surface"]) == turf else "転換"
            prev = p
            if (not kind or not dist or not turf or not re.fullmatch(r"20\d{10}", rid)
                    or rid[:4] != when[:4] or not re.fullmatch(r"[1-9]|1[0-8]", pos)):
                continue
            yield [observed, when, rid, norm(horse["name"]), norm(horse["sire"]),
                   norm(horse["damsire"]), track, turf, dist, norm(p.get("going")), move, int(pos)]


def index(rows, cutoff):
    """Restrict source dates too. Never select relatives from future cards."""
    by_key, bad = {}, set()
    for row in rows:
        obs, when, rid, horse, sire, bms, venue, turf, dist, going, move, pos = row
        if not (day(when) == when and when < obs <= cutoff and day(obs) == obs and day(obs) and venue_mode(venue)
                and turf in ("芝","ダ") and distance(dist) == dist and dist and isinstance(pos,int) and 1 <= pos <= 18
                and isinstance(going,str) and isinstance(move,str) and re.fullmatch(r"20\d{10}",rid) and rid[:4]==when[:4]
                and all(isinstance(x,str) and x for x in (horse, sire, bms, rid))):
            continue
        key = (rid, horse)
        old = by_key.get(key)
        if old and (old[1:9] != row[1:9] or old[-1] != pos):
            bad.add(key)
        if old is None or obs < old[0]:
            by_key[key] = row
    buckets = defaultdict(list)
    for k, row in by_key.items():
        if k in bad:
            continue
        _, _, _, horse, sire, bms, venue, turf, dist, going, move, pos = row
        for condition in ("全距離", "距離"+str(dist), "場"+venue,
                          "馬場"+going if going in ("良","稍重","重","不良") else "",
                          move):
            if not condition:
                continue
            prefix = (venue_mode(venue), turf, condition)
            for role, parent in (("父",sire), ("母父",bms), ("全体","")):
                buckets[prefix + (role,parent)].append((horse,pos <= 3))
    return buckets


def profile(db, info, horse, past):
    venue = norm(info.get("racecourse") or info.get("venue"))
    turf = surface(info.get("surface"))
    dist = distance(info.get("distance"))
    going = norm(info.get("going"))
    cutoff = day(info.get("race_date") or info.get("date") or info.get("開催日"))
    latest = [p for p in past or [] if isinstance(p,dict) and p.get("label")=="前走"
              and "" < day(p.get("race_date")) < cutoff and surface(p.get("surface"))
              and distance(p.get("distance"))]
    move = ""
    if len(latest) == 1 and dist and turf:
        move = change(dist-distance(latest[0]["distance"])) if surface(latest[0]["surface"]) == turf else "転換"
    out = {}
    for condition in ("全距離", "距離"+str(dist), "場"+venue,
                      "馬場"+going if going in ("良","稍重","重","不良") else "", move):
        if not condition:
            continue
        prefix = (venue_mode(venue), turf, condition)
        for role, key in (("父","sire"),("母父","damsire"),("全体",None)):
            group = db.get(prefix+(role,norm(horse[key]) if key else ""), ())
            if not group:
                continue
            own = norm(horse["name"])
            other = [(h,x) for h,x in group if h != own]
            if other:
                out[role,condition] = (sum(x for h,x in other),len(other),len({h for h,x in other}))
    return out, move


def show(st, packet, info, past, current):
    cutoff = day(info.get("race_date") or info.get("date") or info.get("開催日"))
    venue = norm(info.get("racecourse") or info.get("venue"))
    turf, dist = surface(info.get("surface")), distance(info.get("distance"))
    if not cutoff or not turf or not dist or venue_mode(venue) != packet.get("mode"):
        st.caption("血統適性は開催日・競馬場・芝ダート・距離の確認が必要です。")
        return
    st.markdown("**血統適性（参考）**")
    file = st.file_uploader("過去の血統実績を追加（任意・JSON）", type=["json"], key="family_history")
    extra = (current or {}).get("family_runs_v1", [])
    if file:
        try:
            data = json.loads(file.getvalue())
            if data["format"] != FORMAT or not isinstance(data["rows"],list):
                raise ValueError
            extra = data["rows"]
        except (ValueError,KeyError,TypeError):
            st.warning("血統実績ファイルの形式が一致しません。")
    st.caption(f"追加の履歴 {len(extra):,}件（重複・日付の照合前）")
    if not st.checkbox("同じ父・母父の別馬の成績を見る", key="family_show_"+packet["race_id"]):
        return
    from .pedigree_reference import KEY, valid, field_names
    runs = list(collect(info, packet, past))
    for race in (current or {}).get("races", []) or []:
        result = race.get("prediction_result") or {}
        other = (result.get("debug_info") or {}).get(KEY)
        if not other or race.get("race_mode") != packet["mode"]:
            continue
        table = (result.get("overall_table") or {}).get("records", [])
        names = field_names((h.get("馬番"),h.get("馬名")) for h in table)
        if valid(other, str(race.get("race_id")), packet["mode"], names):
            runs.extend(collect(result.get("race_info") or {}, other,
                                {str(h["馬番"]): h.get("_past_runs") for h in table}))
    try:
        db = index(runs+extra, cutoff)
    except (TypeError,ValueError,KeyError,AttributeError):
        st.warning("追加データに不正な行があります。今回の保存分だけで集計します。")
        db = index(runs,cutoff)
    def cell(item):
        if not item:
            return "—"
        hits, n, breadth = item
        flag = "少数" if n < 5 or breadth < 3 else f"{hits/n:.0%}"
        return f"{flag} ({hits}/{n}走・{breadth}頭)"
    result = []
    for n,h in sorted(packet["horses"].items(),key=lambda p:int(p[0])):
        stats, move = profile(db,info,h,past.get(n))
        for role, key in (("父","sire"),("母父","damsire")):
            result.append({"馬番":int(n),"馬名":h["name"],"系統":role,"種牡馬":h[key],
                           turf+"全距離":cell(stats.get((role,"全距離"))),
                           f"{turf}{dist}m":cell(stats.get((role,"距離"+str(dist)))),
                           venue+turf:cell(stats.get((role,"場"+venue))),
                           "同馬場状態":cell(stats.get((role,"馬場"+norm(info.get("going"))))),
                           "前走比":move or "—","同じ変更":cell(stats.get((role,move)))})
    st.caption("当日より前の保存近走で集計した3着内率。本人を除外し、中央と地方、芝とダートを分けます。距離と競馬場は別集計。5走または3頭に満たない場合は少数、未取得は —。転換は前走から芝・ダートが変わった場合です。")
    st.dataframe(result, hide_index=True, use_container_width=True)
    st.caption("保存した出走馬に限った集計です。全産駒の成績とは異なり、勝率・順位には反映しません。")
