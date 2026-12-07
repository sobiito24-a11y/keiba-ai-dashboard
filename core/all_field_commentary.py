"""Read-only, full-field conditional commentary v2.

Independent explanation routes, not an additive score or fixed top-N.
Only previous starts and saved forecast materials; enriched historical
observations are retrospective references, not proof of a pre-start forecast.
"""
from html import escape
from math import isfinite, ceil
from collections.abc import Mapping
import re

VERSION = "all-field-commentary-v4"
MAX_DISPLAY = 5


def num(v):
    if isinstance(v, bool):
        return None
    try:
        x = float(v)
        return x if isfinite(x) else None
    except (TypeError, ValueError, OverflowError):
        return None


def mapping(v):
    return v if isinstance(v, Mapping) else {}


def valid_rank(v, size):
    n = num(v)
    return int(n) if n is not None and n.is_integer() and 1 <= n <= size else None


def position_context(mode, pace, corner, style, size, escapes):
    """M is a positioning scenario, not proof of an advantage.
    NAR H is not a reliable independent pace discriminator.
    """
    if corner is None:
        return False, None, None
    label = f"4角{corner}番手想定"
    front = corner <= max(1, ceil(size/3))
    middle = corner <= ceil(2*size/3)
    style = {"逃げ":"逃","先行":"先","差し":"差","追込":"追","追い込み":"追"}.get(style,style)
    if pace == "S":
        return front, label, None if front else "S想定で前を捕まえる必要"
    if pace == "M":
        fit = (front and style in ("逃","先")) or (not front and middle and style == "差")
        return fit, label, None
    if pace == "H":
        risk = "前方で競り合った場合の消耗に注意" if front and escapes >= 2 else None
        if mode == "nar":
            return front and style in ("逃","先"), label, risk
        return (not front and style in ("差","追")) or (front and escapes == 1 and style == "逃"), label, risk
    return False, label, None


def classify(h):
    """Role by conjunctions, not rank order or a number of accumulated points."""
    ability = h.get("ability_strong") is True
    fit = bool(h.get("exact") or h.get("level") or h.get("index_fit"))
    form = bool(h.get("form"))
    position = bool(h.get("position_fit"))
    state = bool(h.get("state_support"))
    severe = bool(h.get("severe"))
    # An exact-course and same-class result can be the same start: this is
    # a specific contextual route, not two additive independent points.
    specific = bool(h.get("exact") and h.get("level"))
    if ability and fit and (form or position) and not severe:
        return "◎", "能力と今回条件の裏付け"
    if ability and (fit or form) and (position or state or specific) and not severe:
        return "○", "能力を生かす条件"
    if ability and form and not severe:
        return "▲", "近走内容の裏付け"
    if fit and form and (position or state) and not severe and h.get("ability_mid"):
        return "▲", "適性と近走内容"
    if h.get("verified_running") or specific or (fit and (form or position or h.get("running_support"))) or (form and position and state):
        return "✔︎", "今回条件による再確認"
    return None, None


def select(facts):
    out, seen = [], set()
    for h in facts:
        no = str(h.get("no") or "")
        if not no.isdigit() or int(no) < 1 or int(no) in seen or not h.get("name"):
            return []
        seen.add(int(no))
        mark, role = classify(h)
        if mark:
            out.append(dict(h, mark=mark, role=role))
    return sorted(out, key=lambda h: (("◎","○","▲","✔︎").index(h["mark"]), int(h["no"])))


