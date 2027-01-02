"""Normal A comparison workspace: typed table cells and browser-only controls."""
import json
import re

from .prediction_table_ui import number
from .final_candidate_selection import formal_score
from .race_explorer_common import comparison_index_html, number_badge, plain, value
from .race_explorer_cards import detail_html, pickup_html, run_review_flags, four_ability_facts, _four_groups, _definition_list
from .four_ability_trial import evaluate as evaluate_four_trial
from .race_explorer_columns import columns, records
from .prestart_display import win_line, win_legend, review_html, KEY as WIN_REFERENCE_KEY
from .class_margin_comparison import panel_html as class_margin_html
from .course_evidence_comparison import course_html, live_projection, evidence_cell, evidence_tabs, horse_evidence_html
from .race_explorer_visuals import ability_html, development_html, ai_score_html
from .unified_input_audit import unified_input_audit_html
from .unified_no_class_trial import trial_html as unified_no_class_trial_html
from .race_development_board import board_html
from .race_explorer_signal_rules import signals
from .race_explorer_compact_materials import compact_materials_html
from .rest_interval_attention import attention as rest_attention
from .race_display_highlights import age_class, transfer_display, highlight, memo_html
from .past_finish_margin import margin_html
from .past_clock_evidence import compact_html as past_clock_html


def ability_gauges(cells):
    """Presentation only. One existing score source and scale per race."""
    from .course_basic_reference import number as finite_number

    active = {no: row for no, row in cells.items() if not row.get("withdrawn")}
    composite = {no: finite_number(row.get("evidence_base_mix")) for no, row in active.items()}
    use_composite = len(active) >= 4 and all(
        v is not None and 0 <= v <= 100 for v in composite.values())
    source = "基本複合（参考）" if use_composite else "純能力"
    scores = composite if use_composite else {
        no: finite_number(row.get("ability")) for no, row in active.items()}
    known = [v for v in scores.values() if v is not None]
    low, high = (min(0.0, min(known)), max(known)) if known else (0.0, 0.0)
    same = bool(known) and min(known) == max(known)
    result = {}
    for no, row in cells.items():
        v = scores.get(no)
        if row.get("withdrawn"):
            result[no] = '<span class="horse-gauge horse-gauge-missing">取消・除外</span>'
        elif v is None:
            result[no] = '<span class="horse-gauge horse-gauge-missing">未取得</span>'
        else:
            label = source + " " + f"{v:.1f}" + "（同一レース内の参考値・確率ではありません）"
            bar = ''
            if len(known) >= 2:
                width = 50.0 if same else max(0.0, min(100.0, (v-low)/(high-low)*100))
                bar = ('<span class="horse-gauge-track" aria-hidden="true">'
                       + f'<span class="horse-gauge-fill" style="width:{width:.2f}%"></span></span>')
            result[no] = ('<span class="horse-gauge" title="'+plain(label)+'">'
                          + bar + '<span class="horse-gauge-value">'+f"{v:.1f}"+'</span></span>')
    return source, result


