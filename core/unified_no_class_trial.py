"""Class-free unified research score from authenticated baseline inputs.

Only pure ability residual and the saved pre-start place model are inputs.
No class, odds, outcomes, purchase selection or official-grade mutation.
"""
from datetime import date, datetime, timedelta, timezone
from math import exp, isfinite, log
from statistics import mean, pstdev
from collections.abc import Mapping
from html import escape

VERSION = "unified-no-class-trial-20261202-v1"
COEFFICIENTS = {
    "jra": (0.08714161945863459, 0.0),
    "nar": (0.26486497082827476, 0.03469673495436781),
}
TRAINED_THROUGH = {"jra": date(2026,11,15), "nar": date(2026,11,25)}
JST = timezone(timedelta(hours=9))

def _num(x):
    if isinstance(x,bool) or x is None:
        return None
    try:
        n=float(x)
        return n if isfinite(n) else None
    except (ValueError,TypeError,OverflowError):
        return None

def _sigmoid(z):
    return 1/(1+exp(-max(-700,min(700,z))))

def compute(mode, rows):
    """Same transform as the class-free training: residual logit + common shift.

    rows contain no, p (0..1), pure. Caller authenticates field/provenance.
    """
    if mode not in COEFFICIENTS or len(rows)<=3:
        return {}
    keys=[str(r["no"]) for r in rows]
    if len(set(keys))!=len(keys) or any(not k.isdigit() or int(k)<=0 for k in keys):
        return {}
    pure=[_num(r.get("pure")) for r in rows]
    p=[_num(r.get("p")) for r in rows]
    known=[v for v in pure if v is not None]
    if len(known)<len(rows)*.5 or any(v is None or not 0<=v<=1 for v in p):
        return {}
    center,scale=mean(known),max(pstdev(known),1)
    beta,missing=COEFFICIENTS[mode]
    logits=[]
    for a,b in zip(pure,p):
        b=max(1e-6,min(1-1e-6,b))
        residual=missing if a is None else beta*max(-2,min(2,(a-center)/scale/2))
        logits.append(log(b/(1-b))+residual)
    lo,hi=-40.,40.
    for _ in range(55):
        mid=(lo+hi)/2
        if sum(_sigmoid(z+mid) for z in logits)>3:
            hi=mid
        else:
            lo=mid
    result={}
    order=sorted(range(len(rows)),key=lambda i:(-logits[i],int(keys[i])))
    for rank,i in enumerate(order,1):
        result[keys[i]]=dict(version=VERSION,score=_sigmoid(logits[i]+(lo+hi)/2),
                             rank=rank,status="research_only_uncalibrated",
                             baseline_score=p[i], ability_adjusted_score=_sigmoid(logits[i]),
                             pure_missing=pure[i] is None)
    return result

def from_verified_prediction(prediction, inputs, source, audit):
    """Only the already hash-checked, all-runner, pre-start independent packet.

    The calling annotation verifies race id, names, saved origin and times;
    verified_place_audit recomputes all probabilities from the model hash.
    """
    if not audit or set(audit)!=set(inputs) or set(inputs)!=set(source):
        return {}
    mode=prediction.get("mode")
    if mode not in TRAINED_THROUGH:
        return {}
    try:
        post=datetime.fromisoformat(prediction["input"]["post_time"].replace("Z","+00:00"))
        if post.tzinfo is None or post.astimezone(JST).date()<=TRAINED_THROUGH[mode]:
            return {}
        return compute(mode,[dict(no=k,p=source[k][1],pure=inputs[k].get("pure")) for k in inputs])
    except (TypeError,ValueError,KeyError,ArithmeticError):
        return {}

