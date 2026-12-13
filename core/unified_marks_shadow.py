"""Read-only research marks from frozen pre-race snapshot; no market or outcome input."""
from collections.abc import Mapping
from math import isfinite
from numbers import Real

VERSION = "unified_marks_no_market_v2"
TRIAL_VERSION = "unified_marks_v3_research"


def _no(value):
    if isinstance(value, bool):
        raise ValueError("invalid horse number")
    s = str(value)
    if not s.isdecimal() or int(s) <= 0:
        raise ValueError("invalid horse number")
    return int(s)


def _index(rows):
    result = {}
    for row in rows:
        if not isinstance(row, Mapping):
            raise ValueError("invalid horse row")
        no = _no(row.get("horse_no"))
        if no in result:
            raise ValueError("duplicate horse number")
        result[no] = row
    return result


def _prob(value):
    if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value) or not 0 <= value <= 1:
        raise ValueError("missing or invalid model probability")
    return float(value)


def _order(scores):
    return sorted(scores, key=lambda no: (-scores[no], no))


def research_marks(race, *, trial=False):
    """Return separate research data; never modify the input or consult odds/results."""
    version = TRIAL_VERSION if trial else VERSION
    try:
        mode = race.get("race_mode")
        if mode not in ("jra", "nar"):
            raise ValueError("unsupported race mode")
        h = _index(race.get("horses") or [])
        mobile = race.get("mobile_snapshot") or {}
        independent = _index((mobile.get("independent_ai_v3") or {}).get("horses") or [])
        axis = _index((mobile.get("axis_confidence_v2") or {}).get("horses") or [])
        if len(h) < 3 or set(h) != set(independent):
            raise ValueError("incomplete model roster")
        for no in h:
            name = h[no].get("horse_name")
            other = independent[no].get("name")
            if not name or name != other:
                raise ValueError("horse name mismatch")
            if no in axis and axis[no].get("horse_name") not in (None, name):
                raise ValueError("axis name mismatch")
        p = {no: _prob(row.get(mode + "_win_probability")) for no, row in h.items()}
        i = {no: _prob(independent[no].get("win")) for no in h}
        ps, ins = sum(p.values()), sum(i.values())
        if ps <= 0 or ins <= 0 or not isfinite(ps) or not isfinite(ins):
            raise ValueError("zero or invalid probability sum")
        fo, io = _order(p), _order(i)
        mixed = _order({no: p[no] / ps + i[no] / ins for no in h})
        def rank(no):
            value = h[no].get("current_evaluation_rank")
            return value if isinstance(value, Real) and not isinstance(value, bool) and isfinite(value) else float("inf")
        old = sorted((no for no in h if h[no].get("mark") in ("◎", "○")),
                     key=lambda no: (("◎", "○").index(h[no]["mark"]), rank(no), no))
        if len(old) > 2 or len({h[no]["mark"] for no in old}) != len(old):
            raise ValueError("ambiguous saved primary marks")
        candidate_set = set(list(dict.fromkeys(old + io[:2] + mixed))[:5])
        candidates = [no for no in mixed if no in candidate_set]
        if trial:
            place = {no: _prob(independent[no].get("place")) for no in h}
            total = sum(place.values())
            if total <= 0 or not isfinite(total):
                raise ValueError("invalid independent place sum")
            if mode == "jra":
                ip = _order({no: i[no] / ins + place[no] / total for no in h})
                candidates = list(dict.fromkeys(ip[:3] + old + ip))[:5]
            else:
                all3 = _order({no: p[no] / ps + i[no] / ins + place[no] / total for no in h})
                candidates = [no for no in all3 if no in candidate_set]
        first = candidates[0]
        axis_ok = axis.get(first, {}).get("axis_confidence") in ("A", "B")
        if mode == "jra":
            # A/B is necessary, not sufficient: independent disagreement prevents a lone axis.
            axis_ok = axis_ok and first in io[:3]
        rows = []
        for pos, no in enumerate(candidates):
            mark = (("◎", "○", "▲", "△", "△") if axis_ok else ("○", "▲", "△", "△", "△"))[pos]
            if mark == "△" and no in io[:2] and no not in old and no not in fo[:5] and (not trial or pos == len(candidates)-1):
                mark = "☆"
            reasons = []
            if no in old:
                reasons.append("保存済み◎○の評価を保持")
            if no in io[:2]:
                reasons.append("独立AI上位")
            if no in fo[:5]:
                reasons.append("正式確率上位")
            if trial:
                reasons.append("独立AI勝率・馬券内参考値を併用" if mode == "jra" else "現行5頭を3系統で再比較")
            if not reasons:
                reasons.append("両AIの比較候補")
            rows.append(dict(no=no, name=h[no]["horse_name"], mark=mark,
                             reasons=reasons, axis=axis.get(no, {}).get("axis_confidence") or "未確認"))
        if trial:
            for priority, row in enumerate(rows, 1):
                row["priority"] = priority
        return dict(version=version, status="shadow", mode=mode, race_id=str(race.get("race_id") or ""),
                    prediction_created_at=race.get("prediction_created_at"), axis_selected=bool(axis_ok),
                    rows=rows)
    except (ValueError, TypeError, AttributeError, KeyError) as exc:
        return dict(version=version, status="unavailable", reason=str(exc), rows=[])


def annotate_lineup(view, forecast):
    """Attach one display-only mark per verified horse; never alter old marks."""
    rows = list(view)
    try:
        marked = {str(row["no"]): row for row in forecast["rows"]}
        names = {str(h["no"]): h["name"] for h in rows}
        valid = (forecast["status"] == "shadow" and len(names) == len(rows)
                 and len(marked) == len(forecast["rows"])
                 and 0 < len(marked) <= 5
                 and all(names.get(no) == row["name"] and row["mark"] in ("◎","○","▲","△","☆")
                         for no,row in marked.items()))
    except (KeyError, TypeError, AttributeError):
        valid, marked = False, {}
    out = []
    for horse in rows:
        row = marked.get(str(horse.get("no")), {}) if valid else {}
        out.append(dict(horse, unified_mark_display={
            "status": "ready" if valid else "unavailable",
            "mark": row.get("mark", ""),
            "reason": "・".join(row.get("reasons", [])),
            "axis_selected": bool(forecast.get("axis_selected")) if valid else False,
        }))
    return out


MARK_ORDER = {"◎": 1, "○": 2, "▲": 3, "△": 4, "☆": 5}


def mark_order(horse, *, withdrawn=False):
    packet = horse.get("unified_mark_display") or {}
    if withdrawn or packet.get("status") != "ready":
        return None
    return MARK_ORDER.get(packet.get("mark"))


def lineup_mark_status(view, cells=None):
    """Distinguish no main pick from missing model input and withdrawn runners."""
    if not view or not all("unified_mark_display" in h for h in view):
        return None
    if not all(h["unified_mark_display"].get("status") == "ready" for h in view):
        return "unavailable"
    return "axis" if any(mark_order(h, withdrawn=bool((cells or {}).get(str(h.get("no")), {}).get("withdrawn"))) == 1
                         for h in view) else "no_axis"
