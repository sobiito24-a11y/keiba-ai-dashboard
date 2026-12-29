"""Provisional, display-only assessment of an actual historical start."""
from .past_clock_evidence import facts
from .past_finish_margin import finish_margin, short_note


def evaluation(run, finish, margin, relation, current):
    """No prediction or score change; do not label missing evidence a poor run."""
    from .running_evidence import _finish
    pos = _finish(finish)
    if pos is None or _finish(run.get("finish")) != pos:
        return None, None
    m = finish_margin(margin, pos)
    gap = float(m) if m is not None else None
    c = facts(run)
    first, four, late = c["past_initial_position"], c["past_corner4"], c["past_late3f_rank"]
    front = first <= 3 and four <= 3 if first is not None and four is not None else None
    close = gap <= .5 if gap is not None else None
    fast = late <= 3 if late is not None else None
    if front and close:
        return "○", "前目で着差0.5秒以内" + ("・上がり3位以内" if fast else "")
    if pos <= 3 or close or front or fast:
        labels = []
        if close: labels.append("着差0.5秒以内")
        if front: labels.append("序盤・4角3番手以内")
        if fast: labels.append("上がり3位以内")
        if pos <= 3: labels.append("3着以内")
        return "△", "／".join(labels)
    def norm(value):
        return str(value or "").replace("ダート", "ダ").removesuffix("m")
    comparable = relation in ("同級","下位") and norm(run.get("surface")) in ("芝","ダ") and norm(run.get("surface")) == norm(current.get("surface")) and bool(norm(run.get("distance"))) and norm(run.get("distance")) == norm(current.get("distance"))
    if pos > 3 and comparable and gap is not None and gap >= 1 and front is False and fast is False:
        return "×", "同距離・同馬場の比較可能な級で1秒以上差、前目・上がり好材料なし"
    return "－", "評価材料不足・比較不能"


def comment(run, cell_note=None):
    """Preserve explicit Data24 text. Older factual short notes may include incident annotations."""
    if run.get("past_newspaper_comment_conflict"):
        return None, None
    literal = short_note(run.get("past_newspaper_comment"))
    if literal:
        return literal, "競馬新聞の過去走短評（原文）"
    old = short_note(run.get("past_short_note")) or short_note(cell_note)
    return (old,"保存過去走短評（明示付記を含む場合あり）") if old else (None,None)


def generated_comment(run, finish, margin):
    """Descriptive NAR reference from verified facts, never a trip observation.

    No claims about running wide, traffic, start trouble or jockey decisions.
    Only emit when the relevant position/finish facts are available.
    """
    from .running_evidence import _finish
    from .youth_past_evidence import parse_head_count
    if run.get("past_corner_slots_conflict"):
        return None
    pos = _finish(finish)
    if pos is None or pos != _finish(run.get("finish")):
        return None
    c = facts(run)
    first, four = c["past_initial_position"], c["past_corner4"]
    heads = parse_head_count(run.get("past_head_count"), run.get("finish"))
    # Older archives recover exact four-slot newspaper observations in a
    # display-only copy; endpoints need not have been separately stored.
    from .past_corner_slots import observed
    slots = observed(run)
    if slots is not None and sum(n is not None for n in slots) >= 2:
        if first is None: first = next(n for n in slots if n is not None)
        if four is None: four = slots[-1]
    if first is None or four is None or (heads is not None and pos > heads):
        return None
    m = finish_margin(margin, pos)
    gap = float(m) if m is not None else None
    close = gap is not None and gap <= .5
    late = c["past_late3f_rank"]
    if first == four == pos == 1:
        return "逃げ切り"
    if first <= 3 and four <= 3:
        if pos == 1:
            return "先行押切"
        if (pos <= 3 and gap is not None and gap <= 1) or (close and pos <= four + 3):
            return "先行粘る"
        if pos >= four + 3 and gap is not None and gap >= 1:
            return "先行後退"
        return "前目追走"
    if first - four >= 3 and four <= 3:
        return "早め進出" if pos <= four + 2 else "進出後退"
    if four - pos >= 3:
        back = heads is not None and four > heads / 2
        if late is not None and late <= 3:
            return "後方伸びる" if back else "中位伸びる"
        return "後方から浮上" if back else "直線順位上昇"
    if four <= 3 and pos <= 3:
        return "前目好走"
    if pos >= four + 3:
        return "直線順位後退"
    if pos == 1:
        return "直線先着"
    if close:
        return "僅差"
    if heads is not None:
        return "後方追走" if four > heads / 2 else "中位追走"
    return "順位ほぼ維持" if abs(pos-four) <= 1 else None
