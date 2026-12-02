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
                             rank=rank,status="research_only_uncalibrated")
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
    if len(rows)<=3 or len({r[2] for r in rows})!=len(rows) or abs(sum(r[1] for r in rows)-3)>1e-7:
        body.append('<p>試験値未取得：学習期間後の完全な発走前保存入力・モデル一致の確認が必要です。旧AIを新AIとして代用しません。</p></section>')
        return ''.join(body)
    body.append('<p class="help">発走前保存入力からの再計算（新統合AIの発走前保存・結果照合は未実装）。同条件実績は詳細の参考資料として保持。SABCDを新試験値から再付与しません。</p><div class="ability-chart" role="list" aria-label="新統合AI研究値">')
    body.append('<div class="ability-row ability-axis"><span class="ability-label">共通尺度</span><div class="ability-track"><span class="ability-tick ability-tick-start">0</span><span class="ability-tick ability-tick-end">100</span></div><span class="ability-value">研究点 / 順位</span></div>')
    for h,p,rank in sorted(rows,key=lambda x:x[2]):
        label=escape(str(h.get("no"))+" "+str(h.get("name") or ""))
        body.append(f'<div class="ability-row" role="listitem"><span class="ability-label">{label}</span><div class="ability-track" aria-hidden="true"><span class="ability-bar" style="left:0%;width:{p*100:.6f}%"></span></div><div class="ability-value"><strong>{p*100:.1f}</strong><small>{rank}位</small></div></div>')
    body.append('</div><p class="help">順位は研究用の連続点順。点差は統計的な優劣の確定ではありません。既存の評価欄は現行AIの保存値です。</p></section>')
    return ''.join(body)