def _cell(horse, cells, key):
    if key.startswith('evidence_'):
        return evidence_cell(cells, key)
    item = cells.get(key)
    if key == 'user':
        return '<label class="user-check-target"><input type="checkbox" class="user-horse-check" data-user-check="'+plain(horse.get('no'))+'" aria-label="自分のチェック '+plain(horse.get('no'))+' '+plain(horse.get('name'))+'"></label>'
    if key == 'no':
        return number_badge(horse)
    if key == 'name':
        no = plain(horse.get('no'))
        transfer = transfer_display(horse)
        tag = ('<small class="horse-transfer" title="確認された所属情報または前走出走区分。加点なし">'+plain(transfer)+'</small>') if transfer else ''
        from .newspaper_incidents import valid_blinker
        blink=valid_blinker(horse.get("current_blinker"))
        if blink in ("初B","B"):
            label={"初B":"初ブリンカー","B":"ブリンカー着用（初着用かは未確認の場合あり）"}[blink]
            tag += '<small class="horse-transfer" style="color:'+("#b42318" if blink=="初B" else "inherit")+'" title="'+plain(label)+'">'+plain(blink)+'</small>'
        review = cells.get('current_form_review')
        if review:
            tag += '<small class="horse-transfer" style="color:#a65b12" title="'+plain(cells.get('current_form_review_reason'))+'">'+plain(review)+'</small>'
        from .running_evidence import name_lines
        summary, detail = name_lines(horse)
        observed = '<small style="display:block;white-space:normal;font-size:10px;color:inherit" title="'+plain(detail)+'">'+plain(summary)+'</small>' if summary else ''
        forecast = horse.get("unified_mark_display") or {}
        mark = forecast.get("mark")
        mark_html = ('<span class="unified-forecast-mark" style="font-size:17px;font-weight:800;margin-right:4px;display:inline-block" title="'+plain(forecast.get("reason") or "")+'" aria-label="予想印 '+plain(mark)+'">'+plain(mark)+'</span>'
                     if forecast.get("status") == "ready" and mark in ("◎","○","▲","△","☆") and not cells.get("withdrawn") else "")
        return '<button type="button" class="horse-select" data-horse-open="'+no+'" aria-expanded="false" aria-controls="horse-detail-'+no+'"><span class="horse-name-age"><strong>'+mark_html+value(item)+'</strong><span class="horse-age'+age_class(cells.get('age'))+'" title="性齢（識別色）">'+value(cells.get('age'), '―')+'</span>'+tag+'</span>'+cells.get('_ability_gauge_html','')+win_line(horse, bool(cells.get('withdrawn')))+observed+'</button>'
    if key in ('score', 'nar_hybrid_score', 'ability', 'distance', 'course', 'star', 'away'):
        rank_key = 'rank' if key == 'score' else key + '_rank'
        return comparison_index_html(item, cells.get(rank_key))
    if key in ('average', 'maximum', 'reference_score'):
        return comparison_index_html(item, ranked=False)
    if key == 'style':
        # Four squares show saved running style, not a computed race grade.
        saved = str(item or '').strip()
        style_key, squares = running_style_squares(saved)
        start, corner = cells.get('start_rank'), cells.get('corner')
        positions = ('序盤'+(value(start) if start is not None else '—')
                     +' / 4角'+(value(corner) if corner is not None else '—'))
        title = ('保存脚質：'+(saved if style_key else '未取得')
                 +'｜序盤予測：'+(str(start) if start is not None else '未取得')
                 +'｜4角予測：'+(str(corner) if corner is not None else '未取得'))
        warning = next((x for x in (cells.get("existing_negative_evidence") or []) if x.startswith("展開：")), "")
        warning_html = ('<small class="body-range-warning">'+plain(warning)+'</small>') if warning else ''
        return ('<span class="running-style-cell" title="'+plain(title)+'">'
                +squares+
                '<small class="running-style-position">'+positions+'</small>'+warning_html+'</span>')
    if key == 'corner':
        main = value(item)+'番手' if item is not None else '<span class="missing-cell">未取得</span>'
        saved_rank = cells.get('ability_rank')
        detail = '能力'+value(saved_rank)+'位' if saved_rank is not None else '能力順位未取得'
        return ('<span class="position-two-line"><strong>'+main+'</strong>'
                '<small>'+detail+'</small></span>')
    if key in ('run_old','run_middle','run_latest'):
        star = ' <span class="maximum-match" title="保存された最高指数と一致">★</span>' if cells.get(key+'_is_maximum') else ''
        note = cells.get(key+'_newspaper_comment') or cells.get(key+'_note')
        finish = cells.get(key+'_finish')
        past_class = cells.get(key+'_class')
        source = cells.get(key+'_class_source')
        class_title = ' title="'+plain(source)+'"' if source else ''
        # Finish and class are independent read-only labels. If one is absent,
        # do not suppress or guess the other, nor substitute the time index.
        history_line = ('<small class="run-finish-class">'
                        '<span class="run-finish">着順 '+value(finish)+margin_html(cells.get(key+"_margin"),finish)+'</span>'
                        '<span class="run-class"'+class_title+'>クラス '+value(past_class)+'</span>'
                        '</small>')
        # Only dated, horse-matched pre-race Data24 text; AI-generated text
        # must not be mistaken for a newspaper short review.
        note_html = ('<small class="run-short-review">短評：'+value(note)+'</small>') if note else ''
        return ('<b class="metric-number">'+value(item)+star+'</b>'
                +history_line+past_clock_html(cells,key)+
                '<small class="run-condition">'+value(cells.get(key+'_condition'))+'</small>'
                '<small>'+value(cells.get(key+'_date'))+'</small>'+note_html)
    if key == 'jockey':
        rate, n = cells.get('jockey_place_rate'), cells.get('jockey_sample_size')
        stats = ('複勝率 '+value(rate)+'%（'+value(n)+'走）'
                 if rate is not None and n else ('複勝率未取得（0走）' if n == 0 else '複勝率・走数未取得'))
        kg = cells.get('weight')
        weight = '斤量未取得'
        if kg is not None:
            delta = cells.get('weight_delta_label') if cells.get('weight_delta') is not None else None
            weight = '斤量 '+value(kg)+'kg<wbr><span>（前走比 '+value(delta)+'）</span>'
        previous, current = cells.get('previous_jockey'), item
        change = cells.get('jockey_change') or ''
        if previous and current and previous != current:
            change = previous+' → '+current
        return ('<span class="comparison-snippet jockey-evidence" title="'+plain(cells.get('jockey_stat_condition') or '対象条件未取得')+'"><strong>'+value(item)+'</strong>'
                '<small class="jockey-stat">'+stats+'</small>'
                '<small class="jockey-weight">'+weight+'</small>'
                '<small class="jockey-transition">'+value(change)+'</small></span>')
    if key == 'odds':
        # Visible win/place is combined; the hidden place field remains sortable.
        withdrawn = cells.get('withdrawn') is True
        win = (value(item)+'倍' if item is not None else
               ('取消・除外' if withdrawn else '未取得'))
        low, high = cells.get('place_odds'), cells.get('place_odds_high')
        place = (value(low) + ('〜'+value(high) if high != low else '') + '倍'
                 if low is not None and high is not None else
                 ('取消・除外' if withdrawn else '未取得'))
        return ('<span class="odds-both-cell" title="単勝 '+plain(win)+'／複勝 '+plain(place)+'">'
                '<b class="metric-number">単 '+win+'</b>'
                '<small class="place-odds-range">複 '+place+'</small></span>')
    if key == 'place_odds':
        if item is None or cells.get('place_odds_high') is None:
            return '<span class="missing-cell">'+('取消・除外' if cells.get('withdrawn') is True else '未取得')+'</span>'
        upper = cells['place_odds_high']
        interval = value(item)+('〜'+value(upper) if upper != item else '')+'倍'
        return '<span class="place-odds-range">'+interval+'</span>'
    if key == 'rank':
        # Explicit saved formal order, not a new Top5 model or research grade.
        # Missing formal ranks must not be filled from ability or SABCD.
        if item is None:
            return '<span class="missing-cell">判定不可</span>'
        if 1 <= item <= 5:
            return ('<strong class="formal-top5-rank" title="保存済み正式順位">'
                    +value(item)+'位</strong>')
        return '<span class="formal-other-rank">'+value(item)+'位</span>'
    if key == 'popularity':
        return value(item)+'番人気' if item is not None else '<span class="missing-cell">未取得</span>'
    if key in ('nar_body_weight', 'jra_body_weight'):
        from .decision_evidence import body_range_warning
        warning = body_range_warning(cells, key)
        delta = cells.get(key + '_change')
        label = cells.get(key + '_change_label')
        sign = f'({int(delta):+d})' if delta is not None else ('('+plain(label)+')' if label else '')
        low, high = cells.get(key + '_min'), cells.get(key + '_max')
        paired = (f'{int(low)}〜{int(high)}' if low is not None and high is not None
                  else '未取得')
        scope = cells.get(key+'_paired_scope')
        count = cells.get(key+'_paired_count')
        scope_note = ('<small>'+value(scope)+(f'・{count}走' if count is not None else '')+'</small>') if scope and count is not None else ''
        current = (value(int(item)) + '<span class="nar-bodyweight-change">' + plain(sign) + '</span>'
                   if item is not None else '<span class="missing-cell">未取得</span>')
        return ('<span class="nar-bodyweight-inline">'
                '<strong>' + current + '</strong>'
                '<small class="nar-bodyweight-paired">連対時 ' + plain(paired) + '</small>'+scope_note+('<small class="body-range-warning">'+plain(warning)+'</small>' if warning else ('<small>'+value(cells.get('body_range_status'))+'</small>' if cells.get('body_range_status') else ''))+('</span>'))
    if key in ('prior_class_context', 'saved_body_weight') and item:
        return ''.join('<small>'+value(part)+'</small>' for part in str(item).split('／'))
    if key == 'rest_days':
        # Keep the saved interval text/day count. This extra small annotation
        # is visual guidance only, never a new score or a forecast probability.
        base = value(cells.get('rest_label')) + (
            '<small>'+value(item)+'日</small>' if item is not None else '')
        note = rest_attention(item, horse.get('mode'), cells.get('training'))
        if not note:
            return base
        label, kind, reason = note
        return (base + '<small class="rest-attention rest-attention-'+plain(kind)+
                '" title="'+plain(reason)+'">'+value(label)+'</small>')
    if key == 'weight':
        return value(item)+'kg' if item is not None else '<span class="missing-cell">未取得</span>'
    if key == 'weight_delta':
        return value(cells.get('weight_delta_label'))
    if key in ('independent_ai_points', 'unified_trial_points'):
        if item is None:
            return '<span class="missing-cell">未取得</span>'
        points = item
        rank = cells.get('independent_ai_rank' if key == 'independent_ai_points' else 'unified_trial_rank')
        return '<b class="metric-number">'+f'{points:.1f}'+'</b>'+('<small>'+value(rank)+'位</small>' if rank is not None else '')
    if key == 'research_sabcd':
        score = cells.get('independent_ai_sabcd_score')
        rank = cells.get('independent_ai_rank')
        if item not in ('S', 'A', 'B', 'C', 'D') or score is None or rank is None:
            return '<span class="missing-cell">未取得</span>'
        provisional = cells.get("research_sabcd_provisional") is True
        tip = "新SABCD・評価根拠不足のため暫定" if provisional else "新SABCD"
        return ('<span class="comparison-metric independent-ai-evaluation" title="'+plain(tip)+'">'
                '<span class="independent-ai-grade-row"><span class="research-sabcd research-sabcd-'+plain(item)+'">'+value(item)+'</span></span>'
                + ('<small class="grade-provisional">暫定</small>' if provisional else '') + '</span>')
    if key == 'class_attention':
        return ('<span class="comparison-class-label">'+value(item)+'</span>'
                if item is not None else '<span class="missing-cell">未取得</span>')
    if key == 'ai_memo':
        # Exactly two short factual lines. Escape model-supplied strings.
        parts = str(item or '特記材料なし').splitlines()[:2]
        first = value(parts[0])
        second = ('<small>'+value(parts[1])+'</small>' if len(parts) > 1 else '')
        return ('<span class="ai-evaluation-memo" title="'+plain(str(item or '特記材料なし'))+'">'
                '<strong>'+first+'</strong>'+second+'</span>')
    if key == 'materials':
        # Short visual summaries only; records(), source facts, and detail_html()
        # retain the full wording and remain the sortable/searchable data.
        content = compact_materials_html(
            signals(horse, cells), cells.get('plus'), cells.get('caution'),
            cells.get('training') if horse.get('mode') == 'jra' else None)
        return ('<span class="comparison-snippet material-chip-list">'+content+'</span>'
                if content else '<span class="missing-cell">未取得</span>')
    if key.startswith('record_'):
        return '<span class="comparison-snippet">'+value(item)+'</span>'
    if item is None:
        return '<span class="missing-cell">未取得</span>'
    if isinstance(item, (int, float)):
        return '<b class="metric-number">'+value(item)+'</b>'
    return value(item)


