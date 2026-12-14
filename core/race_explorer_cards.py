"""Read-only pickup cards and the shared, unmarked horse detail panel."""
from collections.abc import Mapping
import re

from .final_candidate_selection import select_indices
from .prediction_table_ui import number
from .race_explorer_common import comparison_index_html, number_badge, plain, value
from .race_explorer_columns import records
from .race_explorer_signal_rules import signals, badge_html, evidence_note
from .race_explorer_compact_materials import pickup_feature_html, compact_materials_html


RUN_LABELS = ("3走前", "2走前", "前走")
_JUDGEMENT_MARKS = re.compile(r"[◎○▲✔✓△][\ufe0e\ufe0f]?\s*")


def _mapping(item):
    return item if isinstance(item, Mapping) else {}


def _facts(horse):
    from .race_condition_index_display import display_facts
    return display_facts(horse)


def _metrics(horse, facts):
    return _mapping(facts.get("metrics")) or _mapping(horse.get("final_metrics"))


def _unmarked(item):
    """Hide old judgement glyphs without modifying their saved source."""
    return _JUDGEMENT_MARKS.sub("", str(item)) if item is not None else None


def _items(item):
    return item if isinstance(item, (list, tuple)) else []


def _ability(horse, metrics):
    return _mapping(metrics.get("ability")) or dict(
        value=horse.get("ability"), rank=horse.get("ability_rank"))


def _corner(horse, metrics):
    corner = number(metrics.get("corner", horse.get("corner")))
    return value(corner) + "番手" if corner is not None and corner >= 1 and corner.is_integer() else "未取得"


def _state_item(label, content):
    return ('<span class="pickup-state-item"><small>' + plain(label) +
            '</small><span>' + value(content) + '</span></span>')


def _prices_html(horse):
    """Present the selected existing price batch; never infer popularity or time."""
    sort = _mapping(horse.get("sort_values"))
    # An explicit missing price in the selected batch must not revive a stale
    # saved horse price. The race-wide overlay owns the numerical price cell.
    win = number(sort.get("odds") if "odds" in sort else horse.get("odds"))
    withdrawn = str(horse.get("odds")).strip() in ("取消", "除外", "取消・除外")
    odds_text = '単勝 ' + ('取消・除外' if withdrawn else
                          value(win) + '倍' if win is not None and win >= 1 else '未取得')
    popularity = number(horse.get("popularity"))
    pop_text = (value(popularity) + '番人気' if not withdrawn and
                not isinstance(horse.get("popularity"), bool) and
                popularity is not None and popularity >= 1 and popularity.is_integer()
                else '人気 未取得')
    place = str(horse.get("place_odds") or "—").strip()
    place_text = ('取消・除外' if withdrawn else
                  place + '倍' if place not in ('—', '-', '未取得', '時刻不明') else '未取得')
    observed = horse.get("odds_time")
    if observed is None or str(observed).strip() in ('', '—', '―', '-', '時刻不明', '未取得'):
        observed = None
    return ('<span class="pickup-prices" title="単勝は観測値であり確定配当ではありません">'
            '<span class="pickup-win">' + odds_text + '</span>'
            '<span class="pickup-place">複勝 ' + value(place_text) + '</span>'
            '<span class="pickup-popularity">' + pop_text + '</span>'
            '<small class="pickup-price-time">提供元更新 ' + value(observed) + '</small></span>')


def pickup_html(view):
    """Use the existing Top5/reference membership, presented in horse-number order."""
    selected = select_indices(view, "no")
    if not selected:
        return '<p class="no-data">保存された従来候補はありません</p>'
    cards = []
    comparison_cells = records(view)
    has_research_evidence = False
    for index in selected:
        horse = view[index]
        facts = _facts(horse)
        metrics = _metrics(horse, facts)
        tags = signals(horse, comparison_cells.get(str(horse.get('no')), {}))
        has_research_evidence |= bool(tags)
        no = plain(horse.get("no") if horse.get("no") is not None else "")
        name = value(horse.get("name"))
        jockey = facts.get("current_jockey")
        if jockey is None:
            jockey = horse.get("jockey")
        state = []
        if horse.get("mode") == "jra":
            state.append(_state_item("調教", facts.get("training")))
        state.extend(_state_item(label, content) for label, content in (
            ("前走間隔", facts.get("rest_label")),
            ("前走比", facts.get("weight_delta_label")),
        ))
        state.append('<span class="pickup-state-item pickup-ability"><small>純能力</small><b>' +
                     value(_ability(horse, metrics).get("value")) + '</b></span>')
        features = pickup_feature_html(
            facts.get("features"),
            facts.get("training") if horse.get("mode") == "jra" else None)
        cards.append(
            '<button type="button" class="pickup-card" data-horse-open="' + no +
            '" aria-expanded="false" aria-controls="horse-detail-' + no +
            '" aria-label="' + name + 'の詳細を開く">'
            '<span class="pickup-header">' + number_badge(horse) +
            '<span class="pickup-identity"><strong>' + name + '</strong>'
            '<span class="pickup-basics">' + value(horse.get("age")) +
            ' · ' + value(jockey) + '</span></span></span>'
            '<span class="pickup-position"><span>想定脚質 ' +
            value(_unmarked(metrics.get("style", horse.get("style")))) +
            '</span><span>4角想定 ' + _corner(horse, metrics) + '</span></span>'
            '<span class="pickup-state pickup-state-' + ('jra' if horse.get("mode") == "jra" else 'nar') + '">' + ''.join(state) + '</span>' +
            '<span class="pickup-changes"><span>今回斤量 ' + value(facts.get("weight_label")) +
            '</span><span>騎手 ' + value(_unmarked(facts.get("jockey_change"))) + '</span></span>' +
            badge_html(tags, compact=True) +
            ('<span class="pickup-features">' + features + '</span>' if features else '') +
            _prices_html(horse) +
            '<span class="pickup-open">詳細を見る <span aria-hidden="true">↗</span></span>'
            '</button>')
    note = ('<p class="evidence-intro">青緑＝過去の複合条件一致、青＝基礎指標、グレー＝参考研究。色は買い推奨・予想確率ではありません。</p>' if has_research_evidence else '')
    return note + '<div class="pickup-grid">' + ''.join(cards) + '</div>'


def _definition_list(items, css_class):
    return '<dl class="' + css_class + '">' + ''.join(
        '<div><dt>' + plain(label) + '</dt><dd>' + value(content) + '</dd></div>'
        for label, content in items) + '</dl>'


def _stat(label, content, key):
    return '<div class="detail-stat" data-metric="' + plain(key) + '"><small>' + plain(label) + '</small>' + content + '</div>'


