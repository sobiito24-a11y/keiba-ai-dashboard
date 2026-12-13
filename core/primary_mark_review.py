"""Frozen primary-mark review and optional coverage research; no odds or results."""
from datetime import datetime, timezone
from .unified_marks_shadow import _index, _prob, _order

KEY = "primary_mark_review_v1"


def build(race):
    from .unified_marks_archive import display_packet
    packet = display_packet(race)
    base = dict(version=KEY, race_id=str(race.get("race_id") or ""),
                mode=race.get("race_mode"), forecast_version=packet.get("version"),
                forecast_origin=packet.get("origin"), forecast_recorded_at=packet.get("recorded_at"),
                prediction_created_at=race.get("prediction_created_at"),
                scope="research_only")
    try:
        if packet.get("status") != "shadow":
            raise ValueError("統一印未算出")
        mode = race.get("race_mode")
        if mode not in ("jra", "nar"):
            raise ValueError("主催区分不明")
        h = _index(race.get("horses") or [])
        ind = _index((race.get("mobile_snapshot", {}).get("independent_ai_v3") or {}).get("horses") or [])
        if set(h) != set(ind) or any(h[n].get("horse_name") != ind[n].get("name") for n in h):
            raise ValueError("独立AIの全頭照合不一致")
        scores = {key: {n: _prob(row.get(key)) for n, row in ind.items()} for key in ("win", "place")}
        scores["formal"] = {n: _prob(row.get(mode + "_win_probability")) for n, row in h.items()}
        if any(sum(s.values()) <= 0 for s in scores.values()):
            raise ValueError("参考値不足")
        ranks = {key: {n: i for i, n in enumerate(_order(s), 1)} for key, s in scores.items()}
        rows = packet["rows"]
        axis = next((row for row in rows if row["mark"] == "◎"), None)
        group = axis.get("axis") if axis else "none"
        group = group if group in ("A", "B", "none") else "unknown"
        def describe(row):
            n = row["no"]
            return dict(no=n, name=row["name"], mark=row["mark"],
                        independent_win_rank=ranks["win"][n],
                        independent_place_rank=ranks["place"][n],
                        formal_win_rank=ranks["formal"][n])
        primary = [describe(row) for row in rows if row["mark"] in ("◎", "○", "▲")]
        top_three = [describe(row) for row in rows[:3]]
        # Preserve every official candidate, even in small fields. Added horses
        # are research-only; no change to official marks or betting selections.
        n = len(h)
        target = max(len(rows), min(10, n - 2, max(5, (7*n+9)//10)))
        selected = {row["no"] for row in rows}
        extra = [dict(no=k, name=h[k]["horse_name"], independent_place_rank=ranks["place"][k])
                 for k in _order(scores["place"]) if k not in selected][:target-len(rows)]
        return dict(base, status="ready", axis_group=group, primary=primary,
                    top_three=top_three, field=n, coverage_target=target,
                    coverage_base=[row["no"] for row in rows], coverage_extra=extra,
                    coverage_rule="ceil_70pct_max10_preserve_official_min2_unmarked_when_possible")
    except (ValueError, TypeError, AttributeError, KeyError, IndexError) as exc:
        return dict(base, status="unavailable", reason=str(exc))


def attach(race, origin="legacy_recomputed"):
    if KEY in race:
        return race
    return dict(race, **{KEY: dict(build(race), review_origin=origin,
                                  review_recorded_at=datetime.now(timezone.utc).isoformat())})


def display_review(race):
    """Only expose a review tied to the same frozen forecast; never recompute."""
    from .unified_marks_archive import display_packet
    review = race.get(KEY)
    packet = display_packet(race)
    if not isinstance(review, dict) or any(review.get(k) != v for k, v in {
        "version": KEY, "race_id": str(race.get("race_id") or ""),
        "mode": race.get("race_mode"), "prediction_created_at": race.get("prediction_created_at"),
        "forecast_version": packet.get("version"), "forecast_origin": packet.get("origin"),
        "forecast_recorded_at": packet.get("recorded_at"),
    }.items()):
        return {"status": "unavailable"}
    if (review.get("status") != "ready" or packet.get("status") != "shadow"
            or review.get("review_origin") not in ("new_prediction", "legacy_recomputed")
            or not review.get("review_recorded_at")):
        return {"status": "unavailable"}
    try:
        rows = packet["rows"]
        primary = [(x["no"], x["name"], x["mark"]) for x in review["primary"]]
        expected = [(x["no"], x["name"], x["mark"]) for x in rows if x["mark"] in ("◎","○","▲")]
        names = {int(h["horse_no"]): h["horse_name"] for h in race["horses"]}
        extra = review["coverage_extra"]
        ids = review["coverage_base"] + [x["no"] for x in extra]
        if (primary != expected or review["coverage_base"] != [x["no"] for x in rows]
                or len(ids) != len(set(ids)) or len(ids) != review["coverage_target"]
                or any(names.get(x["no"]) != x["name"] for x in extra)):
            return {"status": "unavailable"}
        return review
    except (KeyError, TypeError, ValueError):
        return {"status": "unavailable"}