def _options(schema, first=None):
    # The sort menu is deliberately compact; all other visible columns
    # remain sortable through their headers, and filters remain unchanged.
    priority = tuple(dict.fromkeys((first, 'no', 'unified_ai_display_rank', 'unified_mark_order', 'ability', 'ability_rank', 'evidence_formal_rank', 'evidence_ai_points', 'evidence_base_mix', 'corner', 'evidence_late_count', 'evidence_clock', 'running_front_count', 'jockey_place_rate', 'odds', 'compact_win', 'compact_top3', 'compact_recent_star_max', 'compact_recent_all_max', 'distance', 'course', 'star', 'average', 'rest_days'))) if first else ()
    ordered = [spec for key in priority for spec in schema if spec['key'] == key] if first else schema
    return ''.join('<option value="'+plain(spec['key'])+'"'+(' selected' if first and spec['key']==first else '')+'>'+plain({'no':'馬番順','unified_ai_display_rank':'AI評価順','compact_win':'推定勝率順','compact_top3':'推定3着内率順'}.get(spec['key'],spec['label']) if first else spec['label'])+'</option>' for spec in ordered)


def comparison_widths():
    """One width map shared by the normal and mirrored post-race table."""
    widths = dict(user=42, frame=36, no=44, name=190, jockey=160, odds=104, place_odds=98, score=120, nar_hybrid_score=108, frozen_review=128, class_attention=178, ai_memo=218, career_course=142,
                  research_sabcd=108, rank=70, popularity=70, nar_body_weight=104, jra_body_weight=104, style=102, corner=82, training=60,
                  run_old=134, run_middle=134, run_latest=134, jockey_change=160,
                  record_venue=190, record_distance=190, record_venue_distance=190, materials=220)
    mobile_widths = dict(user=28, frame=22, no=30, name=100, research_sabcd=66, jockey=132, odds=94, place_odds=83, nar_body_weight=91, jra_body_weight=91,
                         score=100, reference_score=110, nar_hybrid_score=93, frozen_review=104, class_attention=148, ai_memo=184, career_course=112, popularity=56, style=94,
                         corner=77, training=48, run_old=108, run_middle=108,
                         run_latest=108, jockey_change=128, record_venue=156,
                         record_distance=156, record_venue_distance=156, materials=176)
    widths['reference_score'] = 120
    widths.update(independent_ai_points=108, unified_trial_points=108)
    mobile_widths.update(independent_ai_points=76, unified_trial_points=76)
    return widths, mobile_widths


# Keep identity, price, weight, pure ability and optional AI fields available
# in every view. Switching tabs changes only presentation, not records.
COMPARISON_UI_RELEASE = "2027.01.03-dashboard-ver17-45"
_VIEW_COMMON = frozenset(("evidence_base_mix", "evidence_ai_points", "evidence_formal_rank", "user", "frame", "no", "name", "odds", "popularity",
                          "jra_body_weight", "nar_body_weight", "ability", "condition_attention", "exact_condition_status",
                          "research_sabcd", "independent_ai_points", "unified_trial_points"))
_VIEW_FIELDS = {
    "fit": frozenset(("jockey", "jockey_change", "distance", "course", "star",
                      "record_venue", "record_distance", "record_venue_distance", "evidence_class", "evidence_clock")),
    "recent": frozenset(("run_old", "run_middle", "run_latest", "average", "maximum",
                         "rest_days", "layoff_history", "prior_class_context", "training", "weight", "weight_delta", "class_attention", "evidence_late_count", "evidence_clock", "evidence_class")),
    "position": frozenset(("style", "jockey", "jockey_change", "weight", "weight_delta", "evidence_late_count")),
    "course": frozenset(("course", "star", "career_course", "record_venue_distance", "evidence_class", "evidence_clock")),
    "distance": frozenset(("distance", "star", "away", "record_venue_distance", "weight", "weight_delta")),
    "training": frozenset(("training", "rest_days", "layoff_history", "weight", "weight_delta", "run_latest")),
}


# Presentation-only boundaries help the eye follow blocks across a long row.
_SECTION_STARTS = frozenset(("odds", "ability", "jockey", "style", "distance",
                            "run_old", "rest_days", "class_attention", "research_sabcd"))

def _view_groups(key):
    return "common" if key in _VIEW_COMMON else " ".join(
        group for group, fields in _VIEW_FIELDS.items() if key in fields)


def lineup_widths():
    """Compact normal-table widths; the post-race mirror keeps its own sizing."""
    widths, phone = comparison_widths()
    widths["condition_attention"], phone["condition_attention"] = 112, 92
    widths.update(star=104, layoff_history=158, prior_class_context=205)
    phone.update(star=82, layoff_history=132, prior_class_context=162)
    widths.update(user=30, frame=24, no=34, name=144, odds=94, popularity=48,
                  jra_body_weight=96, nar_body_weight=96, ability=74, jockey=142,
                  style=94, training=42, distance=70, course=70,
                  run_old=116, run_middle=116, run_latest=116, average=66,
                  maximum=66, rest_days=78, weight=64, weight_delta=60,
                  jockey_change=132, record_venue=90, record_distance=90,
                  record_venue_distance=164, class_attention=90, ai_memo=168,
                  research_sabcd=56, independent_ai_points=92, unified_trial_points=92)
    phone.update(user=26, no=28, name=88, odds=78, nar_body_weight=78, jra_body_weight=78,
                 ability=60, popularity=48, training=44, research_sabcd=44,
                 record_venue=76, record_distance=76, record_venue_distance=142, class_attention=78,
                 distance=66, course=66, average=64, maximum=64, rest_days=70, weight=64, weight_delta=60,
                 independent_ai_points=76, unified_trial_points=76)
    return widths, phone


def running_style_squares(value_):
    """Shared four-box representation of the saved running style."""
    saved=str(value_ or '').strip()
    style_key=next((prefix for prefix in ('逃','先','差','追') if saved.startswith(prefix)),None)
    descriptions={'逃':'逃げ','先':'先行','差':'差し','追':'追込'}
    squares=''.join('<span class="running-style-square'+(' running-style-square-active' if prefix==style_key else '')+
        '" title="'+plain(descriptions[prefix])+'">'+prefix+'</span>' for prefix in ('逃','先','差','追'))
    return style_key, '<span class="running-style-squares" aria-label="保存脚質 '+plain(descriptions.get(style_key,'未取得'))+'">'+squares+'</span>'