def _runs_html(facts, notes=None, cells=None):
    from .past_clock_evidence import facts as clock_facts, late_label, early_label, historical_jra
    by_label = {}
    notes = notes if isinstance(notes, Mapping) else {}
    for run in _items(facts.get("runs")):
        if isinstance(run, Mapping) and run.get("label") in RUN_LABELS:
            by_label.setdefault(run["label"], run)
    cards = []
    cells = cells or {}
    for label in RUN_LABELS:
        run = by_label.get(label, {})
        clock = clock_facts(run)
        from .clock_reference_display import label as ref_label, delta_label
        key = {"3走前":"run_old","2走前":"run_middle","前走":"run_latest"}[label]
        ref = cells.get(key+"_clock_reference")
        reference_line = ((ref_label(ref) + (" / "+delta_label(ref) if delta_label(ref) else "")) if clock["finish_time"] and ref and ref.get("races") else None)
        cards.append(
            '<article class="detail-run"><h5>' + plain(label) + '</h5>'
            '<div class="detail-run-result"><span><small>着順</small><b>' +
            value(run.get("finish")) + '</b></span><span><small>タイム指数</small><b>' +
            value(run.get("time_index")) +
            (' <span class="maximum-match" title="保存された最高指数と一致">★</span>'
             if run.get("is_maximum") else '') + '</b></span></div>' +
            _definition_list((("開催日", run.get("date")),
                              ("開催条件", run.get("condition")),
                              ("クラス", run.get("class_raw"))) + tuple((k,v) for k,v in (
                              ("走破タイム",clock["finish_time"]),("前半3F",early_label(run) if historical_jra(run) else None),("後半3F" if historical_jra(run) else "上がり3F",late_label(run)),
                              ("実績ペース",clock["past_pace"]),("馬場",clock["past_going"]),("序盤通過",clock["past_initial_position"]),("実4角" if clock["past_corner4"] is not None and clock["past_corner4"]==clock["past_last_position"] else "終盤通過",clock["past_last_position"]),("クラス別参考",reference_line)) if v is not None), "detail-run-facts") +
            ('<p class="detail-run-short-review"><b>競馬新聞短評</b>：' + value(notes[label]) + '</p>'
             if notes.get(label) else '') + '</article>')
    return '<div class="detail-runs">' + ''.join(cards) + '</div>'


def _conditions_html(facts):
    records = []
    for record in _items(facts.get("condition_records")):
        if not isinstance(record, Mapping):
            continue
        text = record.get("counts_text") or record.get("text")
        if not text:
            starts, top3 = number(record.get("starts")), number(record.get("top3"))
            label = str(record.get("label") or "条件未取得")
            if (starts is not None and top3 is not None and starts.is_integer()
                    and top3.is_integer() and 0 <= top3 <= starts):
                text = f"{label}：{int(starts)}戦{int(top3)}回3着以内"
            else:
                text = label + "：未取得"
        unknown = number(record.get("unknown"))
        records.append('<li><span>' + value(text) + '</span><small>対象：' +
                       value(record.get("scope")) +
                       (' / 着順未取得 ' + value(unknown) + '走' if unknown else '') +
                       '</small></li>')
    return ('<ul class="detail-condition-records">' + ''.join(records) + '</ul>'
            if records else '<p class="no-data">条件別実績は未取得</p>')


def _material_html(item):
    if isinstance(item, (list, tuple)):
        return '<ul>' + ''.join('<li>' + value(_unmarked(entry)) + '</li>'
                               for entry in item) + '</ul>' if item else '<p>未取得</p>'
    return '<p>' + value(_unmarked(item)) + '</p>'


# Provisional observation threshold, not a learned cutoff or score adjustment.
INDEX_DROP_REVIEW = 30

def run_review_flags(cells):
    flags = {}
    for previous, current in (("run_old","run_middle"),("run_middle","run_latest")):
        a, b = cells.get(previous), cells.get(current)
        if a is not None and b is not None and a-b >= INDEX_DROP_REVIEW:
            flags[current] = f"指数急落 {value(a)} → {value(b)}（{b-a:+g}）"
    for key in ("run_old","run_middle","run_latest"):
        finish = str(cells.get(key+"_finish") or "")
        if finish in ("中止","競走中止","失格","取消","除外"):
            flags[key] = (flags[key]+"／" if key in flags else "")+"保存着順："+finish
    return flags


def _past_run_review_html(horse, cells, facts):
    from .candidate_profile import day
    ctx = _mapping(horse.get("race_context"))
    current = day(ctx.get("race_date") or ctx.get("date"))
    runs = {r.get("label"):r for r in _items(facts.get("runs")) if isinstance(r,Mapping)}
    flags = run_review_flags(cells)
    parts = ['<section class="detail-past-review"><h4>過去走の要因確認</h4>',
             '<p class="detail-note">指数30以上の低下は暫定の確認対象です。異常の原因や能力低下は断定せず、指数・採点は変更しません。</p>']
    if not flags:
        parts.append('<p>急落・競走異常の保存記録による確認対象なし（原因の有無を保証するものではありません）。</p>')
    for key,label in zip(("run_old","run_middle","run_latest"),RUN_LABELS):
        if key not in flags:
            continue
        run = runs.get(label,{})
        parts.append('<article class="detail-past-review-item"><b>'+plain(label+"："+flags[key])+'</b>')
        passing = str(run.get("passing_order") or "").strip()
        parts.append('<p>通過順：'+value(passing if passing not in ("未取得","—","-") else None)+'</p>')
        note = cells.get(key+"_note")
        if note:
            parts.append('<p>保存短評：'+value(note)+'</p>')
        parts.append('<p>着差・裁決・疾病等：原因未確認（成績原文を確認してください）</p>')
        rid = str(run.get("race_id") or "")
        when = day(run.get("date"))
        if current and when and when < current and re.fullmatch(r"20[0-9]{10}",rid):
            parts.append('<a href="https://db.netkeiba.com/race/'+rid+'/" target="_blank" rel="noopener noreferrer">過去レース成績を確認（netkeiba）</a>')
        else:
            parts.append('<p>過去レースへのリンク未取得</p>')
        parts.append('</article>')
    earlier = _items(facts.get("earlier_same_condition_top3"))
    parts.append('<h5>近3走より前の同場同距離3着内実績</h5>')
    if earlier:
        parts.append('<ul>'+''.join('<li>'+value(r.get("date"))+' ・ '+value(r.get("finish"))+' ・ '+value(r.get("class_raw"))+'</li>' for r in earlier if isinstance(r,Mapping))+'</ul>')
    else:
        parts.append('<p>保存履歴から確認できる追加実績なし（未取得を含む）</p>')
    return ''.join(parts)+'</section>'


