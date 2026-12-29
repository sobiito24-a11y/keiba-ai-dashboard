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
