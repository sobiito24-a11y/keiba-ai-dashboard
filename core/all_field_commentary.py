"""Experimental full-field explanation, not a new score or official mark.

Use combinations of independently observed facts. No fixed top-N, no score
sorting, no odds or target-race results. Late reference enrichment may be
shown but must not be represented as a frozen pre-start forecast.
"""
from html import escape
from math import isfinite

VERSION = "all-field-commentary-v1"
MAX_DISPLAY = 5


def num(v):
    if isinstance(v, bool):
        return None
    try:
        x = float(v)
        return x if isfinite(x) else None
    except (TypeError, ValueError, OverflowError):
        return None


def classify(h):
    """A transparent conjunction of facts; absence is not negative evidence."""
    grade = h.get("grade")
    exact = bool(h.get("exact"))
    level = bool(h.get("level"))
    position = bool(h.get("position_fit"))
    # A lower grade does not preclude a condition-specific reference.
    if grade in ("S", "A") and exact and level:
        return "◎", "総合評価と条件実績が一致"
    if grade in ("S", "A", "B") and (exact or level) and position:
        return "○", "条件実績と今回の位置想定が一致"
    if (exact and level) or ((exact or level) and position and h.get("recent_top3")):
        return "✔︎", "条件による再確認"
    return None, None


def select(facts):
    """Order by explanation category and horse number, not capability scores."""
    out = []
    seen = set()
    for h in facts:
        no = str(h.get("no") or "")
        if not no.isdigit() or int(no) < 1 or no in seen or not h.get("name"):
            return []
        seen.add(no)
        mark, role = classify(h)
        if mark:
            out.append(dict(h, mark=mark, role=role))
    # Do not manufacture a preferred horse when many qualify equally.
    return sorted(out, key=lambda h: (("◎","○","✔︎").index(h["mark"]), int(h["no"])))


def collect(view, pace):
    from .condition_evidence import exact_condition_positive
    from .class_index_context import class_display_evidence
    from .candidate_profile import day
    from .past_clock_evidence import positive_integer
    facts = []
    for h in view or []:
        label, note = exact_condition_positive(h)
        levels = class_display_evidence(h).get("signals") or []
        level = next((x for x in levels if x.get("label") in ("同級好走あり","上位好走あり")), None)
        from .sabcd_fixed_candidate import display_grade
        grade = display_grade(h)
        rank = num(h.get("ability_rank"))
        corner = num(h.get("corner"))
        # Only the well-supported S/front hypothesis is used in this trial.
        # In NAR the stored H prediction is too biased for a H/difference rule.
        position = pace == "S" and corner is not None and corner.is_integer() and 1 <= corner <= min(6, len(view))
        ctx = h.get("race_context") or {}
        cutoff = day(ctx.get("race_date") or ctx.get("date"))
        recent = False
        for r in (h.get("explorer_facts") or {}).get("runs", []):
            d = day(r.get("date"))
            finish = positive_integer(str(r.get("finish") or "").removesuffix("着"))
            if cutoff and d and d < cutoff and r.get("label") == "前走" and finish and finish <= 3:
                recent = True
        reasons = []
        if label:
            reasons.append(label + "（" + str(note or "確認済み") + "）")
        if level:
            example = level.get("example") or {}
            reasons.append(level["label"] + "（" + str(example.get("class_label") or "クラス確認済み") + "・" + str(example.get("finish")) + "着）")
        if position:
            reasons.append("Sペース・4角" + str(int(corner)) + "番手想定")
        if recent:
            reasons.append("前走3着以内")
        caution = []
        if rank is not None and rank > len(view)/2:
            caution.append("純能力は全頭の後半に位置し、能力差を埋められるかが確認点")
        if h.get("mode") == "jra" and h.get("training") in ("C","D"):
            caution.append("調教" + h["training"] + "で状態面に注意")
        if pace == "H" and corner is not None and 1 <= corner <= 4:
            caution.append("H想定の前方で競り合った場合の消耗に注意")
        facts.append(dict(no=str(h.get("no") or ""), name=h.get("name"), grade=grade,
                          exact=bool(label), level=bool(level), position_fit=position,
                          recent_top3=recent, reasons=reasons, caution=caution, pure_rank=rank))
    return facts


def render(view, pace):
    facts = collect(view, pace)
    rows = select(facts)
    known_pace = pace if pace in ("S", "M", "H") else "未確認"
    lines = ['<section class="development-card" style="border:1px solid #c6d5db;border-radius:8px;padding:12px;overflow-wrap:anywhere">',
             '<p><b>予測ペース：'+escape(known_pace)+'</b> ／ 全'+str(len(facts))+'頭を確認</p>',
             '<p>同場同距離好走 '+str(sum(h["exact"] for h in facts))+'頭・同級/上級好走 '+str(sum(h["level"] for h in facts))+'頭</p>',
             '<p style="font-size:12px">点数順ではない参考判定。更新後の情報を含む場合は発走前予想ではありません。精度は検証中です。</p>']
    if not rows:
        lines.append('<p><b>該当馬なし</b>：複合条件の根拠が揃った馬は確認できません。未取得と不適性は区別し、無理に印を付けません。</p>')
    elif len(rows) > MAX_DISPLAY:
        lines.append('<p>条件に該当する馬が'+str(len(rows))+'頭います。根拠だけでは絞り切れないため、個別の注目表示は保留します。</p>')
    else:
        for h in rows:
            identity = h["mark"]+" "+h["no"]+" "+str(h["name"])
            detail = "SABCD "+str(h.get("grade") or "未確認")
            if h.get("pure_rank") is not None:
                detail += "・純能力 "+str(int(h["pure_rank"]))+"位"
            body = detail+"。"+ "、".join(h["reasons"])+"。"
            if h["caution"]:
                body += "一方、"+"。".join(h["caution"])+"。"
            lines.extend(["<h5>"+escape(identity+"｜"+h["role"])+"</h5>","<p>"+escape(body)+"</p>"])
    lines.append("</section>")
    return "".join(lines)