def _class_history_html(horse, facts):
    from .race_explorer_columns import _past_class, _past_finish
    runs = _items(facts.get("saved_class_history"))
    parts = ['<section class="detail-class-history"><h4>クラス別の過去実績（確認済み '+str(len(runs))+'走／最大5走）</h4>',
             '<p class="detail-note">発走前の保存履歴から確認できた実出走のみ。組区分は元の表記を維持し、クラスの上下関係は推測しません。</p>']
    if not runs:
        return ''.join(parts)+'<p>追加履歴未取得</p></section>'
    parts.append('<div class="detail-class-history-scroll"><table class="detail-class-history-table" aria-label="クラス別の過去実績"><colgroup><col class="history-date"><col class="history-condition"><col class="history-class"><col class="history-finish"><col class="history-index"></colgroup><thead><tr><th scope="col">開催日</th><th scope="col">条件</th><th scope="col">クラス・組</th><th scope="col">着順</th><th scope="col">指数</th></tr></thead><tbody>')
    for run in runs:
        if not isinstance(run, Mapping):
            continue
        condition = '・'.join(str(run.get(k)) for k in ("venue","surface","distance") if run.get(k) and run.get(k)!="未取得")
        parts.append('<tr><td>'+value(run.get("date"))+'</td><td>'+value(condition)+'</td><td>'+value(_past_class(run,horse.get("mode")))+'</td><td>'+value(_past_finish(run.get("finish")))+'</td><td>'+value(run.get("time_index"))+'</td></tr>')
    return ''.join(parts)+'</tbody></table></div><p class="detail-note">保存範囲：'+str(len(runs))+'走／最大5走。保存または照合済みの履歴のみ。4・5走前がない場合は、競馬新聞HTMLの補完欄を確認してください。</p></section>'


def four_ability_facts(horse, cells, facts=None):
    """Separate descriptive axes. No fitted score, ranking or recommendations."""
    from math import isfinite
    from statistics import mean, median, pstdev
    from .candidate_profile import day
    from .condition_fit import _distance_int, _venue_key, _turn_key
    from .recent_condition_facts import surface
    from .race_explorer_columns import _past_class, _past_finish
    facts = _facts(horse) if facts is None else facts
    current = _mapping(facts.get("current_condition"))
    context = _mapping(horse.get("race_context"))
    profile = _mapping(horse.get("profile"))
    target = day(context.get("race_date") or context.get("date") or context.get("開催日"))

    def venue(v):
        return _venue_key(v) if v and str(v).strip() not in ("未取得","不明","—","-","nan") else ""

    def cond(r):
        return venue(r.get("venue")), surface(r.get("surface")), _distance_int(r.get("distance"))

    v, s, d = cond(current)
    turn = _turn_key(context.get("turn") or context.get("direction") or current.get("turn"))
    def stats(seq):
        values = []
        for r in seq:
            x = r.get("time_index")
            if isinstance(x, bool):
                continue
            try:
                n = float(x)
                if isfinite(n):
                    values.append(n)
            except (ValueError, TypeError, OverflowError):
                pass
        return dict(n=len(values), starts=len(seq), mean=mean(values) if values else None,
                    median=median(values) if values else None,
                    maximum=max(values) if values else None,
                    minimum=min(values) if values else None,
                    sd=pstdev(values) if len(values)>=2 else None)

    # Prefer original dated observations. Supplemental history does not
    # overwrite any existing value. Future/current races and cancellations
    # are excluded; missing indices never turn into zero.
    def dated(seq):
        by_date = {}
        for r in seq:
            if not isinstance(r,Mapping):
                continue
            when = day(r.get("date"))
            finish = _past_finish(r.get("finish"))
            if target and when and when < target and finish and re.fullmatch(r"[1-9]\d*着",finish):
                by_date.setdefault(when,r)
        return [by_date[k] for k in sorted(by_date,reverse=True)]

    recent = dated(_items(facts.get("runs")))[:3]
    history = dated(recent + list(_items(facts.get("saved_class_history"))))[:5]
    same_distance = [r for r in history if s and d and cond(r)[1:] == (s,d)]
    def same_course(r):
        if not v or cond(r)[0] != v:
            return False
        previous_turn = _turn_key(r.get("turn"))
        return not (turn in ("左","右","直") and previous_turn in ("左","右","直") and turn != previous_turn)
    same = [r for r in same_distance if same_course(r)]

    def cls(r):
        label = _past_class(r,horse.get("mode"))
        # Do not allow a misclassified local A/B/C label in central racing,
        # or an unspecified '重賞' to imply an identical class.
        if horse.get("mode") == "jra":
            return label if label and re.fullmatch(r"(?:[123]勝(?:クラス)?|新馬|未勝利|OP|オープン|L|G[123])",label) else None
        return label if label and re.fullmatch(r"(?:[ABC](?:[1-9][0-9]?(?:[一二三四五六七八九十百\d組\s\-ー－]*)?|級)?|[23]歳[一二三四五六七八九十百\d組\s\-ー－新馬未勝利]+)",label) else None
    current_class = cls(dict(venue=v,date=target.isoformat() if target else None,
        race_id=context.get("race_id"),race_name=context.get("race_name") or context.get("レース名"),
        class_raw=profile.get("current_class") or context.get("raw_class_text") or context.get("race_data2"),
        class_grade_raw=context.get("race_grade"),surface=s))
    class_runs = [r for r in history if current_class and v and s
                  and cond(r)[:2] == (v,s) and cls(r)==current_class]
    joint = [r for r in same if any(r is p for p in class_runs)]
    return dict(base=cells.get("ability"),base_rank=cells.get("ability_rank"),
                grade=cells.get("research_sabcd"),distance_index=cells.get("distance"),
                course_index=cells.get("course"),current_class=current_class,
                prior_class=cls(recent[0]) if recent else None,
                recent=stats(recent),history=stats(history),
                same_distance=stats(same_distance),same=stats(same),
                same_class=stats(class_runs),same_condition_class=stats(joint),
                class_top3=sum(_past_finish(r.get("finish")) in ("1着","2着","3着") for r in class_runs),
                class_baseline=None)


def _four_stat(stats, key):
    v=stats.get(key)
    return f"{v:.1f}（{stats['n']}走）" if v is not None else "未取得"