def collect(view, pace):
    from .condition_evidence import exact_condition_positive
    from .class_index_context import class_display_evidence
    from .candidate_profile import day
    from .sabcd_fixed_candidate import display_grade
    from .race_condition_index_display import display_facts
    from .running_evidence import summarize
    facts = []
    size = len(view)
    escapes = sum(str(h.get("style")) in ("逃","逃げ") for h in view)
    for h in view:
        p = mapping(h.get("explorer_facts"))
        ctx = mapping(h.get("race_context"))
        cutoff = day(ctx.get("race_date") or ctx.get("date"))
        label, note = exact_condition_positive(h)
        level = next((x for x in class_display_evidence(h).get("signals", [])
                      if x.get("label") in ("同級好走あり","上位好走あり")), None)
        rank = valid_rank(h.get("ability_rank"), size)
        strong = rank is not None and rank <= max(1,ceil(size/4))
        mid = rank is not None and rank <= ceil(size/2)
        corner = valid_rank(h.get("corner"),size)
        position, pos_text, pos_risk = position_context(h.get("mode"),pace,corner,h.get("style"),size,escapes)
        reasons, caution, condition_notes, form_notes, state_notes = [], [], [], [], []
        if rank is not None:
            reasons.append(f"純能力{rank}位")
        if label:
            condition_notes.append(label + "（" + str(note or "確認済み") + "）")
        if level:
            ex = level.get("example") or {}
            condition_notes.append(level["label"] + "（" + str(ex.get("class_label") or "クラス確認済み") + "・" + str(ex.get("finish")) + "着）")
        # Same condition metrics belong to one domain, not four separate votes.
        metrics = mapping(display_facts(h).get("metrics"))
        indexes = []
        for key, title in (("distance","距離指数"),("course","コース指数"),("star","★指数"),("away","☆指数")):
            cell = mapping(metrics.get(key)) or mapping(h.get(key))
            r, v = valid_rank(cell.get("rank"),size), num(cell.get("value"))
            if r is not None and v is not None and r <= min(3, size):
                indexes.append(f"{title}{v:g}（{r}位）")
        condition_notes.extend(indexes[:2])
        runs = []
        for run in p.get("runs", []) or []:
            if not isinstance(run,Mapping):
                continue
            when = day(run.get("date"))
            if cutoff and when and when < cutoff:
                runs.append((when,run))
        runs.sort(key=lambda item:item[0],reverse=True)
        # Duplicate dates cannot establish a trajectory.
        if len({d for d,_ in runs}) != len(runs):
            runs = []
        latest = runs[0][1] if runs else {}
        match = re.fullmatch(r"([1-9][0-9]*)(?:\.0)?(?:着)?",str(latest.get("finish","")))
        recent_top3 = bool(match and int(match[1]) <= 3)
        indices = [num(r.get("time_index")) for _,r in runs[:3]]
        # Different track/distance/surface: show recorded figures, but do not
        # infer improvement from incomparable runs.
        from .condition_evidence import condition_key
        keys = [condition_key(r) for _,r in runs[:3]]
        comparable = len(keys)==3 and all(keys[0]) and all(k==keys[0] for k in keys)
        rising = comparable and all(v is not None for v in indices) and indices[0]>indices[1]>=indices[2]
        if recent_top3:
            form_notes.append("前走"+match[1]+"着")
        if rising:
            form_notes.append("同条件の近3走指数 "+"→".join(f"{v:g}" for v in reversed(indices)))
        observed = summarize(h)
        running = observed["strong_running"]
        if observed["late_n"]:
            form_notes.append(observed["late_text"] + ("（" + "・".join(observed["late_labels"]) + "）" if observed["late_labels"] else ""))
        if observed["pos_n"]:
            form_notes.append(observed["front_text"] + ("（" + "・".join(observed["front_labels"]) + "）" if observed["front_labels"] else ""))
            form_notes.append(observed["lead_text"])
        condition_notes.extend(observed["condition_labels"])
        form = recent_top3 or rising or running
        # JRA: predicted position remains context, not a standalone route.
        # NAR: retain the old scenario logic, separate from observed strength.
        if h.get("mode") == "jra":
            position = position and (running or recent_top3 or rising)
        state_notes.extend(observed["notes"])
        if pos_risk:
            caution.append(pos_risk)
        j = mapping(mapping(mapping(h.get("candidate_evidence")).get("audit")).get("jockey"))
        from .jockey_positive import identity
        matched = bool(identity(p.get("current_jockey"))) and identity(p.get("current_jockey")) == identity(j.get("current_jockey_name"))
        rate, n = num(j.get("current_jockey_place_rate")), num(j.get("current_jockey_sample_size"))
        jockey = matched and n is not None and n.is_integer() and n >= 20 and rate is not None and (30 if h.get("mode")=="jra" else 35)<=rate<=100
        if jockey:
            state_notes.append(f"騎手複勝率{rate:g}%（{n:g}走）")
        training = p.get("training") or h.get("training")
        rest, load = num(p.get("rest_days")), num(p.get("weight_delta"))
        train_good = h.get("mode")=="jra" and training in ("A","B")
        severe = h.get("mode")=="jra" and rest is not None and rest>=70 and training in ("C","D")
        if train_good:
            state_notes.append("調教"+training)
        if h.get("mode")=="jra" and training in ("C","D"):
            caution.append("調教"+training+("・"+str(int(rest))+"日ぶり" if rest is not None and rest>=70 else ""))
        if rest is not None and rest>=90 and not severe:
            caution.append(f"{int(rest)}日ぶり")
        if load is not None and abs(load)>=2:
            caution.append(f"斤量前走比{load:+g}kg（単独加減点なし）")
        if rank is not None and not mid:
            caution.append("純能力は下位で能力差が残る")
        facts.append(dict(no=str(h.get("no") or ""),name=h.get("name"),grade=display_grade(h),
                          pure_rank=rank, ability_strong=strong,ability_mid=mid, exact=bool(label),level=bool(level),
                          index_fit=bool(indexes),position_fit=position,form=form,running_support=running,
                          verified_running=running, running_evidence=observed,
                          state_support=jockey or train_good,severe=severe,reasons=reasons,caution=caution,
                          condition_notes=condition_notes,form_notes=form_notes,state_notes=state_notes,
                          position_text=pos_text,corner=corner,style=h.get("style")))
    return facts


