"""Experimental, read-only model audit. No score, rank, or archive writes."""
from collections.abc import Mapping
from datetime import date
from html import escape
import math

def _map(x):
    return x if isinstance(x, Mapping) else {}

def _num(x):
    if isinstance(x, bool):
        return None
    try:
        n = float(x)
        return n if math.isfinite(n) else None
    except (TypeError, ValueError, OverflowError):
        return None

def _fmt(x):
    n = _num(x)
    return '未取得' if n is None else f'{n:.1f}'

def _date(x):
    try:
        return date.fromisoformat(str(x)[:10])
    except (ValueError, TypeError):
        return None

def verified_place_audit(prediction, inputs, source):
    """Reproduce saved place scores with exact artifact/input hashes, or abstain."""
    if not inputs or set(inputs) != set(source):
        return {}
    try:
        from .independent_ai import artifact, digest, features, matrix, probabilities, LABELS
        bundle = artifact()
        packet = prediction.get('input')
        if (prediction.get('model_hash') != digest(bundle)
                or prediction.get('input_hash') != digest(packet)
                or packet.get('mode') != prediction.get('mode')):
            return {}
        mode = prediction.get('mode')
        if mode not in ('jra', 'nar'):
            return {}
        keys = sorted(inputs, key=int)
        if any(inputs[k].get('known_withdrawn') for k in keys):
            return {}
        rows = features([dict(inputs[k], mode=mode) for k in keys])
        model = bundle['models'][mode]['place']
        fields = model['fields']
        prob = probabilities(rows, model)
        if any(abs(float(p)-source[k][1]) > 1e-6 for k, p in zip(keys, prob)):
            return {}
        mx = matrix(rows, model)
        out = {}
        for i, k in enumerate(keys):
            observed, missing, contributions = [], [], []
            for j, field in enumerate(fields):
                label = LABELS[field]
                if _num(rows[i].get(field)) is None:
                    missing.append(label)
                else:
                    observed.append(label)
                # Include the missing indicator, but don't present imputation as an observation.
                amount = float(mx[i,j]*model['weights'][j] + mx[i,j+len(fields)]*model['weights'][j+len(fields)])
                contributions.append((label, amount, label in missing))
            out[k] = dict(observed=observed, missing=missing, contributions=contributions)
        return out
    except (KeyError, TypeError, ValueError, ArithmeticError, ImportError, OSError):
        return {}

def _history(horse):
    facts = _map(horse.get('explorer_facts'))
    ctx = _map(horse.get('race_context'))
    current = _date(ctx.get('race_date') or ctx.get('date'))
    if current is None:
        return [None]*3
    runs = {}
    for r in facts.get('runs') or ():
        if not isinstance(r, Mapping):
            continue
        when = _date(r.get('date'))
        if when and when < current:
            runs[r.get('label')] = _num(r.get('time_index'))
    return [runs.get(k) for k in ('3走前','2走前','前走')]

def _trend_html(horse):
    vals = _history(horse)
    known = [v for v in vals if v is not None]
    if not known:
        return '<p>近3走指数：日付付きの指数未取得</p>'
    lo, hi = min(known), max(known)
    # Normalize before subtraction; avoid division by zero and extreme values.
    extent = max(1., abs(lo), abs(hi))
    spread = hi/extent-lo/extent
    ys = [None if v is None else 40 if not spread else 64-48*((v/extent-lo/extent)/spread) for v in vals]
    coords = [28,120,212]
    svg = ['<svg role="img" aria-label="近3走指数推移" viewBox="0 0 240 82" style="width:100%;max-width:300px;height:auto;color:inherit">']
    for i in range(2):
        if ys[i] is not None and ys[i+1] is not None:
            svg.append(f'<line x1="{coords[i]}" y1="{ys[i]:.1f}" x2="{coords[i+1]}" y2="{ys[i+1]:.1f}" stroke="currentColor" stroke-width="2"/>')
    for x,y,v in zip(coords,ys,vals):
        if y is not None:
            svg.append(f'<circle cx="{x}" cy="{y:.1f}" r="3.5" fill="currentColor"/>')
        svg.append(f'<text x="{x}" y="77" font-size="10" text-anchor="middle" fill="currentColor">{escape(_fmt(v))}</text>')
    svg.append('</svg>')
    return ''.join(svg)+'<p>3走前 '+_fmt(vals[0])+' ／ 2走前 '+_fmt(vals[1])+' ／ 前走 '+_fmt(vals[2])+'。欠損は線で結びません。各馬内の尺度です。</p>'