def _four_groups(x, compact=False):
    base = value(x["base"]) if x["base"] is not None else "未取得"
    if x["base_rank"] is not None:
        base += f"（{x['base_rank']}位）"
    same=x["same"]; recent=x["recent"]; cl=x["same_class"]
    def spread(z):
        return f"{z['minimum']:.1f} ～ {z['maximum']:.1f}" if z["n"] else "未取得"
    groups=[
        ("base","基礎能力",[("現行純能力",base)]),
        ("condition","条件別能力",[("同場・同馬場・同距離 平均",_four_stat(same,"mean")),
            ("中央値",_four_stat(same,"median")),("最高",_four_stat(same,"maximum")),
            ("同馬場・同距離 平均",_four_stat(x["same_distance"],"mean"))]),
        ("class","クラス別能力",[("今回クラス・組",x["current_class"] or "未確認"),
            ("同会場・同馬場・同クラス 平均",_four_stat(cl,"mean")),
            ("同条件かつ同クラス 平均",_four_stat(x["same_condition_class"],"mean")),
            ("クラス基準との差","未算出")]),
        ("stability","現在能力・近走推移（参考）",[("近3走平均",_four_stat(recent,"mean")),
            ("中央値",_four_stat(recent,"median")),("指数範囲",spread(recent)),
            ("標準偏差",_four_stat(recent,"sd"))])]
    if compact:
        return [(key,title, [rows[i] for i in indices])
                for (key,title,rows),indices in zip(groups,((0,),(0,1),(0,1),(0,2,3)))]
    return groups


def _four_ability_detail_html(horse,cells,facts):
    x=four_ability_facts(horse,cells,facts)
    return ('<section class="four-ability-detail"><h4>4つの能力比較（参考）</h4>'
            '<p class="detail-note">保存済みの開催日前履歴を4つの視点で表示。純能力と重複する項目もあります。条件・クラスは最大5走、安定性は近3走。新評価点ではありません。1走のみの指数は参考値です。</p>'
            '<div class="four-ability-grid">'
            + ''.join('<section class="four-ability-panel four-'+key+'"><h5>'+plain(title)+'</h5>'
                      +_definition_list(rows,"four-ability-values")+'</section>'
                      for key,title,rows in _four_groups(x))
            +'</div><p class="detail-note">保存実出走 '+str(x["history"]["starts"])+'走・指数あり '+str(x["history"]["n"])
            +'走。クラス別能力はクラス表記の一致のみ。基準指数・相手関係補正は未実装です。</p></section>')


def four_rank_reason_html(trial, old_grade=None):
    if not trial:
        return ""
    from .four_ability_trial import AXES, LABELS
    score=trial.get("score")
    grade=trial.get("grade") or "未算出"
    status="（暫定）" if trial["status"]=="provisional" else ""
    descriptions=dict(base="現行純能力", condition="同場同馬場同距離の中央値（2走以上）",
        **{"class":"同会場同馬場・同クラス表記の平均（2走以上）"},
        stability="近3走の中央値 − 標準偏差×0.5（2走以上）")
    parts=['<section class="four-rank-explanation" tabindex="-1"><h4>4能力試験ランクの根拠</h4>',
           '<p><strong>'+plain(grade+status)+'</strong> ／ 取得 '+str(trial["coverage"])+'/4項目'
           + (' ／ 相対点 '+f'{score:.1f}' if score is not None else '')+'</p>',
           '<p class="detail-note">現行SABCD：'+value(old_grade)+'。新ランクは試験用の相対評価であり、確率・正式採点ではありません。</p>',
           '<div class="four-ability-grid">']
    known_axes = [key for key in AXES if trial["axes"][key]["percentile"] is not None]
    if score is not None:
        ordered=sorted(known_axes,key=lambda k:trial["axes"][k]["percentile"],reverse=True)
        strongest=LABELS[ordered[0]]
        weakest=LABELS[ordered[-1]]
        lower={"S":80,"A":65,"B":45,"C":25,"D":0}[grade]
        upper={"S":100,"A":80,"B":65,"C":45,"D":25}[grade]
        parts.insert(3,'<p class="four-rank-summary">'+plain(
            grade+status+'：相対点 '+f'{score:.1f}'+'。'+str(lower)+'〜'+str(upper)
            +'の判定帯。比較できた項目では'+strongest+'が最も高く、'+weakest+'が最も低い。'
            +(' 未確認1項目は中立補完。' if trial["coverage"]==3 else ''))+'</p>')
    else:
        parts.insert(3,'<p class="four-rank-summary">比較できる項目が3つ未満のためランク未算出。能力が低いという意味ではありません。</p>')
    for key in AXES:
        row=trial["axes"][key]
        pct=row["percentile"]
        known=pct is not None
        rows=[("使用指標",descriptions[key]),("実測・算出値",f'{row["raw"]:.1f}' if row["raw"] is not None else "未取得・不足"),
              ("比較対象",f'{row["peers"]}頭'),("相対水準",f'{pct:.1f}/100' if known else "比較不能"),
              ("配点",f'{row["contribution"]:.1f}/25' if known else "中立補完12.5（実績ではない）")]
        parts.append('<section class="four-ability-panel four-'+key+'"><h5>'+LABELS[key]+'</h5>'
                     +_definition_list(rows,"four-ability-values")+'</section>')
    parts.append('</div><p class="detail-note">4項目各25点、出走馬内の相対位置を等配分。各項目の比較対象3頭以上。3項目は暫定、2項目以下は未算出。S≥80、A≥65、B≥45、C≥25、その他D。閾値・係数は未検証。クラス基準補正は未実装。</p></section>')
    return ''.join(parts)


def four_ability_overview_html(view,cells):
    """One compact read-only research panel alongside the normal lineup."""
    from .race_explorer_ui import rank_default_order
    ordered=sorted(view,key=lambda h:rank_default_order(cells[str(h.get("no",""))]))
    out=['<details class="four-ability-overview"><summary>4能力を全頭比較（研究）</summary>'
         '<p class="detail-note">現行SABCD順・同ランク内は純能力順。馬ごとの指数は独立した観測値で、新しい総合点や選出は行いません。条件・クラス最大5走、安定性近3走。クラス基準補正は未算出。</p>']
    for h in ordered:
        row=cells[str(h.get("no",""))]
        x=four_ability_facts(h,row)
        out.append('<article class="four-ability-overview-row"><div class="four-ability-horse"><b>'
                   +plain(h.get("no"))+' '+plain(h.get("name"))+'</b><small>SABCD '+value(x["grade"])+'</small></div>'
                   +''.join('<section class="four-ability-panel four-'+key+'"><h5>'+plain(title)+'</h5>'
                            +_definition_list(rows,"four-ability-values")+'</section>'
                            for key,title,rows in _four_groups(x,compact=True))+'</article>')
    return ''.join(out)+'</details>'


