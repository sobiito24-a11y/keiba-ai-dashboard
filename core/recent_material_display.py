"""Display-only factual combinations from dated, identity-matched recent runs.

The historical December 29 NAR sample is descriptive; these labels do not
alter the prediction, ranks, marks, probabilities, arrows or betting decisions.
"""
import re
from math import fsum
from .candidate_profile import day
from .past_clock_evidence import facts
from .past_corner_slots import observed
from .past_finish_margin import finish_margin
from .prediction_table_ui import number
from .running_evidence import _runs, _finish
from .youth_past_evidence import parse_head_count, positive_integer

SLOTS = (("run_latest", "前走"), ("run_middle", "2走前"), ("run_old", "3走前"))


def observed_runs(h, row):
    """Only use a unique dated past race, with its own matching display slot."""
    if row.get("withdrawn") or h.get("mode") not in ("jra", "nar"):
        return []
    if any("障" in str((h.get("race_context") or {}).get(k) or "")
           for k in ("surface", "race_name", "race_data", "distance_label")):
        return []
    runs = {r["label"]: r for r in _runs(h)}
    ids = [str(r.get("race_id") or "") for r in runs.values()]
    result = []
    for key, label in SLOTS:
        r = runs.get(label)
        if not r:
            continue
        rid = str(r.get("race_id") or "")
        finish = _finish(r.get("finish"))
        if (not re.fullmatch(r"20\d{10}", rid) or ids.count(rid) != 1
                or r.get("identity_conflict") or finish is None
                or finish != _finish(row.get(key + "_finish"))
                or day(r.get("date")) != day(row.get(key + "_date"))
                or "障" in str(r.get("surface") or "")):
            continue
        gap = finish_margin(r.get("finish_margin"), finish)
        if gap != finish_margin(row.get(key + "_margin"), finish):
            gap = None
        c = facts(r)
        slots = observed(r)
        # Explicit 1角 only. The initial position can be 2 or 3角 on
        # shorter courses, and an ambiguous last position is not 4角.
        first = slots[0] if slots else None
        four = slots[-1] if slots else c["past_corner4"]
        if r.get("past_corner_slots_conflict") or (r.get("past_corner_slots") is not None and slots is None):
            first = four = None
        heads = parse_head_count(r.get("past_head_count"), finish)
        if positive_integer(r.get("past_head_count")) is not None and heads is None:
            continue
        late = c["past_late3f_rank"]
        index = number(r.get("time_index"))
        if index != number(row.get(key)):
            index = None
        close = finish == 1 or (gap is not None and float(gap) <= .5)
        result.append(dict(close=close, front4=four is not None and four <= 3,
                           front1=first is not None and first <= 3,
                           rear4=heads is not None and four is not None and four > heads / 2,
                           late3=late is not None and late <= 3, index=index))
    return result


def raw_mean_ranks(view, cells):
    """True raw arithmetic 3-start mean, only if every active horse confirms all 3."""
    if (len(view) != len(cells) or len(view) < 5
            or {str(h["no"]) for h in view} != set(cells)
            or len({h.get("mode") for h in view}) != 1
            or any(r.get("withdrawn") for r in cells.values())):
        return {}
    values = {}
    for h in view:
        no = str(h["no"])
        runs = observed_runs(h, cells[no])
        if len(runs) != 3 or any(r["index"] is None for r in runs):
            return {}
        values[no] = fsum(r["index"]/3 for r in runs)
    return {no: 1 + sum(x > v for x in values.values()) for no, v in values.items()}


def material(h, row):
    """One short label and its precise factual basis, independent of today's mark."""
    runs = observed_runs(h, row)
    close = sum(r["close"] for r in runs)
    front = [r for r in runs if r["front4"] and r["close"] and r["late3"]]
    rank = row.get("compact_recent_raw_mean_rank")
    if len(front) >= 2:
        label, detail = f"4角前・末脚{len(front)}走", f"近3走中{len(front)}走で同じレース内の4角3番手以内・勝利または勝馬と0.5秒以内・上がり3F3位以内を確認。"
    elif close >= 2 and type(rank) is int and rank in (1,2,3):
        label, detail = f"僅差等{close}走・平均上位", f"近3走中{close}走が勝利または勝馬と0.5秒以内。当該馬を含む全頭の確認済み近3走生指数の算術平均が{rank}位（全頭3走必須・同値同順位）。"
    elif any(r["front1"] for r in front):
        label, detail = "1・4角前・末脚", "同じ過去走で明示1角と4角の両方が3番手以内、勝利または勝馬と0.5秒以内、上がり3F3位以内を確認。"
    elif front:
        label, detail = "4角前・末脚", "同じ過去走で4角3番手以内・勝利または勝馬と0.5秒以内・上がり3F3位以内を確認。1角は条件にしていません。"
    elif any(r["rear4"] and r["close"] and r["late3"] for r in runs):
        label, detail = "後方僅差・末脚", "同じ過去走で4角が当時の出走頭数の後半、勝利または勝馬と0.5秒以内、上がり3F3位以内を確認。"
    elif close >= 2:
        label, detail = f"勝・僅差{close}走", f"近3走中{close}走で勝利または勝馬と0.5秒以内を確認。"
    else:
        return None
    return label, detail + " 確認済みの過去走材料のみ。印・AI評価順・矢印・予測確率に影響しません。"


def guide():
    return ("総合評価の追加短評は確認済み近3走の参考材料を最大1つ表示。勝・僅差＝勝利または勝馬との差0.5秒以内、"
            "末脚＝当時の実測上がり3F順位3位以内、4角前＝4角3番手以内、1・4角前＝明示された1角・4角の両方が3番手以内、"
            "後方＝4角の順位が当時の出走頭数の後半。位置・着差・上がりは同じ過去走で確認し、未確認や矛盾を補いません。"
            "平均上位＝全頭の近3走生指数3値が確認できた場合のみ、算術平均3位以内（同値同順位）。"
            "2026/12/29地方53R・582頭の事後検証では、勝利・僅差2走以上の52/96頭が3着以内（54.2%）、"
            "明示1角と4角3番手以内・勝利または僅差・上がり3位以内を同一走で満たした25/48頭（52.1%）、"
            "4角前・勝利または僅差・上がり3位以内を別々の2走で満たした13/19頭（68.4%）、"
            "近3走生指数平均3位以内かつ勝利・僅差2走以上の37/54頭（68.5%）、"
            "無印馬に限った後方4角・勝利または僅差・上がり3位以内の7/19頭（36.8%）が3着以内。"
            "小標本の事後確認であり、中央・他日開催での再現や個別の好走確率を保証するものではありません。"
            "画面上の平均順位はさらに全頭3走確認を要件とするため、事後集計と表示対象が一致しない場合があります。")