def _lineup_cell(horse, cells, key):
    """Compact evidence only; keep full source text in the records and tooltip."""
    item = cells.get(key)
    if key == "research_sabcd" and item in tuple("SABCD"):
        no = plain(str(horse.get("no") or ""))
        return ('<button type="button" class="horse-select sabcd-center-button" data-horse-open="'+no+'"'
                ' aria-expanded="false" aria-controls="horse-detail-'+no+'"'
                ' aria-label="SABCDの評価根拠を開く">'+_cell(horse,cells,key)+'</button>')
    if key == "ability":
        return '<span class="lineup-pure-value">'+value(item)+'</span><small>'+value(cells.get("ability_rank"))+'位</small>' if item is not None else '<span class="missing-cell">未取得</span>'
    if key == "condition_attention":
        label=item or "未確認"
        note=cells.get("condition_attention_note") or "未確認"
        example=cells.get("condition_attention_example")
        return ('<span class="raw-trend" title="'+plain(note)+'">'
                '<span class="raw-trend-label">'+plain(label)+'</span>'
                + ('<small class="raw-trend-note">'+plain(example)+'</small>' if example else '')
                + '</span>')
    if key == "exact_condition_status":
        label=item or "未確認"
        note=cells.get("exact_condition_status_note") or "未確認"
        positive=label=="好走実績あり"
        return ('<span class="exact-condition-evidence'+(' exact-condition-positive' if positive else '')+'" title="'+plain(note)+'">'
                '<strong>'+plain(label)+'</strong></span>')
    if key == "current_trend":
        if not item:
            return '<span class="missing-cell">比較材料不足</span>'
        vals=[cells.get(k) for k in ("run_old","run_middle","run_latest")]
        if any(type(v) not in (int,float) for v in vals):
            return '<span class="missing-cell">比較材料不足</span>'
        label=cells.get("current_trend_direction") or item.replace("（未補正）","")
        context=cells.get("current_trend_context")
        note=(context+"・未補正") if context else "未補正"
        return ('<span class="raw-trend" title="条件・クラス差未補正。能力変化や加減点を示すものではありません。">'
                '<span class="raw-trend-label">'+plain(label)+'</span>'
                '<small class="raw-trend-values">'+plain(" → ".join(f"{v:g}" for v in vals))+'</small>'
                '<small class="raw-trend-note">'+plain(note)+'</small></span>')
    if key == "ai_memo":
        return memo_html(horse,cells)
    if key in ("run_old", "run_middle", "run_latest"):
        def present(v):
            return v is not None and str(v).strip() not in ("","未取得","—","―","-","不明")
        star = ' <span class="maximum-match">★</span>' if item is not None and cells.get(key+"_is_maximum") else ''
        parts = ['<b class="metric-number">'+value(item)+star+'</b>'] if present(item) else []
        finish, klass = cells.get(key+"_finish"), cells.get(key+"_class")
        fields = []
        if present(finish):
            fields.append('<span class="run-finish">着順 '+value(finish)+margin_html(cells.get(key+"_margin"),finish)+'</span>')
        if present(klass):
            source = cells.get(key+"_class_source")
            class_title = ' title="'+plain(source)+'"' if source else ''
            fields.append('<span class="run-class"'+class_title+'>クラス '+value(klass)+'</span>')
        relation = cells.get(key+"_relation")
        if present(relation) and present(klass):
            kind = {"上位":"higher","同級":"same","下位":"lower"}.get(relation,"unknown")
            fields.append('<span class="run-class-relation class-relation-'+kind+'" title="今回との番組上の比較。範囲・条件違いは確定的な上下関係ではありません。">'+plain(relation)+'</span>')
        if fields:
            parts.append('<small class="run-finish-class">'+''.join(fields)+'</small>')
        for suffix, cls in (("_condition","run-condition"),("_date","run-date")):
            v = cells.get(key+suffix)
            if present(v):
                parts.append('<small class="'+cls+'">'+value(v)+'</small>')
        clock_html=past_clock_html(cells,key)
        parts.append(clock_html)
        if not clock_html and present(finish) and present(cells.get(key+"_date")):
            parts.append('<small class="run-observed-clock">タイム・上がり未取得</small>')
        note = cells.get(key+"_note")
        if present(note):
            parts.append('<small class="run-short-review" title="競馬新聞の過去走記載">（'+value(note)+'）</small>')
        flag = run_review_flags(cells).get(key)
        if flag:
            parts.append('<small class="run-review-flag" title="'+plain(flag)+'">要因確認</small>')
        return ''.join(parts) or '<span class="run-blank" aria-label="過去走データ未取得" title="過去走データ未取得"></span>'
    if key in ("record_venue", "record_distance", "record_venue_distance", "record_turn"):
        if key == "record_turn" and not item:
            from .career_condition_records import partial_turn
            confirmed = partial_turn(horse)
            if confirmed:
                counts, source = confirmed
                return ('<span class="record-counts turn-partial" title="'+plain(source+'。通算は未確定')+'">'
                        + '-'.join(map(str, counts))+
                        ' <sup class="record-incomplete" aria-label="確認できた出走分のみ">※</sup></span>')
        raw = str(item or "")
        match = re.search(r"(?<![0-9])([0-9]+-[0-9]+-[0-9]+-[0-9]+)(?![0-9])", raw)
        if match:
            if key == "record_turn" and match.group(1) == "0-0-0-0":
                return '<span class="record-counts" title="'+plain(raw)+'">未経験</span>'
            note = '<sup class="record-incomplete" aria-label="一部未確認">※</sup>' if "未確認" in raw else ""
            return '<span class="record-counts" title="'+plain(raw)+'">'+value(match.group(1))+note+'</span>'
        if "確認実績なし" in raw and "未確認" not in raw:
            return '<span class="missing-cell" title="'+plain(raw)+'">―</span>'
        return '<span class="missing-cell" title="'+plain(raw or "未取得")+'">未取得</span>'
    if key in ("nar_body_weight", "jra_body_weight"):
        # Keep all evidence in the title; only abbreviate the repeated scope.
        html = _cell(horse, cells, key)
        if item is None and cells.get('saved_body_weight'):
            html += '<small class="weight-provenance">'+value(cells['saved_body_weight'])+'</small>'
        scope = cells.get(key+"_paired_scope")
        count = cells.get(key+"_paired_count")
        if scope and count is not None:
            full = '<small>'+value(scope)+f'・{count}走</small>'
            compact = "近3走" if scope == "近3走・保存実績" else "取得実績"
            html = html.replace(full, '<small class="weight-provenance" title="'+plain(scope)+'">'+compact+'・'+str(count)+'走</small>')
        return html
    if key == "rest_days":
        html = _cell(horse, cells, key)
        label = cells.get("rest_label")
        days = cells.get(key)
        if days is not None and str(label or "") in (f"{days}日ぶり", f"{days}日"):
            html = html.replace('<small>'+value(days)+'日</small>', '')
        return html
    if key == "class_attention":
        finish = cells.get("run_latest_finish")
        return ('<span class="latest-finish-class"><strong>'+value(finish, "着順未取得")+'</strong>'
                '<small>'+value(item, "クラス未取得")+'</small></span>')
    return _cell(horse, cells, key)


def earlier_condition_rows(horse):
    """Factual extra evidence from dated prior starts, not a model adjustment."""
    from collections.abc import Mapping
    from .candidate_profile import day
    from .condition_fit import _distance_int, _venue_key
    from .recent_condition_facts import surface
    from .race_explorer_columns import _past_class, _past_finish
    from .race_condition_index_display import display_facts
    facts = display_facts(horse)
    current = facts.get("current_condition") or {}
    context = horse.get("race_context") or {}
    target = day(context.get("race_date") or context.get("date"))
    venue = _venue_key(current.get("venue") or "")
    distance = _distance_int(current.get("distance"))
    ground = surface(current.get("surface"))
    if not all((target, venue, distance, ground)):
        return []
    recent = {}
    for run in facts.get("runs") or []:
        if not isinstance(run, Mapping) or run.get("label") not in ("前走","2走前","3走前"):
            continue
        when = day(run.get("date"))
        finish = _past_finish(run.get("finish"))
        if when and when < target and finish and re.fullmatch(r"[1-9][0-9]?着",finish):
            recent[run["label"]] = when
    if len(recent) != 3 or len(set(recent.values())) != 3:
        return []
    if not recent["前走"] > recent["2走前"] > recent["3走前"]:
        return []
    history = facts.get("saved_class_history") or []
    dated = [(day(run.get("date")),run) for run in history if isinstance(run,Mapping)]
    dates = [d for d,_ in dated if d and d < target]
    if len(dates) != len(set(dates)):
        return []
    ordered = sorted(((d,r) for d,r in dated if d and d < target), key=lambda x:x[0], reverse=True)
    # Establish that the history really starts with the same three runs.
    if [d for d,_ in ordered[:3]] != [recent[k] for k in ("前走","2走前","3走前")]:
        return []
    items = []
    for when, run in ordered[3:5]:
        finish = _past_finish(run.get("finish"))
        if when >= recent["3走前"] or finish not in ("1着","2着","3着"):
            continue
        if (_venue_key(run.get("venue") or "") != venue
                or _distance_int(run.get("distance")) != distance
                or surface(run.get("surface")) != ground):
            continue
        klass = _past_class(run, mode=horse.get("mode")) or "クラス未確認"
        items.append((when,finish,klass))
    return items


