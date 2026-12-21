"""Local flat races only. No private forecasts or NAR files in the repository."""
import csv
import io
import zipfile
from collections import defaultdict
from datetime import date, timedelta, datetime, timezone
from functools import lru_cache
from statistics import fmean

from .pedigree_fit import LOCAL, day, distance, focus_reasons, norm, surface, change
from .prestart_display import KEY, PLACE_KEY, top3_units

URL = "https://www.keiba.go.jp/KeibaWeb/DataDownload/RaceDataDownload"


def window(cutoff):
    end = date.fromisoformat(cutoff)
    try:
        start = end.replace(year=end.year - 3)
    except ValueError:
        start = date(end.year - 3, 2, 28)
    cursor = start.replace(day=1)
    months = []
    while cursor < end:
        months.append(cursor.strftime("%Y%m"))
        cursor = (cursor + timedelta(days=32)).replace(day=1)
    return start.strftime("%Y%m%d"), end.strftime("%Y%m%d"), months


def parse_month(month, raw):
    def records(kind):
        member = archive.getinfo(f"{month}_{kind}.csv")
        if member.file_size > 32_000_000:
            raise ValueError("oversized file")
        with archive.open(member) as stream:
            for r in csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig", newline="")):
                when = r["競走年月日"]
                if not when.startswith(month) or len(when) != 8 or not when.isdigit():
                    raise ValueError("month mismatch")
                yield (when, norm(r["競馬場"]), r["レース番号"]), r

    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        races = {key: (surface(r["芝ダート区分"]), distance(r["距離"]))
                 for key, r in records("racelist") if key[1] in LOCAL}
        winners, rows = set(), []
        for key, r in records("horselist"):
            if key[1] not in LOCAL:
                continue
            turf, dist = races[key]
            finish = int(r["着順"]) if r["着順"].isdigit() else 0
            if not turf or not dist or (not finish and norm(r["着差"]) not in ("競走中止", "失格")):
                continue
            if finish == 1:
                winners.add(key)
            horse = tuple(norm(r[k]) for k in ("馬名", "父馬名", "母父馬名", "母馬名", "生年月日"))
            if not all(horse):
                raise ValueError("missing pedigree")
            rows.append((key, turf, dist, horse, int(1 <= finish <= 3)))
        if not winners:
            raise ValueError("no results")
        return sorted((k[0], k[1], t, d, h, y) for k, t, d, h, y in rows if k in winners)


@lru_cache(maxsize=42)
def download(month, refresh):
    import requests
    response = requests.get(URL, params={"type":"monthly", "k_year":month[:4],
                            "k_month":int(month[4:])}, timeout=(4, 20), allow_redirects=False)
    if response.status_code != 200 or len(response.content) > 8_000_000:
        raise ValueError("official file unavailable")
    # Cache compressed bytes only. A failed month must be retryable.
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        archive.getinfo(month + "_horselist.csv")
    return response.content


def build(cutoff, source, progress=None):
    start, end, months = window(cutoff)
    # Aggregate each horse before indexing by family to control memory use.
    horses, previous = {}, {}
    last = ""
    for i, month in enumerate(months):
        if progress:
            progress.progress(i / len(months), text=f"地方競馬公式成績　{month}（{i+1}/{len(months)}）")
        for when, venue, turf, dist, horse, hit in parse_month(month, source(month)):
            if not start <= when < end:
                continue
            last = when
            prev = previous.get(horse)
            previous[horse] = (when, dist)
            if horse not in horses:
                horses[horse] = {}
            stats = horses[horse]
            keys = [dist, venue, "全距離"]
            if prev and prev[0] < when:
                keys.append(change(dist-prev[1]))
            for value in keys:
                pair = stats.setdefault((turf, value), [0, 0])
                pair[0] += 1
                pair[1] += hit
    if not last:
        raise ValueError("empty window")
    totals = defaultdict(lambda: [0, 0, 0])
    personal = {}
    for (name, sire, bms, dam, dob), stats in horses.items():
        # Remove all matching self history even if a name has been reused.
        identity = (name, sire, bms, dam)
        if identity in personal:
            raise ValueError("ambiguous horse")
        personal[identity] = (stats, previous[(name,sire,bms,dam,dob)][1])
        for cond, (n, y) in stats.items():
            for family in (None, ("父", sire), ("母父", bms)):
                count = totals[cond, family]
                count[0] += n
                count[1] += y
                count[2] += 1
    # Newspaper cells may truncate long names. Index by runner name, then
    # require all three parent fields to match before expanding any label.
    by_name = defaultdict(list)
    for identity in personal:
        by_name[identity[0]].append(identity)
    return dict(totals), dict(by_name), last, personal