def horse_html(horse):
    """Only a collapsed horse-detail audit, never a headline grade."""
    if horse.get('mode') not in ('jra','nar'):
        return ''
    audit = _map(horse.get('experimental_place_audit'))
    independent = _map(horse.get('independent_ai_sabcd'))
    ability_rank = _num(horse.get('ability_rank'))
    rank = _num(independent.get('rank'))
    body = ['<details class="detail-input-quality" data-experimental="horse-audit"><summary>試験表示：評価根拠・入力品質・指数推移</summary>']
    body.append('<h4>入力データの充足状況（信頼度の参考）</h4>')
    if audit:
        observed, missing = audit.get('observed', []), audit.get('missing', [])
        body.append(f'<p>確認済みモデル特徴量 {len(observed)}/{len(observed)+len(missing)}。欠損：'+escape('・'.join(missing) or 'なし')+'。</p>')
    else:
        body.append('<p>保存モデルと入力の一致を検証できないため判定保留。</p>')
    body.append('<p>充足状況は予測の的中率・信頼確率ではありません。</p><h4>純能力と独立AI評価の差</h4>')
    if ability_rank is not None and rank is not None:
        body.append(f'<p>保存純能力順位 {ability_rank:g}位 ／ 独立AI参考順位 {rank:g}位（順位差 {rank-ability_rank:+g}）。</p>')
    else:
        body.append('<p>順位差：判定不可</p>')
    if audit:
        body.append('<p>保存3着内モデルの標準化後の寄与（対数オッズ尺度・順位変動の因果ではありません）：</p><ul>')
        for label, amount, missing in sorted(audit.get('contributions', []), key=lambda x:-abs(x[1])):
            body.append(f'<li>{escape(label)}：{amount:+.3f}'+('（欠損補完）' if missing else '')+'</li>')
        body.append('</ul>')
    else:
        body.append('<p>項目別寄与：保存モデルを再現できないため表示しません。</p>')
    body.append('<h4>近3走の指数推移</h4>'+_trend_html(horse))
    body.append('<h4>★指数の取得・代替状況</h4>')
    from .race_condition_index_display import condition_cell
    overlay = _map(horse.get('condition_index_display'))
    saved = _num(_map(horse.get('star')).get('value'))
    display = _num(condition_cell(horse, 'star').get('value'))
    if saved is not None:
        body.append('<p>保存同場同距離指数：'+_fmt(saved)+'。実績表示と計算値が同一かは入力記録をご確認ください。</p>')
    elif display is not None or overlay.get('maximum_source') == 'dated_saved_same_course_runs':
        body.append('<p>過去走から表示用に復元：'+_fmt(display if display is not None else overlay.get('maximum'))+'。保存予測の再計算はしていません。</p>')
    else:
        rule = ('JRAの新規計算は個別近3走平均、未取得なら全頭平均。' if horse.get('mode') == 'jra'
                else '地方の新規計算は同場の指数付き実績2走以上かつ指数付き他場実績なしの場合に個別平均、それ以外は全頭平均。')
        body.append('<p>同場同距離指数は未取得。'+rule+'保存時に使用した代替値は未確認です。</p>')
    body.append('<p>試験表示のみ。純能力・SABCD・正式順位を変更しません。</p></details>')
    return ''.join(body)

def race_html(view, context):
    """Descriptive dispersion only, with no categorical betting signal."""
    horses = list(view or ())
    if not horses:
        return '<p>出走馬情報未取得。</p>'
    modes = {h.get('mode') for h in horses}
    if len(modes) != 1 or not modes <= {'jra','nar'}:
        return '<p>競走区分を確認できないため判定保留。</p>'
    from .race_explorer_visuals import _pace, pace_display_html
    mode = next(iter(modes))
    pace = _pace(horses, context) if mode == "jra" else ""
    messages = {
        'H':'速い流れを想定。前方の消耗もあり得ます。4角想定だけでは判断できません。',
        'M':'平均的な流れの想定。位置取りの予測には誤差があります。',
        'S':'遅い流れを想定。後方馬の仕掛けや進路は未確定です。'
    }
    values = sorted((v for h in horses if (v := _num(h.get('ability'))) is not None), reverse=True)
    body = ['<section data-experimental="race-audit"><h3>ペース別の展開注意</h3><p>'+escape(pace or ('信頼性未検証' if mode == 'nar' else '未取得・不一致'))+'：'+escape(messages.get(pace,'展開の判断は保留します。'))+'</p>']
    if mode == 'nar':
        body.append(pace_display_html(horses, context))
        body.append('<p>地方：競馬場・距離・同場実績が異なるため、JRAと同じ位置評価を当てはめません。</p>')
    else:
        body.append('<p>JRA：ペースそのものは独立AIの直接入力ではありません。年齢・馬場・距離による違いも未確定です。</p>')
    body.append(f'<h3>純能力の拮抗度（指数差）</h3><p>指数取得 {len(values)}/{len(horses)}頭。</p>')
    if len(values) == len(horses) and len(values) >= 2:
        body.append('<p>1位－2位：'+_fmt(values[0]-values[1])+'点。')
        if len(values) >= 5:
            body.append('1位－5位：'+_fmt(values[0]-values[4])+'点。')
        body.append(' 全頭の最大－最小：'+_fmt(values[0]-values[-1])+'点。</p>')
    else:
        body.append('<p>全頭の比較に必要な指数が不足しています。指数差の判定は保留。</p>')
    body.append('<p>小さい差は指数が近いことのみを示します。混戦・勝率の確定基準は未検証。試験表示であり評価を変更しません。</p></section>')
    return ''.join(body)