def _condition_review(cells, facts, horse):
    """Five factual comparison axes; no new rank, score, or outcome inference."""
    from math import isfinite
    from .candidate_profile import day
    from .condition_fit import _distance_int, _venue_key
    from .recent_condition_facts import surface
    from .race_explorer_columns import _past_class, _past_finish
    current = _mapping(facts.get("current_condition"))
    context = _mapping(horse.get("race_context"))
    target = day(context.get("race_date") or context.get("date") or context.get("開催日"))
    venue = _venue_key(current.get("venue"))
    ground = surface(current.get("surface"))
    dist = _distance_int(current.get("distance"))
    def finite(v):
        if isinstance(v,bool):
            return None
        try:
            x=float(v)
            return x if isfinite(x) else None
        except (TypeError,ValueError):
            return None
    def condition(r):
        return (_venue_key(r.get("venue")),surface(r.get("surface")),_distance_int(r.get("distance")))
    def dated_starts(seq):
        by_date={}
        for r in seq:
            if not isinstance(r,Mapping):
                continue
            when=day(r.get("date"))
            finish=_past_finish(r.get("finish"))
            if target and when and when < target and finish and re.fullmatch(r"[1-9]\d*着",finish):
                by_date.setdefault(when,r)
        return [by_date[d] for d in sorted(by_date,reverse=True)]
    recent=dated_starts(_items(facts.get("runs")))
    history=dated_starts(list(recent)+list(_items(facts.get("saved_class_history"))))[:5]
    def index_mean(runs):
        vals=[x for r in runs if (x:=finite(r.get("time_index"))) is not None]
        return (sum(vals)/len(vals) if vals else None,len(vals))
    same_distance=[r for r in recent if ground and dist and condition(r)[1:]==(ground,dist)]
    same_course=[r for r in same_distance if venue and condition(r)[0]==venue]
    all_avg,all_n=index_mean(recent)
    dist_avg,dist_n=index_mean(same_distance)
    course_avg,course_n=index_mean(same_course)
    previous=recent[0] if recent else {}
    prev_dist=condition(previous)[2]
    profile=_mapping(horse.get("profile"))
    current_class=_past_class(dict(venue=venue,date=target.isoformat() if target else None,
        race_id=context.get("race_id"),class_raw=profile.get("current_class") or context.get("raw_class_text"),
        race_name=context.get("race_name") or context.get("レース名"),
        class_grade_raw=context.get("race_grade")),horse.get("mode"))
    def class_label(r):
        return _past_class(r,horse.get("mode"))
    # Compare the explicit label literally within the same venue/surface.
    # Never infer that numbered groups are interchangeable or ordinal.
    class_matches=[r for r in history if venue and ground and current_class and condition(r)[:2]==(venue,ground)
                   and class_label(r)==current_class]
    class_top3=sum(_past_finish(r.get("finish")) in ("1着","2着","3着") for r in class_matches)
    prior_positions=[(r.get("label") or r.get("date"),r.get("passing_order")) for r in recent
                     if re.fullmatch(r"\d+(?:\s*[-→,・ ]\s*\d+)+",str(r.get("passing_order") or ""))]
    return dict(all_avg=all_avg,all_n=all_n,dist_avg=dist_avg,dist_n=dist_n,course_avg=course_avg,course_n=course_n,
                current_dist=dist,previous_dist=prev_dist,current_class=current_class,
                previous_class=class_label(previous),class_n=len(class_matches),class_top3=class_top3,
                class_shift=profile.get("class_shift"),previous_finish=_past_finish(previous.get("finish")),
                positions=prior_positions,pace=profile.get("pace"),corner=cells.get("corner"))


def _condition_review_html(cells, facts, horse):
    x=_condition_review(cells,facts,horse)
    def avg(key):
        n=x[key+"_n"]; v=x[key+"_avg"]
        return f"{v:.1f}（{n}走）" if v is not None else "未取得・該当なし"
    def index(key):
        v,r=cells.get(key),cells.get(key+"_rank")
        return f"{value(v)}（{r}位）" if v is not None and r is not None else "未取得"
    groups=[
        ("① 適性を個別に確認",[("距離指数",index("distance")),("コース指数",index("course"))]),
        ("② 今回条件での近走指数",[("近3走平均",avg("all")),("同馬場同距離平均",avg("dist")),
            ("同場同馬場同距離平均",avg("course")),("距離の変化",
             f"{x['previous_dist']}m → {x['current_dist']}m" if x["previous_dist"] and x["current_dist"] else "未取得")]),
        ("③ クラス・組の照合",[("前走 → 今回",f"{value(x['previous_class'])} → {value(x['current_class'])}"),
            ("既存のクラス比較",x["class_shift"] or "比較不能"),
            ("同じ表記・会場・馬場の確認実績",f"{x['class_n']}走中{x['class_top3']}回3着以内" if x["class_n"] else "該当なし・未確認")]),
        ("④ 前走着順",[("前走",x["previous_finish"] or "未取得")]),
        ("⑤ 位置取り・ペースの確認",[("4角想定",value(x["corner"])),("提供元ペース",x["pace"] or "未取得"),
            ("過去の実通過順"," / ".join(f"{k}：{v}" for k,v in x["positions"]) or "未取得"),
            ("想定の信頼性","未検証（想定と実績は別）")])
    ]
    return ('<details class="detail-condition-review"><summary>5項目の比較研究（採点とは独立）</summary>'
            '<p class="detail-note">開催日前の保存実出走のみ。条件別平均は近3走、クラス照合は最大5走。少数例や欠損を自動評価しません。</p>'
            + ''.join('<section><h5>'+plain(title)+'</h5>'+_definition_list(rows,"detail-basic")+'</section>' for title,rows in groups)
            +'</details>')


