"""Read-only unified-trial input audit. Never generates trial scores.

The frozen research model's class reference generator was not retained.
Explicit class labels are evidence, not equivalent model features.
"""
from collections.abc import Mapping
from html import escape
from .class_index_context import past_class_index_rows

def class_input_rows(view):
    rows=[]
    for horse in view or ():
        if not isinstance(horse, Mapping):
            continue
        history=past_class_index_rows(horse)
        with_index=[r for r in history if r.get("index") is not None]
        with_class=[r for r in with_index if r.get("class_context")]
        rows.append(dict(no=horse.get("no"), name=horse.get("name"),
                         dated=len(history), indexed=len(with_index),
                         classified=len(with_class), history=history))
    return rows

def unified_input_audit_html(view):
    rows=class_input_rows(view)
    total=sum(r["indexed"] for r in rows)
    known=sum(r["classified"] for r in rows)
    body=['<details class="detail-input-quality" data-experimental="unified-input-audit" id="unified-input-audit">',
          '<summary>クラス別指数の入力監査（旧クラスモデルは未接続）</summary>',
          '<p><strong>旧クラス補正モデルの点数は表示しません。</strong> 上段の新統合AI（クラス補正なし）とは別の旧研究です。旧研究と同じクラス別基準分布を再現できていません。未接続を欠損値に置き換えて計算しません。</p>',
          '<p>現行AI点・順位・SABCDは変更しません。以下は保存された過去走のクラスと指数の確認状況で、学習時の4特徴量の算出結果ではありません。</p>',
          f'<p>今回の全{len(rows)}頭：日付と指数がある過去走 {total}件／クラス解析済み {known}件。</p>',
          '<p>過去学習明細4,742頭：クラス差3,036頭、組差165頭、クラス別基準指数1,006頭。組一致の参照がある14頭の参照件数は各1〜2件。学習時の参照母集団・集計コードは未復元。</p>',
          '<div class="unified-input-audit-runners">']
    for r in rows:
        title=escape(str(r["no"] if r["no"] is not None else "—")+" "+str(r["name"] or "馬名未取得"))
        body.append(f'<details><summary>{title}：クラス確認済み {r["classified"]}/{r["indexed"]}走</summary>')
        if not r["history"]:
            body.append('<p>開催日前の保存過去走なし。</p>')
        for run in r["history"]:
            c=run.get("class_context")
            label=c["raw"] if c else "クラス未確認"
            index="未取得" if run.get("index") is None else f'{run["index"]:g}'
            source=run.get("source") or "根拠未確認"
            body.append('<p>'+escape(f'{run.get("label")} {run.get("date")} {run.get("venue")} / {label} / 指数 {index} / {source}')+'</p>')
        body.append('</details>')
    body.append('</div><p class="help">中央の競馬場をまたぐクラス比較と年齢条件、地方の組表記、参照分布の生成時点・除外条件の同値性が未確認です。出馬表の保存データのみ使用し、着順結果やオッズによる再計算は行いません。</p></details>')
    return ''.join(body)
