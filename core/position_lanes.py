"""Field-wide pre-race positions and indicator leaders. No result inputs."""
from html import escape
from .lineup_four_axes import numeric


def active_field(view, cells):
    field = []
    for horse in view:
        row = cells[str(horse['no'])]
        if row.get('withdrawn') or horse.get('withdrawn') is True:
            continue
        if type(row.get('no')) is not int:
            continue
        row = dict(row, third_rank=horse.get('third_rank'))
        if row.get('current_trend') and all(numeric(row.get(k)) for k in ('run_latest','run_middle')):
            row['gain'] = row['run_latest'] - row['run_middle']
        field.append(row)
    return field


def indicator_leaders(field):
    for key,label in [('ability','純能力'),('gain','前走指数の上昇幅'),('jockey_place_rate','騎手複勝率'),
                      ('distance','距離指数'),('course','コース指数'),('star','同場同距離指数')]:
        valid = [r for r in field if numeric(r.get(key))]
        if key == 'gain':
            valid = [r for r in valid if r[key]>0]
        if key == 'jockey_place_rate':
            valid = [r for r in valid if numeric(r.get('jockey_sample_size')) and r['jockey_sample_size']>0]
        valid.sort(key=lambda r:(-r[key],r['no']))
        yield key, label, valid[:3]


def leader_positions(view, cells):
    positions = {}
    for key, _, leaders in indicator_leaders(active_field(view, cells)):
        for i, row in enumerate(leaders, 1):
            positions.setdefault(str(row['no']), {})[key] = i
    return positions


def lanes_html(view, cells):
    field = active_field(view, cells)
    if not field:
        return ''

    def chip(row, detail):
        no = row['no']
        name = escape(str(row.get('name') or '馬名未取得'))
        frame = row.get('frame')
        frame = frame if type(frame) is int and 1 <= frame <= 8 else 0
        return (f'<button type="button" data-flow-no="{no}" aria-pressed="false" title="{name}">'
                f'<b class="flow-f{frame}">{no}</b><span>{name}</span><small>{escape(detail)}</small></button>')

    stages = [('start_rank','スタート後'),('third_rank','3コーナー'),('corner','4コーナー')]
    html = ['<section class="flow-panel" aria-label="全出走馬の想定隊列">'
            '<div class="flow-head"><strong>想定隊列</strong><span>全出走馬・馬番を押すと各地点と上位一覧で強調</span></div>'
            '<div class="flow-switch">']
    for i,(_,label) in enumerate(stages):
        html.append(f'<label><input type="radio" name="flow-stage" value="{i}"'+
                    (' checked' if not i else '')+f'><span>{label}</span></label>')
    html.append('</div><div class="flow-layout"><div class="flow-stages">')
    for i,(key,label) in enumerate(stages):
        def position(row):
            v = row.get(key)
            return int(v) if numeric(v) and 1 <= v <= len(view) and int(v)==v else None
        ordered = sorted(field,key=lambda r:(position(r) or len(view)+1,r['no']))
        known = sum(position(r) is not None for r in field)
        html.append(f'<div class="flow-step flow-s{i}"><h4>{label} <small>{known}/{len(field)}頭</small></h4>')
        for r in ordered:
            pos = position(r)
            html.append(chip(r, f'{pos}番手' if pos else '未取得'))
        html.append('</div>')
    html.append('</div><div class="flow-top"><strong>項目別 上位3頭</strong>')
    for key,label,valid in indicator_leaders(field):
        html.append(f'<div class="flow-stat"><h4>{label}</h4>')
        for r in valid:
            detail = f"{r[key]:g}"
            if key == 'jockey_place_rate':
                detail += f"%（{r['jockey_sample_size']}走）"
            elif key == 'gain':
                detail = '+'+detail
            html.append(chip(r, detail))
        if not valid:
            html.append('<small>該当データなし</small>')
        html.append('</div>')
    html.append('</div></div><div class="flow-foot">保存された想定番手を表示。逃げ候補の数だけで有利・不利は判定しません。'
                '上昇幅は日付・着順が揃った近3走のうち前走指数−2走前指数（条件未補正、プラスのみ）。同値は馬番順。'
                '上位一覧・隊列は下の表の絞り込みにかかわらず全出走馬が対象です。</div></section>')
    return ''.join(html)