def trial_html(view):
    """Display-only: never change old table, grade, selection or archive."""
    horses=list(view or ())
    rows=[]
    for h in horses:
        r=h.get("unified_no_class_trial") if isinstance(h,Mapping) else None
        if not isinstance(r,Mapping) or r.get("version")!=VERSION:
            rows=[]
            break
        p=_num(r.get("score"))
        rank=_num(r.get("rank"))
        if p is None or not 0<=p<=1 or rank is None or not rank.is_integer() or rank<1:
            rows=[]
            break
        rows.append((h,p,int(rank)))
    body=['<section class="ability-panel" data-experimental="unified-no-class-trial">',
          '<h2>新統合AI（クラス補正なし・試験版）</h2>',
          '<p class="help">保存された独立AIの3着内モデル値に純能力の残差を学習済み係数で反映し、全頭合計300点に整合。クラス・組は参考のみ。未校正の研究値であり、購入判断用ではありません。</p>']
    modes={h.get('mode') for h in horses if isinstance(h,Mapping)}
    if len(modes)==1:
        body.append(_reference_html(next(iter(modes))))
        from .research_validation_reference import validation_reference_html
        body.append(validation_reference_html(next(iter(modes))))
    if len(rows)<=3 or len({r[2] for r in rows})!=len(rows) or abs(sum(r[1] for r in rows)-3)>1e-7:
        body.append('<p>試験値未取得：学習期間後の完全な発走前保存入力・モデル一致の確認が必要です。旧AIを新AIとして代用しません。</p></section>')
        return ''.join(body)
    body.append('<p class="help">発走前保存入力からの再計算（新統合AIの発走前保存・結果照合は未実装）。同条件実績は詳細の参考資料として保持。SABCDを新試験値から再付与しません。</p><div class="ability-chart" role="list" aria-label="新統合AI研究値">')
    body.append('<div class="ability-row ability-axis"><span class="ability-label">共通尺度</span><div class="ability-track"><span class="ability-tick ability-tick-start">0</span><span class="ability-tick ability-tick-end">100</span></div><span class="ability-value">研究点 / 順位</span></div>')
    for h,p,rank in sorted(rows,key=lambda x:x[2]):
        label=escape(str(h.get("no"))+" "+str(h.get("name") or ""))
        body.append(f'<div class="ability-row" role="listitem"><span class="ability-label">{label}</span><div class="ability-track" aria-hidden="true"><span class="ability-bar" style="left:0%;width:{p*100:.6f}%"></span></div><div class="ability-value"><strong>{p*100:.1f}</strong><small>{rank}位</small></div></div>')
    body.append('</div>')
    body.append(_explanation_html(rows))
    body.append('<p class="help">順位は研究用の連続点順。点差は統計的な優劣の確定ではありません。既存の評価欄は現行AIの保存値です。</p></section>')
    return ''.join(body)


def _model_reference(mode):
    """Read the actual place-model coefficients; not a fixed points schedule."""
    from .independent_ai import artifact, LABELS
    model=artifact()["models"][mode]["place"]
    fields=model["fields"]
    weights=model["weights"][:len(fields)]
    total=sum(abs(w) for w in weights)
    if not total:
        return [], float(model["weights"][-1])
    return [(LABELS[k],100*abs(w)/total,w) for k,w in zip(fields,weights)], float(model["weights"][-1])