def _earlier_condition_html(horse):
    items=earlier_condition_rows(horse)
    if not items:
        return ""
    return '<div class="earlier-condition-facts" title="4・5走前の同会場・同距離・同芝ダートの好走実績。通算集計とは別の参考情報。ランク補正なし。"><small>近3走外・同条件</small>'+''.join(
        '<small>'+plain(f"{d.month}/{d.day} {klass} {finish}")+'</small>' for d,finish,klass in items
    )+'</div>'


def _stacked_condition_html(horse, cells):
    from .race_condition_index_display import display_facts
    current = display_facts(horse).get("current_condition") or {}
    venue = str(current.get("venue") or "同会場")
    distance = current.get("distance")
    ground = str(current.get("surface") or "")
    dist = str(distance).removesuffix("m")+"m" if distance else "同距離"
    labels = (venue, ground+dist if distance else dist,
              venue+ground+dist if current.get("venue") and distance else "同会場・同距離")
    keys = ("record_venue","record_distance","record_venue_distance")
    turn = cells.get("condition_turn")
    if turn in ("左", "右"):
        labels += (ground+turn+"回り",)
        keys += ("record_turn",)
    return '<div class="stacked-condition-record">'+''.join(
        '<div class="stacked-condition-line"><span class="stacked-condition-label" title="'+plain(label)+'">'+plain(label)+'</span>'
        +_lineup_cell(horse,cells,key)+'</div>' for key,label in zip(keys,labels))+ _lineup_cell(horse,cells,"exact_condition_status") +_earlier_condition_html(horse)+'</div>'


def horse_number_order(row):
    no = row.get("no")
    return (type(no) is not int or no <= 0, no if type(no) is int and no > 0 else 0)


def rank_default_order(row):
    """Match the browser SABCD comparator; unknown grades/ranks stay last."""
    tier = {"S":0,"A":1,"B":2,"C":3,"D":4}.get(row.get("research_sabcd"),5)
    rank = row.get("independent_ai_rank")
    rank = rank if type(rank) is int and rank > 0 else None
    no = row.get("no")
    no = no if type(no) is int and no > 0 else None
    return (tier, rank is None, rank or 0, no is None, no or 0)


# The research view uses the same rows and controls as the original comparison.
# These slots have alternate read-only content; original filter values remain
# untouched and the alternate headers do not advertise the old column sorts.
_FOUR_SLOTS = {"distance": ("condition", "条件別能力"),
               "course": ("class", "クラス別能力"),
               "average": ("stability", "能力の安定性")}

def _four_trial_data(view,cells):
    axes={str(h.get("no","")):four_ability_facts(h,cells[str(h.get("no",""))]) for h in view}
    # Withdrawals are not peer comparisons.
    valid={no:x for no,x in axes.items() if not cells[no].get("withdrawn")}
    return axes,evaluate_four_trial(valid)

def four_trial_order(no, trials):
    row = trials.get(str(no)) or {}
    grade = {"S":0,"A":1,"B":2,"C":3,"D":4}.get(row.get("grade"),5)
    score = row.get("score")
    return (grade, score is None, -score if score is not None else 0, int(no))

def _four_trial_button(no, trial):
    grade=(trial or {}).get("grade") or "未算出"
    status="暫定 " if (trial or {}).get("status")=="provisional" else ""
    return ('<button type="button" class="four-trial-rank" data-four-rank-open="'+plain(no)
            +'" aria-label="4能力試験ランク '+plain(status+grade)+' の根拠を表示"><b>'
            +plain(status+grade)+'</b><small>根拠 ›</small></button>')