def _factual_observations(cells, facts):
    """Stored observations only; no model contributions or new scoring."""
    strengths, cautions, context = [], [], []
    for key, label in (("ability", "純能力"), ("distance", "距離指数"), ("course", "コース指数")):
        n, rank = cells.get(key), cells.get(key+"_rank")
        if n is None or rank is None:
            context.append((label, "数値または順位が未取得"))
        elif 1 <= rank <= 3:
            strengths.append((label+"・上位3位", f"{value(n)}（{rank}位）"))
        else:
            context.append((label+"の順位", f"{value(n)}（{rank}位）"))
    keys = ("run_old", "run_middle", "run_latest")
    finishes = []
    for k in keys:
        m = re.fullmatch(r"([1-9][0-9]*)(?:着)?", str(cells.get(k+"_finish") or "").strip())
        finishes.append(int(m.group(1)) if m else None)
    known = [f for f in finishes if f is not None]
    seq = " → ".join(f"{f}着" if f is not None else "未取得" for f in finishes)
    if finishes[-1] is not None and finishes[-1] <= 3:
        strengths.append(("前走3着以内", seq))
    elif len(known) == 3 and all(f > 3 for f in known):
        cautions.append(("近3走に3着以内なし", seq))
    else:
        context.append(("近3走着順", seq))
    prev, latest = cells.get("run_middle"), cells.get("run_latest")
    if prev is not None and latest is not None:
        delta = latest - prev
        desc = f"{value(prev)} → {value(latest)}（{delta:+g}）・条件差に注意"
        if delta < 0:
            cautions.append(("前走タイム指数が低下", desc))
        else:
            context.append(("前走タイム指数の変化", desc))
    cond = next((r for r in _items(facts.get("condition_records"))
                 if isinstance(r, Mapping) and r.get("key") == "venue_distance"), {})
    starts, top3, counts = cond.get("starts"), cond.get("top3"), cond.get("counts")
    if type(starts) is int and starts > 0 and type(top3) is int and 0 <= top3 <= starts:
        valid = (isinstance(counts, (list,tuple)) and len(counts) == 4
                 and all(type(x) is int and x >= 0 for x in counts)
                 and sum(counts) == starts and sum(counts[:3]) == top3)
        desc = ("-".join(map(str, counts))+"・" if valid else "") + f"{starts}走中{top3}回3着以内（近3走）"
        if cond.get("unknown"):
            desc += "・一部未確認"
        if top3:
            strengths.append(("同場同距離の3着内実績", desc))
        else:
            cautions.append(("同場同距離の確認済み好走なし", desc))
            if cells.get("distance") is not None and cells.get("distance_rank") in (1,2,3):
                context.append(("指数と実績の違い", "距離指数は上位ですが、同場同距離の確認済み3着内実績はありません。"))
    else:
        context.append(("同場同距離実績", "該当なし・未確認は下欄で区別"))
    rate, sample = cells.get("jockey_place_rate"), cells.get("jockey_sample_size")
    context.append(("騎手複勝率", f"{rate:g}%（{sample}走）" if rate is not None and sample else "未取得"))
    for key, label in (("rest_label","休養"), ("weight_delta_label","斤量前走比"), ("jockey_change","騎手変更")):
        if cells.get(key):
            context.append((label, str(cells[key])))
    return strengths, cautions, context


def _observation_html(cells, facts):
    html = ['<section class="detail-factual-observations"><h4>データから確認できる特徴</h4>',
            '<p class="detail-note">上位3位は指数の相対順位です。好走率・加減点ではありません。数値だけで判断できない材料は確認欄に分けています。</p>',
            '<div class="detail-observation-grid">']
    for key, label, rows in zip(("strength","caution","context"),
                               ("強み・注目材料","不安・注意材料","その他の確認材料"), _factual_observations(cells,facts)):
        html.append(f'<section class="detail-observation detail-observation-{key}"><h5>{label}</h5>')
        html.append('<ul>'+''.join('<li><b>'+plain(title)+'</b><span>'+plain(desc)+'</span></li>' for title, desc in rows)+'</ul>'
                    if rows else '<p>確認できる特筆材料なし</p>')
        html.append('</section>')
    return ''.join(html)+'</div></section>'


def _index_trend_html(cells):
    """Signed bars: no fabricated zero for missing values."""
    values = [cells.get(k) for k in ("run_old","run_middle","run_latest")]
    scale = max([abs(v) for v in values if v is not None]+[1])
    out = ['<div class="detail-index-trend"><h5>近3走タイム指数の推移</h5><div class="detail-index-trend-grid">']
    for label,n in zip(RUN_LABELS,values):
        size = min(50, abs(n)/scale*50) if n is not None else 0
        direction = "negative" if n is not None and n < 0 else "positive"
        out.append('<div class="detail-trend-item"><span>'+plain(label)+'</span><b>'+value(n)+'</b>'
                   '<div class="detail-trend-track"><i class="detail-trend-bar '+direction+
                   '" style="--trend-size:'+f'{size:.2f}'+'%"></i></div></div>')
    return ''.join(out)+'</div><p class="detail-note">中央線は0。負の指数は左、正の指数は右。条件差は補正していません。</p></div>'