def _horse(h):
    identity = h["mark"]+" "+h["no"]+"番 "+str(h["name"])
    # Explicit inherited text color, not the legacy pale blue h5.
    title = '<b style="color:inherit;font-size:16px">'+escape(identity)+'</b>'
    grade = "SABCD "+str(h.get("grade") or "未確認")
    parts = []
    ability = "純能力"+str(h["pure_rank"])+"位" if h.get("pure_rank") is not None else ""
    conditions = "、".join(h.get("condition_notes", []))
    form = "、".join(h.get("form_notes", []))
    state = "、".join(h.get("state_notes", []))
    pos = h.get("position_text")
    if ability and conditions:
        parts.append(ability + ("ながら、" if not h.get("ability_mid") else "で、") + conditions + "が確認できる。")
    elif ability:
        parts.append(ability+"。")
    elif conditions:
        parts.append(conditions+"が確認できる。")
    if form:
        parts.append("近走では"+form+"。")
    if pos:
        parts.append("今回は"+pos+"で、"+("脚質との整合も確認できる。" if h.get("position_fit") else "位置取りと展開の推移を確認したい。"))
    if state:
        parts.append(state+"も比較材料。")
    if not parts and h.get("reasons"):
        parts.append("、".join(h["reasons"])+"。")
    if h.get("caution"):
        parts.append("一方、"+"、".join(h["caution"])+"。")
    body = "".join(parts)
    return ('<div style="border-top:1px solid #9ca3af66;padding:9px 0">'
            +title+' <small style="color:inherit">'+escape(grade+"｜"+h["role"])+'</small>'
            +'<p style="margin:4px 0;line-height:1.55;color:inherit">'+escape(body)+'</p></div>')


def render(view, pace):
    facts = collect(view,pace)
    rows = select(facts)
    known = pace if pace in ("S","M","H") else "未確認"
    front = [h for h in facts if h.get("corner") is not None and h["corner"]<=ceil(len(facts)/3)]
    leaders = [h for h in facts if h.get("style") in ("逃","逃げ")]
    overview = f"予測ペース：{known} ／ 全{len(facts)}頭を確認"
    context = f"逃げ脚質{len(leaders)}頭・4角前方想定{len(front)}頭。"
    if known=="M":
        context += "前方の粘りと中団からの進出を比較。"
    elif known=="S":
        context += "前残りを一つの想定として比較。"
    elif known=="H":
        context += "競り合いと余力を比較。Hだけで前方を減点しない。"
    lines = ['<section style="border:1px solid #9ca3af88;border-radius:8px;padding:10px;color:inherit;overflow-wrap:anywhere">',
             '<b style="color:inherit">'+escape(overview)+'</b><p style="margin:4px 0">'+escape(context)+'</p>',
             '<small>走行実績の参考判定：中央は末脚または先行持続2回以上、地方は末脚2回以上または先行持続1回以上。先頭持続は先行持続の内数で二重評価しない。他の選出経路もあります。独立精度未検証。更新後の情報を含む場合は発走前予想ではありません。</small>']
    if not rows:
        lines.append('<p><b>該当馬なし</b>：複数の根拠が確認できません。</p>')
    else:
        # Keep at least one example of each role in the compact preview;
        # this is presentation only. All qualifying horses remain visible
        # in the expandable list, without truncating eligibility.
        first = []
        for mark in ("◎","○","▲","✔︎"):
            one = next((h for h in rows if h["mark"]==mark),None)
            if one:
                first.append(one)
        if len(first)<MAX_DISPLAY:
            first.extend([h for h in rows if h not in first][:MAX_DISPLAY-len(first)])
        first = [h for h in rows if h in first]
        rest = [h for h in rows if h not in first]
        lines.append('<p style="margin:6px 0">該当 '+str(len(rows))+'頭（表示順は印の種類・馬番）</p>')
        lines.extend(_horse(h) for h in first)
        if rest:
            lines.append('<details><summary>ほかの該当馬 '+str(len(rest))+'頭（同じ判定条件）</summary>'+''.join(_horse(h) for h in rest)+'</details>')
    measured=[h for h in facts if h.get("running_evidence")]
    if measured:
        lines.append('<details><summary>全頭の走行実績（馬番順・参考）</summary>')
        for h in sorted(measured,key=lambda h:int(h["no"]) if str(h.get("no")).isdigit() else 999):
            r=h["running_evidence"]
            desc="／".join([r["late_text"],r["front_text"],r["lead_text"],*r["condition_labels"],*r["notes"]])
            lines.append('<div style="padding:6px 0;border-top:1px solid #9ca3af66"><b>'+escape(str(h["no"])+"番 "+str(h["name"]))+'</b><br>'+escape(desc)+'</div>')
        lines.append('</details>')
    lines.append("</section>")
    return "".join(lines)