def lineup_html(view, *, projection=None, race_key="", table_only=False, external_banner=False):
    from .axis_panel import panel_html
    from .race_compact_ui import probability_projection, tabs as compact_tabs, tables as compact_tables, race_banner, display_marks, mark_guide_html, basic_reading_note
    from .recent_material_display import guide as recent_material_guide
    from .nar_material_display import KEY as qualitative_key, guide as qualitative_guide
    # Final presentation boundary: preserve the last full-field overlay.
    from .race_condition_index_display import restore_display_indices
    from .race_matchup_display import matrix_html
    if projection is None:
        view = restore_display_indices(view)
        schema, cells = probability_projection(view, *live_projection(view, columns(view), records(view, career=True)))
    else:
        schema, cells = projection
    if any(row.get("withdrawn") for row in cells.values()):
        view = [dict(h, **{WIN_REFERENCE_KEY: None}) if WIN_REFERENCE_KEY in h else h for h in view]
    marks_ready = bool(view) and all(h.get("dashboard_marks_ready") is True for h in view)
    marks_note = (view[0].get("dashboard_marks_note") if view else None) or "印判定前：一括更新で過去走・適性実績を照合してください。"
    marks=(display_marks(view,cells) if marks_ready else
           {str(h["no"]): ("", marks_note, False) for h in view}) if external_banner else None
    if external_banner and marks_ready and not marks:
        marks_note = "印判定保留：全頭のAI評価を確認できません（取消・除外を含む）。"
    from .position_lanes import lanes_html
    from .lineup_four_axes import compare
    field_summary, axis_notes = compare(cells)
    current_labels = {row.get("current_class_label") for row in cells.values()}
    current_label = next(iter(current_labels)) if len(current_labels)==1 else None
    # Consolidate only the visual table; individual source fields and filters remain.
    shown_schema = [dict(spec, label="適性実績（通算）") if spec["key"] == "record_venue_distance" else spec
                    for spec in schema if not spec.get("table_hidden")
                    and spec["key"] not in ("record_venue", "record_distance")]
    widths, mobile_widths = lineup_widths()
    def cell_width(key):
        return f"--cell-width:{widths.get(key, 88)}px;--cell-phone-width:{mobile_widths.get(key, 72)}px"
    # Evaluation columns stay in the DOM and sort/filter schema, but start hidden.
    evaluation_keys = frozenset(('ability', 'evidence_ai_points', 'evidence_formal_rank', 'evidence_base_mix'))
    evaluation_width = sum(widths.get(spec['key'], 88) for spec in shown_schema if spec['key'] in evaluation_keys)
    evaluation_mobile_width = sum(mobile_widths.get(spec['key'], 72) for spec in shown_schema if spec['key'] in evaluation_keys)
    table_width = sum(widths.get(spec['key'], 88) for spec in shown_schema)
    mobile_width = sum(mobile_widths.get(spec['key'], 72) for spec in shown_schema if spec['key'] != 'frame')
    group_widths = "".join(
        f";--comparison-{group}-width:{sum(widths.get(spec['key'], 88) for spec in shown_schema if spec['key'] in fields or spec['key'] in _VIEW_COMMON)}px"
        f";--comparison-{group}-mobile-width:{sum(mobile_widths.get(spec['key'], 72) for spec in shown_schema if spec['key'] != 'frame' and (spec['key'] in fields or spec['key'] in _VIEW_COMMON))}px"
        for group, fields in _VIEW_FIELDS.items())
    # Compact view is presentation only; keep all columns and their sort/filter data.
    from .lineup_mark_display import lineup_mark_status
    forecast_status = lineup_mark_status(view, cells)
    has_forecast = forecast_status is not None
    from .unified_ai_score import active
    score_mode = active(view)
    default_sort = "no"
    axis_notice = ('<p class="unified-axis-notice" role="status" style="font-size:16px;font-weight:800;padding:8px 0">◎ 本命不在 — 軸信頼性の条件未達（取消を含む）</p>' if forecast_status == "no_axis" else
                   '<p class="unified-axis-notice" role="status">統一印未算出 — 本命不在とは区別します。</p>' if forecast_status == "unavailable" else '')
    if score_mode:
        axis_notice = ""
        gauge_html = {no: ('<small class="horse-status">取消・除外</small>' if row.get("withdrawn") else "")
                      for no, row in cells.items()}
        gauge_legend = '<p class="horse-gauge-legend">AI評価順の並び替えは利用できます。馬名下のAI順位表示を省略しています。</p>'
    elif has_forecast:
        gauge_html = {no: "" for no in cells}
        forecast_ready = forecast_status in ("axis", "no_axis")
        if forecast_ready:
            axis = forecast_status == "axis"
            gauge_legend = '<p class="horse-gauge-legend">統一予想印：◎ 本命 ／ ○ 対抗 ／ ▲ 単穴 ／ △ 連下 ／ ☆ 注目'+('' if axis else ' ｜ ◎なし（軸信頼性条件未達）')+'</p>'
        else:
            gauge_legend = '<p class="horse-gauge-legend">統一予想印：保存モデル入力不足・照合不一致のため未算出</p>'
    else:
        gauge_source, gauge_html = ability_gauges(cells)
        gauge_legend = '<p class="horse-gauge-legend">馬名下のゲージ：<strong>'+plain(gauge_source)+'</strong>（全頭共通尺度・確率ではありません）</p>'
    basic_keys = frozenset(("user", "frame", "no", "name", "odds", "jockey", "style", "corner", "run_latest", "record_venue_distance"))
    basic_width = sum(widths.get(spec['key'], 88) for spec in shown_schema if spec['key'] in basic_keys)
    basic_mobile_width = sum(mobile_widths.get(spec['key'], 72) for spec in shown_schema if spec['key'] in basic_keys and spec['key'] != 'frame')
    # Never require the JRA-only notice module for a regional field.
    central_note = ""
    if external_banner and view and view[0].get("mode") == "jra":
        central_note = '<p class="help">中央E方式の評価順は従来通り。注目✓は序列を示しません。</p>'
    elif view and view[0].get("mode") == "jra":
        try:
            from .runner_strengths import notice
            central_note = notice(view)
        except (ImportError, AttributeError, KeyError, TypeError, ValueError):
            central_note = '<p class="help">中央の本命候補の案内を表示できません。</p>'
    headers = []
    for spec in shown_schema:
        key, label = spec['key'], spec['label']
        cls = 'col-'+key+(' col-number' if key == 'no' else '')+(' column-section-start' if key in _SECTION_STARTS else '')
        if key == "record_venue_distance":
            headers.append('<th scope="col" class="'+cls+'" data-column="'+key+'" data-view-group="fit" style="'+cell_width(key)+'" aria-sort="none"><button type="button" class="column-sort" data-column-sort="'+key+'" aria-label="同場同距離実績で並び替え"><span class="column-label">'+plain(label)+'</span></button><button type="button" class="column-filter" data-column-filter="'+key+'" aria-label="同場同距離実績で絞り込む" title="同場同距離で絞り込む。他の2条件は列で絞り込むから指定"></button></th>')
            continue
        alternate = ""
        headers.append('<th scope="col" class="'+cls+'" data-column="'+key+'" data-view-group="'+_view_groups(key)+'" style="'+cell_width(key)+'" aria-sort="none">'+alternate+'<button type="button" class="column-sort" data-column-sort="'+key+'" aria-label="'+plain(label)+'で並び替え"><span class="column-label">'+plain(label)+'</span></button><button type="button" class="column-filter" data-column-filter="'+key+'" aria-label="'+plain(label)+'で絞り込む" title="'+plain(label)+'で絞り込む"></button></th>')
    rows = []
    def initial_order(h):
        return horse_number_order(cells[str(h.get("no", ""))])
    for horse in sorted(view, key=initial_order):
        no = str(horse.get('no', ''))
        row = dict(cells[no], _ability_gauge_html=gauge_html[no])
        content = []
        for spec in shown_schema:
            key = spec['key']
            cls = 'col-'+key+(' col-number' if key == 'no' else '')+(' column-section-start' if key in _SECTION_STARTS else '')
            # Color the entire read-only grade cell, not the horse/ability row.
            tooltip = str(('今回馬体重：' + str(row.get(key)) + 'kg｜前走比：'
                             + str(row.get(key+'_change') if row.get(key+'_change') is not None else row.get(key+'_change_label') or '-')
                             + '｜連対時：' + (str(row.get(key+'_min')) + '〜' + str(row.get(key+'_max')) + 'kg'
                                if row.get(key+'_min') is not None and row.get(key+'_max') is not None else '-') + '｜'
                             + ('発走前観測' if row.get(key+'_prestart') else '発走前未確認・検証除外'))
                             if key in ('nar_body_weight', 'jra_body_weight') and row.get(key) is not None
                             else (row.get('nar_hybrid_reason') or '今回評価の計算材料が未取得') if key == 'nar_hybrid_score' else (row.get('class_attention_reason') or 'クラスの比較根拠未取得') if key == 'class_attention' else ('新SABCD（未校正）・馬別詳細で根拠を確認' if row.get(key) else '新SABCD未取得') if key == 'research_sabcd' else (row.get(key) if row.get(key) is not None else '未取得'))
            if key == 'maximum':
                tooltip = str((horse.get('condition_index_display') or {}).get('status') or tooltip)
            cue, reason = ("", "") if key == "ability" else highlight(horse,row,key)
            if key == "record_venue_distance" and cue:
                reason = "確認済み同場同距離・通算3着内あり"
            if cue:
                cls += " "+cue
                tooltip += "｜"+reason
            body = _stacked_condition_html(horse,row) if key == 'record_venue_distance' else _lineup_cell(horse,row,key)
            if key == "ability":
                body += axis_notes.get(no, "")
            content.append('<td class="'+cls+'" data-label="'+plain(spec['label'])+'" data-view-group="'+_view_groups(key)+'" style="'+cell_width(key)+'" title="'+plain(tooltip)+'">'+body+'</td>')
        rows.append('<tr data-row="'+plain(no)+'" data-horse="'+plain(no)+'">'+''.join(content)+'</tr>')
    class_help = '<p class="help">「前走クラス」は前走欄と同じ確認済み着順・クラス・組区分を表示します。レース名は表示せず、未確認は未取得のままです。従来の注目根拠は馬別詳細で確認できます。評価は変更しません。</p>'
    sabcd_help = (
        '<p class="help">新SABCDのみ表示。発走前の独立AIモデル値を全頭で整合し、中央・地方別の境界で分類します。'
        '未校正で実測確率ではありません。未取得は旧評価で代用しません。ランクを押すと評価根拠を確認できます。同ランク内は独立AI順位順（未取得は馬番順）。近走推移・条件実績・クラスは参考表示であり、追加補正は未採用。正式順位・純能力・印は不変。</p>'
    )
    retro_note = ('<p class="help">※保存済みの研究評価には後日算出が含まれます。当時の発走前予想ではありません。</p>'
                  if any(
                      ((h.get('unified_sabcd') or {}).get('retro') is True
                       if h.get('independent_ai_sabcd')
                       else (h.get('research_sabcd_weight_class') or {}).get('retro') is True)
                      for h in view)
                  else '')
    nar_help = ('<p class="help">研究用の「今回評価」は横一覧から非表示にしました。'
                '馬名の詳細で根拠を確認できます。印・正式順位・純能力は変更しません。</p>'
                if view and view[0].get("mode") == "nar" else '')
    return ('<section class="lineup-workspace" id="lineup-workspace" data-compact-view="true"'+(' data-streamlined="true"' if external_banner else '')+'>'+('' if external_banner else race_banner(view,race_key))+'<div class="explorer-section-heading"><div><span class="eyebrow">COMPARE ALL RUNNERS</span><h2>全頭比較 ― 項目別実績</h2></div><span class="count">全'+str(len(view))+'頭</span></div>'
            '<p class="comparison-release">画面バージョン '+COMPARISON_UI_RELEASE+'　｜　今回クラス：<strong>'+plain(current_label or "未確認")+'</strong></p>'
             +(('<p class="help dashboard-marks-status" role="status">'+plain(marks_note)+'</p>') if external_banner else '')
             +('' if score_mode else retro_note)+axis_notice+
            '<div class="lineup-control-panel"><div class="lineup-toolbar"><label>表示 <select id="lineup-filter"><option value="all">全頭表示</option><option value="selected">自分の✓だけ表示</option>'+('<option value="pickup">注目馬のみ</option>' if external_banner and not table_only else '')+'</select></label>'
            '<label>並び順 <select id="lineup-sort">'+_options(schema, default_sort)+'</select></label>'
            '<label>方向 <select id="lineup-direction"><option value="asc" selected>昇順</option><option value="desc">降順</option></select></label>'
            '<label class="lineup-evaluation-toggle"><input type="checkbox" id="lineup-evaluation-visible">追加の参考指数を表示</label>'
            '<button type="button" id="clear-user-selection">選択クリア</button><span id="selection-count" role="status" aria-live="polite">自分の✓ 0頭</span></div>'
            '<fieldset class="lineup-view-tabs"><legend>比較項目</legend>'
            +compact_tabs(view, table_only, streamlined=external_banner)+
            ('' if external_banner else (
            '<details class="compact-legacy-tabs"><summary>従来の詳細比較</summary>'
            '<label><input type="radio" name="lineup-view" id="lineup-view-all" value="all"><span>全項目</span></label>'
            '<label><input type="radio" name="lineup-view" id="lineup-view-summary" value="summary"><span>基本・最終評価</span></label>'
            '<label><input type="radio" name="lineup-view" id="lineup-view-power" value="power"><span>純能力</span></label>'
            '<label><input type="radio" name="lineup-view" id="lineup-view-fit" value="fit"><span>適性・騎手</span></label>'
            '<label><input type="radio" name="lineup-view" id="lineup-view-course" value="course"><span>コース</span></label>'
            '<label><input type="radio" name="lineup-view" id="lineup-view-distance" value="distance"><span>距離</span></label>'
            + ('<label><input type="radio" name="lineup-view" id="lineup-view-training" value="training"><span>調教</span></label>' if view and view[0].get("mode") == "jra" else '') +
            '<label><input type="radio" name="lineup-view" id="lineup-view-recent" value="recent"><span>状態・近走</span></label>'
            '<label><input type="radio" name="lineup-view" id="lineup-view-position" value="position"><span>4角・展開</span></label><label><input type="radio" name="lineup-view" id="lineup-view-matchup" value="matchup"><span>対戦表</span></label></details>'))+
            ('' if table_only else '<button type="button" id="axis-launch" aria-controls="axis-panel" aria-expanded="false">'+('注目馬ピックアップ' if external_banner else '注目馬・4軸比較')+' ▾</button>')+'</fieldset>'
            '</div>'
            +('' if table_only else panel_html(view, cells, race_key, streamlined=external_banner))+
            (mark_guide_html(check=bool(view and all(h.get("mode")=="jra" for h in view)),nar_check=bool(view and all(h.get("mode")=="nar" for h in view))) if marks is not None else '')+
            '<details class="lineup-explanation"><summary>比較の見方・赤色警告の条件</summary>'
            '<div class="axis-guide">'+plain(field_summary)+'<br>純能力欄の全頭中央値は、この馬を含む出走馬の真ん中の点数です。右の＋／−は、その基準からの点差です。<br>近5走の勝利と、それより上のクラスでの2・3着を表示。勝利がなければ2・3着を表示。「勝ちクラス最上位」は勝ち鞍を比較できる2頭以上の中で単独最上位。<br>緑の「★同条件」は同じ競馬場・距離の指数順位です。指数が分かる馬が4頭以上いるときに上位3位まで表示します。赤は確認事項（馬体重は確認できる連対時の範囲から10kgを超えて外れた場合。連対実績1走・不明な範囲・当日未取得は警告なし）。灰色は未確認。AI評価は変わりません。</div>'
            '</details>'

            +('' if table_only else lanes_html(view, cells))+
            '<details class="column-filters" id="lineup-filters" data-persist-panel><summary>列で絞り込む <span id="filter-count">条件なし</span></summary><div class="column-filter-editor">'
            '<label>対象列 <select id="filter-column">'+_options(schema)+'</select></label>'
            '<label>取得状況 <select id="filter-presence"><option value="all">すべて</option><option value="known">取得済み</option><option value="missing">未取得のみ</option></select></label>'
            '<div id="filter-number-fields"><label>下限 <input id="filter-min" type="number" step="any" inputmode="decimal"></label><label>上限 <input id="filter-max" type="number" step="any" inputmode="decimal"></label></div>'
            '<label id="filter-text-fields">含む文字・開催条件 <input id="filter-text" type="search"></label>'
            '<label id="filter-choice-field">値 <select id="filter-choice"></select></label>'
            '<button type="button" id="add-column-filter">この条件を適用</button><button type="button" id="clear-column-filters">絞り込み全解除</button></div><p id="column-filter-error" role="status" aria-live="polite"></p>'
            '<p class="help">複数の列を組み合わせられます。間隔は日数、過去走は指数範囲と開催条件で指定できます。未取得は並び順にかかわらず末尾です。</p></details>'
            '<div id="active-column-filters" aria-label="適用中の絞り込み"></div>'
            '<details class="lineup-explanation"><summary>実績・勝率・並び順の説明</summary>'
            '<p class="lineup-record-legend">実績：1着－2着－3着－着外（開催日前までの通算）　0-0-0-0＝該当なし／未取得＝未確認。左・右回りの数値に付く「※」は確認できた出走分のみを示します。<br><span class="display-focus-legend">青＝注目実績　赤＝警告・注意　灰青＝条件確認　性齢色＝年齢識別（加点なし）</span></p>'
            +gauge_legend+win_legend(view)+'</details>'+review_html(view, basis="unified")
            +central_note+
            '<p id="lineup-empty" class="no-data" hidden>条件に合う馬がいません。絞り込みを解除するか、全頭表示に切り替えてください。</p>'
            +compact_tables(view,cells,table_only=table_only,marks=marks)+
            '<div class="table-scroll explorer-table-scroll" tabindex="0" aria-label="全頭比較・縦横スクロール"><table class="explorer-table" style="--comparison-width:'+str(table_width)+'px;--comparison-mobile-width:'+str(mobile_width)+'px;--evaluation-width:'+str(evaluation_width)+'px;--evaluation-mobile-width:'+str(evaluation_mobile_width)+'px'+group_widths+';--basic-width:'+str(basic_width)+'px;--basic-mobile-width:'+str(basic_mobile_width)+'px"><thead><tr>'+''.join(headers)+'</tr></thead><tbody>'+''.join(rows)+'</tbody></table></div>'
            +('' if table_only else matrix_html(view, cells=cells, marks=marks))+
            '<details class="lineup-reading-guide"><summary>表示の見方・データの注意事項</summary>'
            '<p class="help compact-basic-reading-note">'+plain(basic_reading_note(bool(view and view[0].get('mode')=='jra'),marked=marks is not None))+'</p>'
            +('<p class="help compact-qual-reading-note">'+plain(qualitative_guide())+'</p>' if view and all(h.get('mode')=='nar' for h in view) and any(qualitative_key in h for h in view) else '')
            +('<p class="help compact-material-reading-note">'+plain(recent_material_guide())+'</p>' if marks is not None else '')
            +'<p class="help">自分の✓は何頭でも選べます。予測・保存・買い目には反映しません。列見出しで並び替え、馬名から詳細を開けます。</p>'
            +('' if score_mode else nar_help)+class_help+
            '<p class="help">初期表示は馬番の昇順・基本タブです。馬名から詳細を確認できます。並び順は購入順ではありません。独立AIの馬券内参考値は未校正で、実測確率ではありません。近走再確認は純能力6位以下・前走3着以内かつ別の好材料が確認された馬の参考表示です。既存評価・印への加点なし。末脚・先行粘りの並び替えは実績回数順、同回数なら確認走数の多い馬を先に表示します。未取得は常に末尾です。</p>'
            '<p class="help">脚質の4マスは保存済みの逃・先・差・追。下段の「序盤 / 4角」はそれぞれ発走前の想定位置で、脚質からの推測や実際の通過順位ではありません。単勝・複勝は同じ欄に上下表示します。同場同距離指数は一覧から外しましたが、詳細・研究タブには保持しています。</p>'
            '<p class="help">騎手変更は騎手欄に集約しています（絞り込みでも確認可能）。適性実績は上から同会場・同馬場同距離・同会場同馬場同距離・同馬場同回り（左右回りのあるコースのみ）。各条件は開催日前までの通算1着－2着－3着－着外。中央はJRA出走分の通算と明記し、地方・海外分を含む完全な通算とは区別します。一括更新で取得し、確認できない数は未取得と表示します。個別の絞り込みは維持しています。未確認・未取得は未経験と区別します。独立AI・基本複合の参考値は未校正です。基本複合は比較専用の固定再学習値（2026/12/10まで）。過去開催・入力不足は未取得。</p>'
            '<p class="help">下段は各指数の順位です。上位3位の記号は各指数の順位表示で、総合評価や印ではありません。過去走は3走前 → 2走前 → 前走。★は保存された最高指数との一致です。</p></details></section>')