def resolve(db, horse):
    supplied = tuple(norm(horse[k]).replace("’", "'") for k in ("name","sire","damsire","dam"))
    candidates = db[1].get(supplied[0], [])
    def compatible(short, full):
        return short == full or (len(short) >= 7 and full.startswith(short))
    matches = [row for row in candidates
               if all(compatible(x,y) for x,y in zip(supplied[1:],row[1:]))]
    if candidates and len(matches) != 1:
        return None
    return matches[0] if matches else supplied


def evidence(db, info, horse, past):
    totals, _, _, personal = db
    identity = resolve(db, horse)
    if identity is None:
        return None, [], [{"照合":"公式の同名馬と血統を照合できないため対象外"}]
    own, prev = personal.get(identity, ({}, None))
    turf, dist = surface(info["surface"]), distance(info["distance"])
    venue = norm(info.get("racecourse") or info.get("venue"))
    reasons = [x for x in focus_reasons(info, past)
               if x in ("新馬","未勝利") or x.startswith("通算")]
    keys = [dist, venue, "全距離"]
    if prev:
        keys.append(change(dist-prev))
        if abs(dist-prev) >= 400:
            reasons.append(f"地方前走比{abs(dist-prev)}m{keys[-1]}")
    effects, detail = [], []
    for value in keys:
        cond = turf, value
        n, total_hits, _ = totals.get((cond, None), (0,0,0))
        a, b = own.get(cond, (0,0))
        for role, family in (("父",identity[1]), ("母父",identity[2])):
            m, y, g = totals.get((cond, (role,family)), (0,0,0))
            runs, hits, heads = m-a, y-b, g-int(a>0)
            enough = runs >= 5 and heads >= 3 and n > m
            if enough:
                effects.append((hits-runs*(total_hits-y)/(n-m))/(runs+20))
            detail.append({"血統":role+" "+family, "条件":turf+str(value),
                           "頭数":heads, "出走":runs, "3着内":hits,
                           "3着内率":f"{hits/runs:.1%}" if runs else "—",
                           "集計":"採用可" if enough else "不足"})
    return (fmean(effects) if effects else None), reasons, detail


def project(view, prediction, evidence_by_no):
    wins = {str(h["no"]):h[KEY] for h in view}
    weights = {str(h["horse_no"]):float(h["place"]) for h in prediction["horses"]}
    base = top3_units(wins, weights)
    if any(base[str(h["no"])] != h[PLACE_KEY] for h in view):
        raise ValueError("unverified probabilities")
    adjusted = {}
    for no, weight in weights.items():
        effect, reasons, _ = evidence_by_no[no]
        delta = .2*effect if reasons and effect is not None else 0.
        adjusted[no] = min(1., max(.00001, weight+delta)) if delta else weight
    return base, top3_units(wins, adjusted)


def official_index(cutoff, refresh, _progress):
    latest = window(cutoff)[2][-1]
    return build(cutoff, lambda m: download(m, refresh if m == latest else 0), _progress)


