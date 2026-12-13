"""Prediction-time data quality audit; never alter a frozen forecast or use results."""
from collections.abc import Mapping
from math import isfinite
import re

KEY = "prediction_quality_v1"


def win_price(raw):
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, str):
        raw = raw.strip().removesuffix("倍").strip()
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", raw):
            return None
    try:
        v = float(raw)
        return v if isfinite(v) and v >= 1 else None
    except (TypeError, ValueError, OverflowError):
        return None


def audit_prices(rows):
    rows = list(rows)
    ids = [str(h.get("horse_no") or "") for h in rows]
    values = [win_price(h.get("odds_at_prediction")) for h in rows]
    missing = [n for n,v in zip(ids, values) if v is None]
    ones = [n for n,v in zip(ids, values) if v == 1]
    suspicious = bool(ones and missing) or (len(ones) >= 2 and 2 * len(ones) >= len(rows))
    valid_roster = bool(rows) and all(n.isdecimal() and int(n)>0 for n in ids) and len(set(ids)) == len(ids)
    status = ("unavailable" if not valid_roster or not any(v is not None for v in values)
              else "suspect" if suspicious else "partial" if missing else "complete")
    # This is completeness, not proof of pre-start observation or price freshness.
    eligible = status == "complete"
    return dict(status=status, expected=len(rows), valid_count=sum(v is not None for v in values),
                missing_horse_numbers=missing, one_odds_horse_numbers=ones,
                market_rank_eligible=eligible, ev_research_eligible=eligible,
                reason={"complete":"全頭の値あり・取得時刻は別途検証",
                        "partial":"予想時単勝の欠損あり",
                        "suspect":"1.0倍と欠損の混在、または1.0倍の多発",
                        "unavailable":"有効な予想時単勝または馬番情報なし"}[status])


def audit(race):
    from .model_b import KEY as model_b_key
    from .unified_marks_archive import display_packet
    rows = race.get("horses") or []
    if not isinstance(rows, list) or any(not isinstance(h, Mapping) for h in rows):
        rows = []
    odds = audit_prices(rows)
    b = race.get(model_b_key)
    if not isinstance(b, Mapping):
        model_b = dict(status="missing", reason="保存ファイルにModel Bの記録なし")
    else:
        status = b.get("status", "unknown")
        model_b = dict(status=status, reason=b.get("fallback_reason") or
                       ("保存済み" if status == "ready" else "欠落理由の記録なし"))
    packet = display_packet(race)
    mark_rows = packet.get("rows", [])
    axis = next((h for h in mark_rows if h.get("mark") == "◎"), None)
    group = ("unavailable" if packet.get("status") != "shadow" else
             "none" if axis is None else axis.get("axis") if axis.get("axis") in ("A","B") else "unknown")
    return dict(version=KEY, race_id=str(race.get("race_id") or ""), odds=odds,
                model_b=model_b, axis_group=group, forecast_version=packet.get("version"),
                forecast_origin=packet.get("origin"), forecast_recorded_at=packet.get("recorded_at"),
                scope="saved_prediction_inputs_only")


def attach(race):
    if KEY in race:
        return race
    return dict(race, **{KEY:audit(race)})
