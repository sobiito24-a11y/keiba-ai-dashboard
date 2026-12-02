"""Read-only, dated research evidence. Never used by scoring or ranking."""
def validation_reference_html(mode):
    if mode not in ('jra', 'nar'):
        return ''
    current, simple, races, horses, days = (
        ('0.147920', '0.148448', 61, 877, 2) if mode == 'jra'
        else ('0.158156', '0.158184', 184, 2005, 6)
    )
    body = [
        '<details class="detail-input-quality" data-research="reproduced-20261202">',
        '<summary>評価項目を減らす検証の結果（2026年12月2日）</summary>',
        f'<p>発走前保存入力と照合したデータを日順に学習・評価。評価対象は{races}レース・{horses}頭、{days}日です。</p>',
        f'<p>3着内の予測誤差（Brier、小さいほど良い）：現行のクラスなし方式 {current}、簡素モデル {simple}。</p>',
        '<p>簡素モデルは距離・コース適性、近走指数、休養、斤量変化の追加評価をまとめて除外し、再学習した研究モデルです。純能力自体には距離・コース・近走の指数が含まれます。</p>',
        '<p>今回は現行方式の精度を維持できると確定していないため、採点項目・係数は変更していません。騎手の完全除外では中央・地方とも誤差が増えました。</p>',
        '<p>同じ期間を繰り返し研究に使った探索的比較です。独立した未来検証ではなく、特に評価日数の少なさと複数案の比較に限界があります。</p>',
    ]
    if mode == 'nar':
        body.append('<p>4角想定：11月18日の地方31レース・340頭では平均誤差2.46番手、±2番手以内60.3%。照合対象内の欠損は0頭ですが、他の日程・会場への一般化は未確認です。</p>')
    else:
        body.append('<p>中央の実4角位置との照合は未検証です。地方の照合成績を中央の精度として表示しません。</p>')
    body.append('</details>')
    return ''.join(body)