def detail_html(horse, four_trial=None):
    """Render the one shared detail body for pickup and all-runner navigation."""
    from .race_explorer_second_look import second_look_html, input_quality_html
    from .race_explorer_trial_audit import horse_html as trial_horse_html, independent_reason_html
    from .nar_body_weight_ui import horse_detail_html as nar_body_weight_detail_html
    facts = _facts(horse)
    metrics = _metrics(horse, facts)
    from .unified_ai_score import VIEW_KEY, displayed_score, gauge
    score_mode = VIEW_KEY in horse
    cells = records([horse], detail=True)[str(horse.get("no", ""))]
    from .course_evidence_comparison import evidence, horse_evidence_html
    cells.update(evidence(horse, cells))
    basic = [
        ("性齢", horse.get("age")),
        ("今回騎手", facts.get("current_jockey")),
        ("前走騎手", facts.get("previous_jockey")),
        ("騎手継続・変更", facts.get("jockey_change")),
        ("現在の斤量", facts.get("weight_label")),
        ("前走比", facts.get("weight_delta_label")),
        ("前走間隔", facts.get("rest_label")),
        ("想定脚質", _unmarked(cells.get("style"))),
        ("単勝オッズ（観測）", (str(cells["odds"]) + "倍") if cells.get("odds") is not None else "未取得"),
        ("複勝オッズ（観測）", (
            str(cells["place_odds"]) +
            ("〜" + str(cells["place_odds_high"]) if cells["place_odds"] != cells["place_odds_high"] else "") +
            "倍") if cells.get("place_odds") is not None and cells.get("place_odds_high") is not None else "未取得"),
        ("クラス・重賞注目", cells.get("class_attention")),
        ("注目根拠", cells.get("class_attention_reason")),
    ]
    body_key = "jra_body_weight" if horse.get("mode") == "jra" else "nar_body_weight"
    body, delta = cells.get(body_key), cells.get(body_key+"_change_label")
    low, high = cells.get(body_key+"_min"), cells.get(body_key+"_max")
    rate, sample = cells.get("jockey_place_rate"), cells.get("jockey_sample_size")
    basic.extend([
        ("人気（観測）", f"{cells['popularity']}人気" if cells.get("popularity") is not None else None),
        ("オッズ取得時刻", cells.get("odds_time")),
        ("騎手複勝率・走数", f"{rate:g}%（{sample}走）" if rate is not None and sample else None),
        ("騎手集計条件", cells.get("jockey_stat_condition")),
        ("当日馬体重", f"{body}kg"+(f"（{delta}）" if delta else "") if body is not None else None),
        ("連対時馬体重", f"{low}〜{high}kg" if low is not None and high is not None else None),
        ("連対時体重の対象範囲", cells.get(body_key+"_paired_scope")),
        ("連対時体重の対象走数", cells.get(body_key+"_paired_count")),
    ])
    # A deliberate click and expansion is required to read betting-sounding
    # research roles. Never place these under S/A/B/C/D in the main list.
    day_check = (_mapping(horse.get("jra_race_day_check"))
                 if horse.get("mode") == "jra"
                 else _mapping(horse.get("nar_race_day_check")))
    fusion = _mapping(horse.get("research_formal_sabcd_fusion"))
    fusion_rank = fusion.get("rank")
    unified_rank = cells.get("unified_sabcd_rank")
    previous_unified = _mapping(horse.get("unified_sabcd_previous"))
    if not horse.get("independent_ai_sabcd"):
        previous_unified = _mapping(horse.get("unified_sabcd"))
    independent_grade = _mapping(horse.get("independent_ai_sabcd"))
    ai_score = cells.get("independent_ai_sabcd_score")
    ai_rank = cells.get("independent_ai_rank")
    research_rows = [
        ("独立AI評価", cells.get("research_sabcd")),
        ("独立AI点（未校正）", f"{ai_score*100:.1f}" if ai_score is not None else None),
        ("独立AI順位", f"{ai_rank}位" if ai_rank is not None else None),
        ("統合研究順位", (str(unified_rank) + "位") if isinstance(unified_rank, int) else "判定不可"),
        ("統合相対強度（確率ではありません）", cells.get("research_sabcd_score")),
        ("統合評価の根拠", cells.get("research_sabcd_reason")),
        ("統合状態", cells.get("unified_sabcd_status")),
        ("独立AI参考値（未校正）", ai_score),
        ("元の研究モデル値（未校正）", cells.get("research_sabcd_weight_class_score")),
        ("旧正式順位（比較用）", (str(cells["rank"]) + "位") if cells.get("rank") is not None else "判定不可"),
        ("旧式25/75順位（研究比較）", (
            str(fusion_rank) + "位" if isinstance(fusion_rank, int) else "判定不可")),
        ("旧式25/75順位の根拠（研究比較）", fusion.get("reason")),
        ("研究上の位置づけ（未検証）", cells.get("research_positioning_label")),
        ("位置づけの根拠と注意", cells.get("research_positioning_reason")),
        ("距離・近走の適性注目（研究）", cells.get("research_suitability_label")),
        ("適性注目の根拠・注意", cells.get("research_suitability_reason")),
        ("指数適性の再点検（研究）", cells.get("research_index_rescue_label")),
        ("指数適性再点検の根拠・注意", cells.get("research_index_rescue_reason")),
        ("別モデルとの照合（研究）", day_check.get("role")),
        ("照合・位置予測の根拠", " ／ ".join(day_check.get("reasons") or [])),
    ]
    if cells.get("research_sabcd_retro"):
        research_rows.append(("保存済み予想との関係", "後日算出。発走前の当時予想ではありません"))
    research_html = (
        '<details class="detail-research-model"><summary>研究評価の詳細（任意）</summary>'
        '<p class="detail-note">通常一覧と馬別詳細には新SABCDのみ表示します。旧モデルの順位・参考材料は比較資料です。評価の一致・候補ラベルは購入指示ではありません。'
        '正式順位・印・馬券判断は変わりません。</p>'
        + _definition_list(research_rows, "detail-research-facts")
        + '</details>'
    )
    if horse.get("mode") == "jra":
        basic.append(("調教評価", facts.get("training")))
    form_html = ""
    if horse.get("mode") == "nar":
        score = cells.get("nar_hybrid_score")
        rank = cells.get("nar_hybrid_rank")
        reason = cells.get("nar_hybrid_reason")
        form_html = (
            '<section class="detail-nar-hybrid"><h4>今回評価（研究）</h4>'
            '<p><b>' + (value(score) if score is not None else '未取得') + '</b>'
            '｜' + (value(rank) + '位' if rank is not None else '順位未取得') + '</p>'
            '<p>補正根拠：' + value(reason) + '</p>'
            '<p class="detail-note">純能力を土台に過去の同条件・実4角・騎手・厳密対戦で補正した検証用評価。正式順位・印・購入判断は変更しません。</p>'
            '</section>'
        )
    metric_values = [
        ("純能力指数", "純能力", "ability", "ability_rank"),
        ("距離指数", "距離", "distance", "distance_rank"),
        ("コース指数", "コース", "course", "course_rank"),
        ("3走平均指数", "3走平均", "average", None),
        ("★最高指数", "★最高", "maximum", None),
    ]
    for key, label in (("star", "同場同距離指数"), ("away", "別場同距離指数")):
        if cells.get(key) is not None:
            metric_values.append((label, label, key, key + "_rank"))
    stats, missing = [], []
    for label, short, key, rank_key in metric_values:
        if cells.get(key) is None:
            missing.append(short)
        else:
            stats.append(_stat(label, comparison_index_html(cells[key], cells.get(rank_key),
                                                            ranked=rank_key is not None, glyphs=not score_mode), key))
    research_tags = signals(horse, cells)
    # Present short, color-coded material immediately after the clicked name;
    # the original detailed sources remain lower in the same expanded panel.
    quick_materials = compact_materials_html(
        research_tags,
        facts.get("plus", metrics.get("plus")),
        facts.get("caution", metrics.get("caution")),
        cells.get("training") if horse.get("mode") == "jra" else None,
    )
    corner = cells.get("corner")
    if corner is None:
        missing.append('4角想定')
    else:
        stats.append(_stat("4角想定", '<b>' + value(corner) + '番手</b>', "corner"))
    changes = ''.join('<li>' + value(_unmarked(item)) + '</li>'
                      for item in _items(facts.get("changes")))
    states = [("前走間隔", facts.get("rest_label")),
              ("斤量の前走比", facts.get("weight_delta_label")),
              ("騎手", facts.get("jockey_change"))]
    if horse.get("mode") == "jra":
        states.append(("調教評価", facts.get("training")))
    raw = facts.get("stable_comment_raw")
    source = facts.get("stable_comment_source")
    original = plain(raw) if isinstance(raw, str) and raw.strip() else '未取得'
    career_html = ""
    if horse.get("mode") == "jra":
        career = horse.get("jra_career_performance")
        career = career if isinstance(career, list) else []
        entries = []
        for item in career[:36]:
            if not isinstance(item, Mapping):
                continue
            counts = [item.get(key) for key in ("wins", "seconds", "thirds", "other")]
            if not all(isinstance(n, int) and n >= 0 for n in counts):
                continue
            entries.append(
                '<li><span>' + value(item.get("label")) + '</span><b>'
                + '-'.join(str(n) for n in counts) + '</b></li>'
            )
        career_html = (
            '<section class="detail-jra-career"><h4>競馬新聞・通算戦績</h4>'
            + ('<p>数値は順に1着－2着－3着－4着以下。新聞保存時点の全戦績です。</p>'
               '<ul class="career-performance-list">' + ''.join(entries) + '</ul>'
               if entries else '<p class="no-data">全戦績は未取得（過去の保存データには新聞原文がありません）。</p>')
            + '</section>'
        )
    from .research_six_dimensions import detail_html as six_factor_detail_html
    factor_html = '' if score_mode else six_factor_detail_html(horse)
    essential = {"騎手継続・変更","前走比","前走間隔","想定脚質","騎手複勝率・走数","当日馬体重","連対時馬体重","調教評価"}
    basic_main = [(k,v) for k,v in basic if k in essential and v not in (None,"","未取得")]
    basic_extra = [(k,v) for k,v in basic if k not in essential]
    grade = cells.get("research_sabcd")
    grade_text = grade if grade in ("S","A","B","C","D") else "未取得"
    return (
        '<section class="explorer-detail"><header class="detail-header">' + number_badge(horse) +
        '<div class="detail-identity"><h3>' + value(horse.get("name")) + '</h3><p>' +
        ' ・ '.join(value(x) for x in (horse.get("age"), facts.get("weight_label"), cells.get("jockey"))) +
        '</p></div>' + (gauge(displayed_score(horse), bool(cells.get("withdrawn"))) if score_mode else '<div class="detail-grade-neutral"><small>SABCD</small><strong>'+plain(grade_text)+'</strong></div>') + '</header>' +
        '<section class="detail-evaluation"><h4>評価・指数</h4><div class="detail-stats">' +
        ''.join(stats) + '</div>' +
        ('<p class="detail-note">AI点は統一参考指数。個別指数・実績は判断材料です。</p>' if score_mode else '<p class="detail-note">指数の順位は各指標ごとに独立して表示しています。総合点や最終印による順位付けは行いません。</p>') +
        ('<p class="detail-missing-metrics">未取得：' + '・'.join(plain(label) for label in missing) + '</p>' if missing else '') +
        ('<p class="detail-note">3走平均は確認できた過去3走のタイム指数から算出した表示値です。</p>'
         if metrics.get("average_calculated") else '') + '</section>' +
        '<section class="detail-history"><h4>過去3走</h4>' +
        _runs_html(facts, horse.get("jra_past_short_notes"), cells) +
        '<p class="detail-note">参考中央値は同会場・距離・クラス表記・コース・馬場・ペースの過去3着内馬。年齢・組等未確認、母数3R未満は差を表示しません。評価に未使用。</p></section>' +
        horse_evidence_html(cells, score_only=score_mode) +
        '<section class="detail-conditions"><h4>コース・距離実績</h4>' +
        _conditions_html(facts) + '</section>' +
        '<section class="detail-basic-section"><h4>今回の状態・変更</h4>' +
        (_definition_list(basic_main, "detail-basic") if basic_main else '<p class="no-data">未取得</p>') + '</section>' +
        '<details class="detail-history-drawer"><summary>過去走・適性の詳しい内訳</summary>' +
        _observation_html(cells, facts) +
        _condition_review_html(cells, facts, horse) +
        _past_run_review_html(horse, cells, facts) +
        _class_history_html(horse, facts) + _index_trend_html(cells) + career_html + '</details>' +
        '<details class="detail-context-drawer"><summary>基本情報・新聞・厩舎コメント</summary>' +
        _definition_list(basic_extra, "detail-basic") + nar_body_weight_detail_html(horse) +
        '<section class="detail-changes"><h4>変更情報の補足</h4>' +
        ('<ul>' + changes + '</ul>' if changes else '') + '</section>' +
        '<section class="detail-source-comment"><h4>厩舎コメント原文</h4>' +
        ('<p class="detail-comment-source">出典：' + value(source) + '</p>' if source else '') +
        '<p class="detail-comment-original">' + original + '</p></section></details>' +
        ('' if score_mode else (
        '<details class="detail-model-drawer"><summary>AIの算出根拠・研究情報（任意）</summary>' +
        independent_reason_html(horse, cells) + second_look_html(horse) + _four_ability_detail_html(horse,cells,facts) +
        ('<details class="detail-quick-evidence" aria-label="従来のプラス・注意材料"><summary>従来の判断材料（比較用）</summary>' +
         '<h4>プラス・注意材料</h4><div class="detail-quick-evidence-chips">' +
         quick_materials + '</div><p>比較用の材料です。買い推奨ではありません。全文は下の詳細欄で確認できます。</p></details>'
         if quick_materials else '') +
        ('<details class="detail-legacy-factors"><summary>6項目の研究評価（比較用）</summary>'+factor_html+'</details>') +
        form_html +
        research_html +
        input_quality_html(horse) +
        trial_horse_html(horse) +
        ('<section class="detail-frozen-review"><h4>検証用チェック（2026/11/08条件固定）</h4>'
         '<p><b>' + value(cells.get("frozen_review")) + '</b></p>'
         '<p>' + value(cells.get("frozen_review_reason")) + '</p>'
         '<p class="detail-note">検証用の比較材料であり、最終順位・印・購入推奨には反映しません。</p>'
         '</section>' if horse.get("frozen_review_version") and horse.get("mode") == "jra" else '') +
        ('<section class="detail-research-evidence"><h4>クラス別・参考材料</h4>' +
         badge_html(research_tags) + '<ul class="research-evidence-explanations">' +
         ''.join('<li>' + value(tag['detail']) + '</li>' for tag in research_tags) + '</ul>' +
         evidence_note(research_tags) + '</section>' if research_tags else '') +
        '<section class="detail-interpretation"><h4>AIによる解釈・考察</h4>' +
        _material_html(facts.get("interpretation")) + '</section>' +
        '<details class="detail-legacy-materials"><summary>従来のプラス・注意材料（独立AIの寄与ではありません）</summary><div class="detail-materials"><section class="detail-plus"><h4>プラス材料</h4>' +
        _material_html(facts.get("plus", metrics.get("plus"))) + '</section>' +
        '<section class="detail-caution"><h4>注意材料</h4>' +
        _material_html(facts.get("caution", metrics.get("caution"))) + '</section></div></details>' +
        '<p class="detail-note">材料は比較のための情報で、購入判断を自動確定するものではありません。</p>'
        '</details>')) + '</section>')
