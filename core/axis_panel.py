"""Optional read-only view of the existing, pre-filter lineup projection."""
from datetime import date
from html import escape
from functools import lru_cache
from pathlib import Path
import json
import logging
import re

from .lineup_four_axes import class_notes, numeric
from .decision_evidence import comparison_warnings
from .past_race_date import VENUES, history_date


def confirmed_jra_gap(source, context):
    """Panel-only cross-check for legacy NAR snapshots with misdecoded JRA dates."""
    runs = source.get("_past_runs")
    if not isinstance(runs, (list, tuple)):
        return None
    previous = [r for r in runs if isinstance(r, dict) and r.get("label") == "前走"]
    if len(previous) != 1:
        return None
    r = previous[0]
    rid = str(r.get("race_id"))
    if not re.fullmatch(r"20[0-9]{10}", rid) or rid[4:6] not in VENUES:
        return None
    if not re.fullmatch(r"[1-9][0-9]?", str(r.get("position"))):
        return None
    try:
        day = date.fromisoformat(str(context.get("race_date") or context.get("date"))[:10])
        prev = date.fromisoformat(str(history_date(r)))
        gap = (day-prev).days
        if (gap > 0 and gap == float(source.get("_days_since_last"))
                and prev.strftime("%m/%d") == r.get("previous_date")
                and str(r.get("race_date")) == f"{rid[:4]}-{rid[6:8]}-{rid[8:10]}"
                and str(r.get("race_date")) != prev.isoformat()):
            return (prev.isoformat(), gap)
    except (ValueError, TypeError):
        return None
    return None


def evidence(row, star_count):
    """Unknowns stay unknown. Only complete career counts qualify."""
    record = re.fullmatch(r"(\d+)-(\d+)-(\d+)-(\d+)（(?:中央)?通算）",
                          str(row.get("record_venue_distance") or ""))
    fit = None
    if record:
        counts = list(map(int, record.groups()))
        fit = sum(counts) >= 2 and 2 * sum(counts[:3]) >= sum(counts)
    late, starts = row.get("running_late_count"), row.get("running_late_n")
    kick = (2 * late >= starts if numeric(late) and numeric(starts)
            and starts >= 1 and 0 <= late <= starts else None)
    corner, star = row.get("corner"), row.get("star_rank")
    front = 1 <= corner <= 4 if numeric(corner) and corner > 0 else None
    notes = []
    if star_count >= 4 and numeric(row.get("star")) and numeric(star) and 1 <= star <= 3:
        notes.append(f"★同条件{star:g}位")
    if fit:
        notes.append(f"同条件3着内 {sum(counts[:3])}/{sum(counts)}走")
    if kick:
        notes.append(f"上がり3位内 {late:g}/{starts:g}走")
    checks = (fit, front, kick)
    return dict(materials=notes, match=False if False in checks else None if None in checks else True)


def _row(h, row, labels, day, complete):
    def val(key, suffix=""):
        x = row.get(key)
        if numeric(x):
            return f"{x:g}{suffix}"
        return str(x) + suffix if x else "—"

    mode = h.get("mode")
    body = f"{mode}_body_weight"
    lo, hi = row.get(body+"_min"), row.get(body+"_max")
    band = "—"
    if numeric(lo) and numeric(hi) and lo <= hi:
        band = (f"{lo:g}〜{hi:g}" if lo != hi else f"{lo:g}") + "kg"
    runs = (h.get("explorer_facts") or {}).get("runs") or []
    prev = next((r for r in runs if r.get("label") == "前走"), {})
    venue = str(prev.get("venue") or "").removesuffix("競馬場")
    finish = re.fullmatch(r"([1-9]\d*)着", val("run_latest_finish"))
    dated = str(prev.get("date") or "")
    valid = bool(day and re.fullmatch(r"\d{4}-\d{2}-\d{2}", dated) and dated < day)
    central = (mode == "nar" and valid and venue in VENUES.values()
               and row.get("run_latest_historical_jra") and finish and int(finish[1]) >= 6)
    rest = row.get("rest_days")
    proof = h.get("axis_jra_gap")
    repaired = mode == "nar" and rest is None and valid and proof and proof[0] == dated
    if repaired:
        rest = proof[1]
    rank = row.get("ability_rank") if complete else None
    n = row.get("running_late_n")
    late = f"{row['running_late_count']}/{n}走" if n and numeric(row.get('running_late_count')) else "—"
    delta = row.get("weight_delta")
    change = f"（{delta:+g}kg）" if numeric(delta) else ""
    return dict(
        no=str(h["no"]), name=str(h["name"]), frame=row.get("frame"),
        ai=row.get("unified_ai_display_rank"), pure=rank,
        prev=venue+finish[0] if central else None, rest=rest,
        power=[val("ability")+"　"+(f"{rank:g}位" if rank else "順位未確認"),
               *[label for _, label in labels]],
        fit=["★同場同距離 "+val("star")+"　"+val("star_rank","位"),
             "距離 "+val("distance")+"　コース "+val("course"),
             "同条件実績 "+val("record_venue_distance")],
        form=[f"{rest:g}日ぶり" + ("（前走日照合）" if repaired else "") if rest else "間隔未確認",
              " → ".join(val("run_"+k+"_finish") for k in ("old","middle","latest")),
              "今回 "+val(body,"kg")+" ／ 連対時 "+band],
        pace=[val("style")+"　序盤 "+val("start_rank")+" → 4角 "+val("corner"),
              val("jockey")+"　"+val("weight","kg")+change, "上がり3位以内 "+late],
        history=["　".join(val("run_"+k+"_"+part) for part in ("date","condition","class","finish"))
                 for k in ("latest","middle","old")])