def _accordion(panel_id, title, description, body):
    return '<details class="overview-accordion" id="'+panel_id+'" data-persist-panel><summary><span class="overview-title">'+title+'</span><span class="overview-description">'+description+'</span></summary><div class="overview-body">'+body+'</div></details>'


def compact_horse_note(horse, cells):
    # No full card calculation. Retain JRA stable evidence and a small rank explanation.
    facts = horse.get("explorer_facts") or {}
    parts = ['<section class="compact-stable-note"><strong>'+plain(horse.get("no"))+' '+plain(horse.get("name"))+'</strong>']
    if horse.get("mode") == "jra":
        parts.append('<p>厩舎評価：<b>'+value(horse.get("stable") or "未取得")+'</b></p>')
        parts.append('<p>厩舎コメント原文：'+value(facts.get("stable_comment_raw") or "未取得")+'</p>')
        if facts.get("stable_comment_source"):
            parts.append('<p>出典：'+value(facts["stable_comment_source"])+'</p>')
    if cells.get("current_form_review_reason"):
        parts.append('<p>'+value(cells["current_form_review_reason"])+'</p>')
    parts.append('<p>追加の研究資料・保存根拠</p></section>')
    return ''.join(parts)


def document(view, race_key='', paper_decision=None, portable=None, postrace=None, practice=None, *, compact=False, table_only=False, external_banner=False):
    from .postrace_review_ui import review_html
    from .game_race_ui import ASSETS, comparison_data, comparison_html, odds_status
    from .race_condition_index_display import restore_display_indices
    view = restore_display_indices(view)
    context = view[0].get('race_context', {}) if view else {}
    from .unified_ai_score import active
    score_mode = active(view)
    from .race_compact_ui import probability_projection, detail as compact_detail, display_marks
    schema, cells = probability_projection(view, *live_projection(view, columns(view), records(view, career=True)))
    horses = []
    for horse in view:
        sort = dict(horse.get('sort_values') or {})
        if score_mode:
            sort.pop('score',None)
            sort.pop('final_score',None)
        else:
            sort['score'] = sort['final_score'] = formal_score(horse)
        horses.append(dict(no=horse['no'], rank=None if score_mode else cells[str(horse['no'])]['rank'], sort=sort, values=cells[str(horse['no'])]))
    payload = dict(experience='race-comparison', active_model='A', race_key=race_key, columns=schema, horses=horses, practice=practice,
                   names=[str(h['no'])+' '+str(h['name']) for h in view], cards=[""] * len(view) if table_only else [(compact_horse_note(h, cells[str(h['no'])]) + horse_evidence_html(cells[str(h['no'])], score_only=score_mode) if compact else detail_html(h)) for h in view],
                   tabs=[] if table_only else comparison_data(view, view[0].get('mode', 'jra') if view else 'jra', race_key, portable))
    original_nar_marks=(display_marks(view,cells) if external_banner and view
                        and all(h.get('mode')=='nar' and h.get('dashboard_marks_ready') is True for h in view) else {})
    payload['compact_cards'] = [compact_detail(h, cells[str(h['no'])], streamlined=external_banner,
                                              original_mark=original_nar_marks.get(str(h['no']))) for h in view]
    # Convert scalar values restored from numeric data frames, without
    # stringifying arbitrary objects or leaking their representations.
    def scalar(value):
        if type(value).__module__.split(".")[0] == "numpy" and getattr(value, "ndim", None) == 0:
            return value.item()
        raise TypeError("unsupported comparison value")
    data = json.dumps(payload, ensure_ascii=False, default=scalar).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    css = ''.join((ASSETS/name).read_text(encoding='utf-8') for name in ('race.css', 'race_cards.css', 'race_comparison.css', 'race_development.css', 'axis_panel.css', 'race_compact.css'))
    script = '\n'.join((ASSETS/name).read_text(encoding='utf-8') for name in ('race_comparison.js', 'race.js', 'race_development.js', 'axis_panel.js'))
    return ('<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>'+css+'</style><body class="race-explorer"><main>'
            +('<p class="help">一部の追加資料を省略しました。馬一覧を再表示で再試行できます。</p>' if table_only else '')
            +odds_status(view)+('' if score_mode else '<details class="compact-course-research"><summary>コース研究（参考）</summary>'+course_html(view, cells)+'</details>')+lineup_html(view, race_key=race_key, projection=(schema,cells), table_only=table_only, external_banner=external_banner)
            +('' if table_only else '<details class="basic-detail-panel" id="additional-evidence"><summary>追加の実績・展開資料（参考）</summary>'
            +class_margin_html(view,cells)+evidence_tabs(view,cells)+board_html(view, race_info=context, race_key=race_key)+'</details>'
            +(review_html(view, postrace) if postrace else '')
            +'<details class="detail-analysis" id="detail-analysis" data-persist-panel><summary>詳細分析・研究機能 <span>独立指標10項目</span></summary>'+comparison_html(view, view[0].get('mode', 'jra') if view else 'jra')+'</details>')
            +'<section id="selected-section" hidden><div id="selected-card"></div></section><p id="selection-status" class="sr-only" role="status" aria-live="polite"></p>'
            +'<noscript>比較する馬の選択や詳細表示にはJavaScriptを有効にしてください。</noscript></main><script type="application/json" id="race-data">'+data+'</script><script>'+script+'</script></body></html>')