def render(st, result, view, packet, past, rid):
    info = result.race_info or {}
    cutoff = day(info.get("race_date") or info.get("date") or info.get("開催日"))
    if (not cutoff or norm(info.get("racecourse") or info.get("venue")) not in LOCAL
            or not surface(info.get("surface")) or not distance(info.get("distance"))):
        st.caption("地方平地の開催日・場・芝ダート・距離が必要です。")
        return
    st.markdown("**地方競馬 ｜ 血統を加味したAIの3着内率**")
    st.caption("新馬・未勝利、通算3戦以内を確認できた馬、地方前走比400m以上の距離変更に限定。重・不良だけでは加点しません。")
    key = "nar_blood_"+rid
    if not st.checkbox("公式3年分で比較する", key=key):
        return
    st.caption("初回は月別成績の取得に時間がかかります。取得できない場合は検証ZIPをそのまま指定できます。")
    upload = st.file_uploader("地方競馬の検証ZIP（任意）", type=["zip"], key="nar_history_bundle")
    bar = st.empty()
    try:
        if upload is None:
            cached = st.cache_resource(max_entries=2, show_spinner=False)(official_index)
            db = cached(cutoff, int(datetime.now(timezone.utc).timestamp()//21600), bar)
        else:
            token = (cutoff, upload.file_id)
            if st.session_state.get("nar_index_key") != token:
                with zipfile.ZipFile(upload) as bundle:
                    def source(m):
                        item = bundle.getinfo("raw/"+m+".zip")
                        if item.file_size > 8_000_000:
                            raise ValueError("size")
                        return bundle.read(item)
                    st.session_state["nar_index"] = build(cutoff, source, bar)
                st.session_state["nar_index_key"] = token
            db = st.session_state["nar_index"]
    except Exception:
        st.warning("3年分の月別成績が揃いません。期間をカバーするZIPを指定するか、時間をおいて再取得してください。補正は行いません。")
        return
    finally:
        bar.empty()
    st.caption(f"地方競馬公式 ｜ {window(cutoff)[0]} ～ 最終成績 {db[2]} ｜ 本馬と当日以降は除外")
    if (date.fromisoformat(cutoff) - datetime.strptime(db[2], "%Y%m%d").date()).days > 2:
        st.warning("直近の地方成績が欠けています。新しいデータで再取得してください。補正は行いません。")
        return
    evidence_map = {n:evidence(db, info, h, past.get(n)) for n,h in packet["horses"].items()}
    count = sum(bool(why) and score is not None for score, why, _ in evidence_map.values())
    st.caption(f"補正可能 {count}/{len(evidence_map)}頭" if count else "対象なし、または実績不足のため補正なし")
    rows = []
    if all(h.get(PLACE_KEY) is not None and h.get("mode") == "nar" for h in view):
        base, adjusted = project(view, result.debug_info["independent_ai_v3"], evidence_map)
        order = sorted(base, key=lambda n:(-base[n],int(n)))
        ranking = sorted(adjusted, key=lambda n:(-adjusted[n],int(n)))
        for n in ranking:
            effect, reasons, _ = evidence_map[n]
            rows.append({"馬番":int(n),"馬名":packet["horses"][n]["name"],
                         "3着内順位":f"{order.index(n)+1} → {ranking.index(n)+1}",
                         "AI":f"{base[n]/10:.1f}%", "補正後":f"{adjusted[n]/10:.1f}%",
                         "差(pt)":round((adjusted[n]-base[n])/10,1),
                         "対象理由":("・".join(reasons) or "対象外") + ("（実績不足）" if reasons and effect is None else "")})
        st.dataframe(rows, hide_index=True, use_container_width=True)
        st.caption("独立AIの3着内率順。全頭合計300%に再配分するため対象外も微動します。勝率・通常のAI順位・印は維持します。")
    else:
        st.caption("全頭の発走前確率が揃わないため血統成績だけを表示します。")
    names = packet["horses"]
    no = st.selectbox("馬別の根拠", sorted(names, key=int), format_func=lambda n:n+" "+names[n]["name"], key=key+"_horse")
    st.dataframe(evidence_map[no][2], hide_index=True, use_container_width=True)
    st.caption("他の産駒3頭・5走以上。条件別に他血統との3着内率の差を走数÷（走数＋20）で縮小し、平均の20%を加算。通算は新馬戦まで確認できた場合のみ。")
    return rows