@lru_cache(maxsize=1)
def _history():
    """Fixed retrospective denominators by race mode, separate from forecasts."""
    try:
        return json.loads(Path(__file__).with_name("axis_pickup_history.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def pickup_facts(row, stars):
    star = row.get("star_rank")
    valid = stars >= 4 and numeric(row.get("star")) and numeric(star) and star >= 1
    corner = row.get("corner")
    last = row.get("run_latest_finish")
    checks = comparison_warnings(row)
    return dict(star=star if valid else None,
                last=last if last in ("1着","2着","3着") else None,
                corner=corner if numeric(corner) and corner>=1 else None, checks=checks)


def panel_html(view, cells, race_key, *, streamlined=False):
    if not view:
        return ""
    try:
        ctx = view[0].get("race_context") or {}
        raw = ctx.get("race_date") or ctx.get("date") or ctx.get("開催日")
        try:
            day = date.fromisoformat(str(raw)[:10].replace("/", "-")).isoformat()
        except ValueError:
            day = ""
        active = {k:r for k,r in cells.items() if not r.get("withdrawn")}
        labels = class_notes(active)
        complete = all(numeric(r.get("ability")) for r in active.values())
        rows = [_row(h, active[str(h["no"])], labels[str(h["no"])], day, complete)
                for h in view if str(h["no"]) in active]
        stars = sum(numeric(r.get("star")) for r in active.values())
        layers = {str(h["no"]):h.get("axis_layer") for h in view}
        kind = view[0].get("axis_kind")
        ready = (kind in ("new_reference", "replay") and len(rows) == len(view)
                 and all(type(v) is int for v in layers.values())
                 and sorted(layers.values()) == list(range(1,len(view)+1)))
        from .position_lanes import leader_positions
        leaders = leader_positions(view, cells)
        for r in rows:
            r["leaders"] = leaders.get(r["no"], {})
            delta = active[r["no"]].get("weight_delta")
            r["delta"] = delta if numeric(delta) else None
            r.update(evidence(active[r["no"]], stars))
            r["pick"] = pickup_facts(active[r["no"]], stars)
            r["layer"] = layers[r["no"]] if ready else None
            if streamlined:
                from .race_compact_ui import short_comment_labels
                cell=active[r["no"]]
                horse=next(h for h in view if str(h["no"])==r["no"])
                r["compact"] = {
                    "ability": cell.get("ability"),
                    "odds": cell.get("odds"),
                    "comments": [label for _,label,_ in short_comment_labels(horse,cell)],
                }
        from .game_race_ui import FRAME_COLORS
        central_flat = view[0].get("mode") == "jra" and not any(
            "障" in str(ctx.get(key) or "") for key in ("surface", "race_name", "race_data", "distance_label"))
        central_help = ("<p>中央平地では、AI4〜6位で上の4条件のうち2つ以上を満たし、既存候補に入らなかった馬も「中央追加」に表示します。3層順位は問いません。追加分は下の過去実績の集計外です。</p>" if central_flat else "")
        data = dict(streamlined=streamlined, centralFlat=central_flat, rows=rows, frameColors=FRAME_COLORS, history=_history().get(view[0].get("mode"), {}), day=day, mode=view[0].get("mode"), layerKind=kind if ready else None,
                    race=str(ctx.get("race_id") or race_key), withdrawn=len(rows)!=len(view))
        payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    except Exception:
        logging.getLogger(__name__).exception("Optional comparison unavailable")
        return '<p>4軸比較のデータを確認できませんでした。</p>'
    panel_class = ' class="ax-streamlined"' if streamlined else ""
    panel_title = "注目馬ピックアップ" if streamlined else "4軸比較　<span>純能力・適性・状態・展開</span>"
    return f"""<details id="axis-panel"{panel_class} data-source="{escape(payload, quote=True)}">
    <summary>{panel_title}</summary>

    <section class="ax-picks" aria-label="注目馬ピックアップ">
    <div class="ax-pick-heading"><strong>注目馬ピックアップ</strong>
    <span class="ax-pick-count"></span><button type="button" data-pick-only aria-pressed="false">注目馬だけ比較</button></div>
    <div class="ax-pick-cards"></div>
    <div class="ax-swap" hidden aria-label="5頭比較と入替候補"></div>
    <details class="ax-pick-help"><summary>選出条件と過去の成績を見る</summary>
    <p>純能力3位以内、★同場同距離3位以内（4頭以上判明）、前走3着以内、想定4角4番手以内のうち2項目以上。想定4角は選出条件にのみ使用し、番手は下の展開欄に表示します。AI1位は軸候補、2〜3位は相手候補、4〜6位は3層AIも3位以内なら注目候補。別枠の穴候補は水色の適性・展開に該当する馬。重複時は注目候補を優先します。</p>
    <p>実力再注目馬はAI4位以下で純能力が項目別上位3頭に入り、同場同距離も上位、または計3項目以上が上位の馬です。距離指数が上位3頭で前走より斤量が2kg以上軽い馬もAI順位を問わず参考表示します。上位は想定隊列の右欄と同じ集計で、同値は馬番順。既存の候補を優先し、重複時は理由を併記します。参考条件はAI順位や過去成績に加算しません。穴候補・実力再注目馬・斤量減の優位性は未確定です。</p>
    {central_help}
    <p>5頭比較では、候補をAI順に最大5頭選び、不足分は残りのAI上位馬で補います。上昇注目馬は前走指数の上昇幅1位かつ騎手複勝率が上位3頭。展開適性注目馬は想定4角4番手以内かつ距離・コース・同場同距離のいずれかが上位3頭。5頭以外から上昇を優先し、同条件ならAI上位を1頭表示します。外れるのは軸候補以外のAI最下位です。地方では外れる馬が3層3位以内なら見送ります。中央は両馬を比較できます。自動変更はありません。</p>
    <div class="ax-pick-stats"></div>
    <p>2026年11月25日〜12月17日の保存10日分（地方297R・中央68R）。各分類で過去に選ばれた馬の成績です。1着率は勝馬判明分のみ。比較は同一レース・同じ頭数で各順位帯の先頭から選択。穴候補は資料不足で集計外。学習期間を含むため、個々の馬の予測確率や将来の成績は示しません。</p></details>
    </section>
    <div class="ax-research"{" hidden" if streamlined else ""}>
    <div class="ax-filters"></div>
    <details class="ax-import"><summary>別の5方式CSVと比較（任意）</summary>
    <label>予測CSVを選択 <input type="file" accept=".csv"></label>
    <button type="button" data-clear>解除</button>
    <p role="status"></p>
    <p>この画面内でのみ読み込みます。CSV使用中のAI順はファイル内の従来AI順位です。発走前の生成やハッシュの監査は行いません。</p>
    </details>
    <div class="ax-tools">
    <strong aria-live="polite"></strong>
    <button type="button" data-reset>全頭表示</button>
    <label><input type="checkbox"> 注目馬のみ（上段と同じ）</label>
    <select aria-label="4軸比較の並び順"><option value="no" selected>馬番順</option>
    <option value="ai">AI順</option><option value="pure">純能力順</option><option value="layer">3層AI順</option></select></div>
    <p class="ax-cover"></p>
    <div class="ax-list"></div>
    <p>水色は未検証の参考条件。AI4位以下、同場同距離2走以上で3着内50%以上、想定4角4番手以内、確認できた近3走の上がり3位以内50%以上。末脚1走のみの場合も分母を表示します。好材料の個別表示は抽出条件に追加しません。3層AIは参考表示で前向き試験への登録は行いません。馬名から近3走を開けます。「前走日照合」は中央の前走年月日を新聞の月日・レースIDの年・保存日数で照合した参考値です。実績は1着・2着・3着・着外の順。未確認は「—」。取消・除外は対象外です。馬一覧の選択・評価は変わりません。</p>
</div>
</details>"""
