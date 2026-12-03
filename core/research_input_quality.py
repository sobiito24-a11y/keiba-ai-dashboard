"""Read-only evidence quality checks. Neither grades nor buying decisions change."""
from collections.abc import Mapping
from html import escape
import math
from datetime import date

POLICY="input-evidence-v1"

def number(value):
    if isinstance(value,bool):return None
    try:
        v=float(value)
        return v if math.isfinite(v) else None
    except (ValueError,TypeError,OverflowError):
        return None

def valid(value, lo=None, hi=None, integer=False):
    v=number(value)
    return v is not None and (lo is None or lo<=v) and (hi is None or v<=hi) and (not integer or v.is_integer())

def inspect_packet(row, mode, n):
    """Use only the authenticated pre-start packet. No display substitutions."""
    if not isinstance(row,Mapping) or mode not in ("jra","nar") or not isinstance(n,int) or n<1:
        return []
    result=[]
    def put(label,ok,reason,detail=""):
        result.append(dict(item=label,status="入力確認" if ok else "要確認",reason=reason,detail=detail))
    for key,label in (("pure","純能力"),("distance_index","距離指数"),("course_index","コース指数"),("recent3_mean","近3走平均")):
        present=valid(row.get(key))
        put(label,present,"保存入力あり（取得・代替の区別は別途必要）" if present else "保存入力未取得")
    corner=row.get("corner4")
    put("4角想定",valid(corner,1,n,True),"予測位置。実4角の精度とは別" if valid(corner,1,n,True) else "欠損・範囲外")
    rate,starts=row.get("jockey_place_rate"),row.get("jockey_sample_size")
    rate_ok=valid(rate,0,100);n_ok=valid(starts,0,None,True)
    sample_ok=rate_ok and n_ok and number(starts)>=20
    put("騎手成績",sample_ok,"保存複勝率・対象走数あり（20走は暫定最低母数）" if sample_ok else "対象20走未満・欠損・範囲外",
        f"{number(rate):g}% / {number(starts):g}走" if rate_ok and n_ok else "")
    if mode=="jra":
        training=row.get("training")
        put("調教",training in ("A","B","C","D"),"保存評価あり。A〜Dの信頼性は別検証" if training in ("A","B","C","D") else "明示評価なし")
    rest=row.get("rest_days")
    put("休養",valid(rest,0,2000,True),"日数確認（好走への効果は別）" if valid(rest,0,2000,True) else "日数欠損・範囲外")
    load=row.get("load_change")
    put("斤量増減",valid(load,-15,15),"増減値確認（斤量効果は別）" if valid(load,-15,15) else "欠損・範囲外")
    return result

def reference_rows(horse,cells):
    """Display evidence is NOT automatically a model input."""
    from .class_index_context import past_class_index_rows
    rows=past_class_index_rows(horse)
    count=sum(bool(r.get("class_context")) for r in rows)
    paired=sum(bool(r.get("class_context")) and r.get("index") is not None for r in rows)
    mode=horse.get("mode")
    w=cells.get("jra_body_weight" if mode=="jra" else "nar_body_weight")
    lo=cells.get("jra_body_weight_min" if mode=="jra" else "nar_body_weight_min")
    hi=cells.get("jra_body_weight_max" if mode=="jra" else "nar_body_weight_max")
    pre=cells.get("jra_body_weight_prestart" if mode=="jra" else "nar_body_weight_prestart") is True
    weight_ok=valid(w,250,750)
    weight_note="発走前確認" if weight_ok and pre else "取得済み・発走前確認なし" if weight_ok else "未取得"
    pair_ok=valid(lo,250,750) and valid(hi,250,750) and number(lo)<=number(hi)
    return [
        ("過去走クラス",f"{count}/{len(rows)}走分類、指数併存 {paired}/{len(rows)}走。クラス分類と基準指数の妥当性は別。"),
        ("馬体重",weight_note+"。連対時範囲 "+("取得済み" if pair_ok else "未確認")+"。モデルへの直接入力なし。"),
        ("ペース・昇降級・騎手変更","現行独立AIの直接入力ではない。分類・取得状況と実績検証を分けて扱う。"),
    ]

def html(horse,cells):
    rows=horse.get("research_input_evidence")
    verified=bool(horse.get("experimental_place_audit")) and isinstance(rows,list) and bool(rows)
    parts=['<details class="detail-input-evidence"><summary>評価材料の確認状況（研究・ランク不変）</summary>']
    if verified:
        parts.append(f'<p>保存入力確認 {sum(r["status"]=="入力確認" for r in rows)}/{len(rows)}項目。予測の信頼確率ではありません。</p><ul>')
        for r in rows:
            s=r["item"]+"："+r["status"]+" — "+r["reason"]+("（"+r["detail"]+"）" if r["detail"] else "")
            parts.append("<li>"+escape(s)+"</li>")
        parts.append("</ul>")
    else:
        parts.append("<p>保存モデルと入力の再現確認がないため、モデル入力品質は判定保留。</p>")
    for label,note in reference_rows(horse,cells):
        parts.append("<p>"+escape(label+"："+note)+"</p>")
    parts.append("<p>品質確認は加点・減点・購入判断ではありません。実績との関係は別途検証します。</p></details>")
    return "".join(parts)
