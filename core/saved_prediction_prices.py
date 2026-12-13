"""Restore only explicit, identity-checked saved prediction odds for display."""
from math import isfinite
from copy import deepcopy
from collections.abc import Mapping
import re


def restore_prediction_prices(result, race):
    from . import race_odds as odds
    from .independent_ai_html_odds import norm
    if getattr(result, "_race_odds_error", None):
        return False
    try:
        ident = odds.identity_from_result(result)
        if str(race.get("race_id")) != ident["race_id"] or race.get("race_mode") != ident["mode"]:
            return False
        state = odds.state_for(result)
        if any(q.get("prices") for q in state["saved"]):
            return False
        rows = race.get("horses") or []
        if not isinstance(rows, list) or any(not isinstance(h, Mapping) for h in rows):
            return False
        expected = {str(h["horse_no"]): norm(h["name"]) for h in ident["horses"]}
        actual = {str(int(h["horse_no"])): norm(h["horse_name"]) for h in rows}
        if len(actual) != len(rows) or actual != expected:
            return False
        prices = []
        for h in rows:
            raw = h.get("odds_at_prediction")
            if type(raw) not in (int, float, str):
                continue
            if isinstance(raw, str):
                raw = raw.strip().removesuffix("倍")
                if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", raw):
                    continue
            value = float(raw)
            if isfinite(value) and value >= 1:
                prices.append(dict(kind="win", horses=[int(h["horse_no"])], low=value, high=value))
        if not prices:
            return False
        q = odds.validate(dict(race_id=ident["race_id"], mode=ident["mode"],
            identities={str(h["horse_no"]):h["name"] for h in ident["horses"]},
            prices=prices, source="saved_prediction_horses", received_at=None, observed_at=None,
            price_status="saved_time_unknown"), ident)
        result._race_odds = dict(schema_version=1, saved=[q], history=deepcopy(state["history"]))
        return True
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return False
