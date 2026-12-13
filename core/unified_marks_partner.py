"""JRA partner-mark trial. Fixed primary marks, no market/result inputs."""
from collections.abc import Mapping
from copy import deepcopy
from datetime import date
import re

from .unified_marks_shadow import _index, _prob, _order, research_marks

VERSION = "unified_marks_jra_partners_v1"


def _distance(value):
    match = re.fullmatch(r"\s*(\d+)\s*m?\s*", str(value))
    return int(match.group(1)) if match else None


def _surface(value):
    value = str(value)
    return value[0] if value.startswith(("芝", "ダ")) else None


def _date(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def exact_evidence(history, race):
    day, distance, surface = _date(race.get("date")), _distance(race.get("distance")), _surface(race.get("surface"))
    venue = race.get("venue")
    if not day or not distance or not surface or not venue or not isinstance(history, list):
        return False
    for run in history:
        if not isinstance(run, Mapping):
            continue
        past = _date(run.get("date"))
        if not past or past >= day:
            continue
        finish = re.fullmatch(r"\s*([123])\s*着?\s*", str(run.get("finish")))
        if finish and run.get("venue") == venue and _distance(run.get("distance")) == distance and _surface(run.get("surface")) == surface:
            return True
    return False


def research_partner_marks(race, baseline=None):
    """Return candidate only; caller controls adoption and immutable storage."""
    if race.get("race_mode") != "jra":
        return dict(version=VERSION, status="not_applicable", rows=[])
    try:
        base = research_marks(race) if baseline is None else baseline
        if base.get("status") != "shadow" or base.get("mode") != "jra" or base.get("race_id") != str(race.get("race_id") or "") or base.get("prediction_created_at") != race.get("prediction_created_at"):
            raise ValueError("baseline unavailable or mismatched")
        h = _index(race.get("horses") or [])
        m = race.get("mobile_snapshot") or {}
        ind = _index((m.get("independent_ai_v3") or {}).get("horses") or [])
        mh = _index(m.get("horses") or [])
        axis = _index((m.get("axis_confidence_v2") or {}).get("horses") or [])
        if len(h) < 5 or set(h) != set(ind) or set(h) != set(mh):
            raise ValueError("incomplete roster")
        if any(h[n].get("horse_name") != ind[n].get("name") or not h[n].get("horse_name") for n in h):
            raise ValueError("name mismatch")
        if any(mh[n].get("horse_name", mh[n].get("name")) != h[n]["horse_name"] for n in h):
            raise ValueError("history name mismatch")
        fixed_rows = [deepcopy(x) for x in base["rows"] if x.get("mark") in ("◎", "○")]
        fixed = [x["no"] for x in fixed_rows]
        if [x["mark"] for x in fixed_rows] != (["◎", "○"] if base.get("axis_selected") else ["○"]):
            raise ValueError("invalid primary marks")
        if any(n not in h or x["name"] != h[n]["horse_name"] for x,n in zip(fixed_rows,fixed)):
            raise ValueError("baseline names mismatch")
        w = {n:_prob(ind[n].get("win")) for n in h}
        p = {n:_prob(ind[n].get("place")) for n in h}
        ws, ps = sum(w.values()), sum(p.values())
        if ws <= 0 or ps <= 0:
            raise ValueError("missing probability sum")
        po = _order(p)
        ip = _order({n:w[n]/ws+p[n]/ps for n in h})
        alpha = next(n for n in ip if n not in fixed)
        rest = [n for n in po if n not in fixed and n != alpha][:4-len(fixed)]
        base_set = set(fixed+[alpha]+rest)
        pool = [n for n in po if n not in base_set and exact_evidence(mh[n].get("recent_races"),race)]
        rescue = pool[0] if pool else None
        if rescue is not None:
            rest = rest[:-1]
        def row(n, mark, reason):
            return dict(no=n,name=h[n]["horse_name"],mark=mark,reasons=[reason],axis=axis.get(n,{}).get("axis_confidence") or "未確認")
        rows = fixed_rows+[row(alpha,"▲","独立AI勝率・馬券内参考値を併用")]+[row(n,"△","独立AI馬券内参考値上位") for n in rest]
        if rescue is not None:
            rows.append(row(rescue,"☆","同場同距離・同馬場の過去3着以内"))
        if len(rows)!=5 or len({r["no"] for r in rows})!=5:
            raise ValueError("invalid candidate count")
        return dict(version=VERSION,status="shadow",mode="jra",race_id=str(race.get("race_id") or ""),prediction_created_at=race.get("prediction_created_at"),axis_selected=bool(base["axis_selected"]),rows=rows)
    except (ValueError, TypeError, AttributeError, KeyError, StopIteration, IndexError) as exc:
        return dict(version=VERSION,status="unavailable",reason=str(exc),rows=[])