def explain_points(mode, trial, audit):
    """Additive display decomposition along a straight logit path.

    The original model contributions include its missingness terms. Allocate
    the baseline score difference proportionally along the sigmoid path.
    These are explanatory point differences, not independent causal effects.
    """
    if not isinstance(trial,Mapping) or not isinstance(audit,Mapping):
        return None
    if trial.get("version")!=VERSION:
        return None
    try:
        reference, intercept=_model_reference(mode)
        baseline=_num(trial.get("baseline_score"))
        adjusted=_num(trial.get("ability_adjusted_score"))
        final=_num(trial.get("score"))
        entries=audit.get("contributions",[])
        if not all(v is not None and 0<=v<=1 for v in (baseline,adjusted,final)):
            return None
        if len(entries)!=len(reference) or [e[0] for e in entries]!=[r[0] for r in reference]:
            return None
        if any(_num(e[1]) is None or not isinstance(e[2],bool) for e in entries):
            return None
        neutral=_sigmoid(intercept)
        change=sum(float(e[1]) for e in entries)
        if abs(_sigmoid(intercept+change)-baseline)>1e-6:
            return None
        factor=(baseline-neutral)/change if abs(change)>1e-12 else neutral*(1-neutral)
        contributions=[(label,100*float(amount)*factor,missing) for label,amount,missing in entries]
        if abs(neutral+sum(v for _,v,_ in contributions)/100-baseline)>1e-6:
            return None
        return dict(neutral=100*neutral, factors=contributions,
                    baseline=100*baseline, residual=100*(adjusted-baseline),
                    normalization=100*(final-adjusted), final=100*final,
                    ability_missing=trial.get("pure_missing") is True)
    except (KeyError,TypeError,ValueError,ArithmeticError,ImportError,OSError,IndexError):
        return None


def _reference_html(mode):
    try:
        rows,_=_model_reference(mode)
    except (KeyError,TypeError,ValueError,ImportError,OSError):
        return ''
    body=['<details class="detail-input-quality"><summary>評価項目・モデル内の参考比重</summary>',
          '<p>独立AIの3着内モデルの標準化係数の絶対値を合計100%に換算した目安です。固定配点ではなく、欠損補正・純能力の追加補正・全頭整合を含まないため、各馬の点数や実際の寄与率とは異なります。</p><dl class="unified-score-breakdown">']
    for label,share,w in rows:
        body.append(f'<dt>{escape(label)}</dt><dd>{share:.1f}%（係数 {"＋" if w>0 else "－" if w<0 else "0"}）</dd>')
    body.append('</dl><p>適性・近況は純能力との差、その他も学習時の基準で標準化した入力です。符号はその入力に対する方向で、実績の良し悪しを単独で示すものではありません。クラス・組・オッズは直接の入力ではありません。</p></details>')
    return ''.join(body)


def _explanation_html(rows):
    body=['<details class="detail-input-quality"><summary>馬別の点数内訳（基準点から統合AI点まで）</summary>',
          '<p>同じ3着内モデルの基準点からの差を、各項目の対数オッズ寄与に沿って0〜100点の尺度に換算。独立した因果効果や固定配点ではありません。未取得項目は欠損処理を明記し、四捨五入により合計がわずかに異なる場合があります。</p>']
    for h,p,rank in sorted(rows,key=lambda x:x[2]):
        t=h.get("unified_no_class_trial",{})
        a=explain_points(h.get("mode"),t,h.get("experimental_place_audit"))
        label=escape(str(h.get("no"))+" "+str(h.get("name") or ""))
        body.append(f'<details><summary>{label}：{p*100:.1f}点</summary>')
        if a is None:
            body.append('<p>検証済みの項目別内訳が未取得です。推測による配点は表示しません。</p></details>')
            continue
        body.append('<dl class="unified-score-breakdown">')
        body.append(f'<dt><strong>モデル基準点</strong></dt><dd>{a["neutral"]:.1f}点</dd>')
        for name,amount,missing in a["factors"]:
            title=escape(name)+("（未取得・欠損処理）" if missing else "")
            body.append(f'<dt>{title}</dt><dd>{amount:+.1f}点</dd>')
        body.append(f'<dt><strong>現行独立AI点</strong></dt><dd>{a["baseline"]:.1f}点</dd>')
        title="純能力の追加補正"+("（未取得・欠損処理）" if a["ability_missing"] else "")
        body.append(f'<dt>{title}</dt><dd>{a["residual"]:+.1f}点</dd>')
        body.append(f'<dt>全頭300点への整合</dt><dd>{a["normalization"]:+.1f}点</dd>')
        body.append(f'<dt><strong>新統合AI点</strong></dt><dd><strong>{a["final"]:.1f}点</strong></dd></dl></details>')
    body.append('</details>')
    return ''.join(body)
