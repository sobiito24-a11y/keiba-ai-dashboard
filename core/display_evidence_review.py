"""Outcome-only research for frozen SABCD and dated reference evidence.

No prediction is modified. Missing results and missing evidence are never
counted as losses/negative evidence. Run on .keiba files with the validated
race_results_v1 overlay; incomplete fields are excluded, with coverage shown.
"""
from collections import Counter, defaultdict
from collections.abc import Mapping
from datetime import datetime
import math

from .display_evidence_snapshot import KEY
from .race_result_review import KEY as RESULT_KEY, validate, identity
from .sabcd_fixed_candidate import VERSION, grade as classify


def timestamp(value):
    try:
        d = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return d if d.tzinfo is not None else None
    except (TypeError, ValueError):
        return None


def _positive_int(value):
    try:
        n = float(value)
        return int(n) if not isinstance(value, bool) and math.isfinite(n) and n > 0 and n.is_integer() else None
    except (ValueError, TypeError, OverflowError):
        return None


def _number(value):
    try:
        n = float(value)
        return n if not isinstance(value, bool) and math.isfinite(n) else None
    except (ValueError, TypeError, OverflowError):
        return None


def group(row):
    same, exact = row.get("same_class_good"), row.get("exact_condition_good")
    if type(same) is not bool or type(exact) is not bool:
        return "未確認"
    return ("両方あり" if exact else "同級のみ") if same else ("同場同距離のみ" if exact else "両方なし")


def outcome_stats(rows):
    n = len(rows)
    return dict(n=n, win=sum(r["finish"] == 1 for r in rows),
                top2=sum(type(r["finish"]) is int and r["finish"] <= 2 for r in rows),
                top3=sum(type(r["finish"]) is int and r["finish"] <= 3 for r in rows))


def _summary(rows, keys):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in keys)].append(row)
    return [dict(zip(keys, k), **outcome_stats(v)) for k, v in sorted(groups.items())]


def _prestart_observation(display, horse_no, name, pred, post):
    from .game_ui_frames import normalize_name
    eligible = []
    for row in display.get("observations", []):
        if not isinstance(row, Mapping):
            continue
        t = timestamp(row.get("observed_at"))
        if (str(row.get("horse_no")) != horse_no or normalize_name(row.get("horse_name")) != name
                or str(row.get("race_id")) != str(display.get("race_id"))
                or row.get("mode") != pred.get("mode")
                or row.get("observation_phase") != "prestart" or not t or t >= post
                or any(row.get(k) != pred.get(k) for k in ("model_id", "model_hash", "input_hash"))):
            continue
        eligible.append((t, row))
    if not eligible:
        return {}
    return max(eligible, key=lambda x: x[0])[1]


def review(races):
    """All groups are separate by JRA/NAR; complete confirmed race fields only."""
    coverage = Counter()
    grades, evidence, corner = [], [], []
    models = defaultdict(list)
    pace = Counter()
    seen = set()
    for race in races:
        rid, mode, names = identity(race)
        if rid in seen:
            raise ValueError("Duplicate race: " + rid)
        seen.add(rid)
        coverage[mode, "races"] += 1
        debug = (race.get("prediction_result") or {}).get("debug_info") or {}
        pred = debug.get("independent_ai_v3") or {}
        post = timestamp((pred.get("input") or {}).get("post_time"))
        generated = timestamp(pred.get("generated_at"))
        development = debug.get("race_development_display") or {}
        dev_time = timestamp(development.get("generated_at"))
        p = development.get("pace_prediction")
        if post and dev_time and dev_time < post and str(development.get("race_id")) == rid and p in ("S", "M", "H"):
            pace[mode, str(development.get("source") or "未確認"), p] += 1
        if RESULT_KEY not in race:
            coverage[mode, "missing_result"] += 1
            continue
        result = validate(race, race[RESULT_KEY])
        runners = result["runners"]
        if (len(runners) != len(names) or any(r["finish"] is None for r in runners)
                or not {1, 2, 3}.issubset({r["finish"] for r in runners if type(r["finish"]) is int})):
            coverage[mode, "incomplete_result"] += 1
            continue
        coverage[mode, "complete_result"] += 1
        actual = {r["horse_no"]: r for r in runners
                  if r["finish"] not in ("取消", "除外")}
        display = race.get(KEY) or {}
        frozen = display.get("horses", [])
        # Match the frozen grade to the exact source packet and identity.
        # Old archives without display evidence are not silently regraded.
        by_no = {str(h.get("horse_no")): h for h in frozen}
        prestart = (post and generated and generated < post and pred.get("mode") == mode
                    and str(pred.get("race_id")) == rid and pred.get("origin") == "new_prediction"
                    and display.get("race_id") == rid and display.get("grade_version") == VERSION
                    and all(display.get(k) and display.get(k) == pred.get(k)
                            for k in ("model_id", "model_hash", "input_hash", "generated_at"))
                    and len(by_no) == len(frozen) == len(names))
        if prestart:
            for no, res in actual.items():
                h = by_no.get(no, {})
                from .game_ui_frames import normalize_name
                g = h.get("sabcd")
                f = h.get("classification") or {}
                try:
                    valid = (g in ("S","A","B","C","D")
                             and f.get("version") == VERSION
                             and f.get("status") == "display_v1_uncalibrated"
                             and classify(f.get("classification_value"), mode) == g
                             and normalize_name(h.get("horse_name")) == names[no])
                except (TypeError, ValueError):
                    valid = False
                if not valid:
                    coverage[mode, "unverified_grade"] += 1
                    continue
                base = dict(race_id=rid, mode=mode, grade=g, finish=res["finish"])
                grades.append(base)
                ob = _prestart_observation(display, no, names[no], pred, post)
                # Career-derived evidence requires a verified acquisition time;
                # dated past-run evidence observed before start is independent.
                career = ob.get("career") or {}
                if career.get("counts") and career.get("phase") != "prestart":
                    ob = dict(ob)
                    ob.pop("exact_condition_good", None)
                higher = ob.get("higher_class_good")
                evidence.append(dict(base, group=group(ob),
                                     higher="あり" if higher is True else "なし" if higher is False else "未確認"))
        else:
            coverage[mode, "no_verified_display"] += 1

        # Rank comparisons use the SAME complete field and exclude any
        # candidate list without a full-field rank. No odds or returns.
        hs = race["horses"]
        rank_sets = {}
        created = timestamp(race.get("prediction_created_at"))
        if post and created and created < post:
            rank_sets["pure"] = {str(h["horse_no"]): _positive_int(h.get("ability_rank")) for h in hs}
            # Formal membership is frozen separately from rescue marks.
            formal = {str(h["horse_no"]) for h in hs
                      if (h.get("resolved_mark") or {}).get("group") == "正式Top5"}
            if len(formal) == min(5, len(names)):
                rank_sets["formal"] = {n: 1 if n in formal else 6 for n in names}
        if post and generated and generated < post and pred.get("origin") == "new_prediction" and pred.get("mode") == mode and str(pred.get("race_id")) == rid:
            from .game_ui_frames import normalize_name
            ps = pred.get("horses") or []
            vals = {str(h["horse_no"]): _number(h.get("place")) for h in ps
                    if normalize_name(h.get("name")) == names.get(str(h["horse_no"]))}
            if set(vals) == set(names) and len(ps) == len(names) and all(v is not None and 0 <= v <= 1 for v in vals.values()):
                rank_sets["independent"] = {no: i for i, no in enumerate(sorted(vals, key=lambda n:(-vals[n],int(n))), 1)}
        b = race.get("model_b_prediction") or {}
        if (b.get("status") == "ready" and b.get("prestart_inputs_verified") is True
                and b.get("generated_before_start") is True and b.get("race_id") == rid
                and b.get("mode") == mode):
            rank_sets["model_b"] = {str(h["no"]): _positive_int(h.get("rank")) for h in b.get("horses", [])}
        # Pairwise complete-field cohort: do not compare differing race sets.
        usable = {k: v for k, v in rank_sets.items() if set(v) == set(names) and all(v.values())}
        winners = {n for n,r in actual.items() if r["finish"] == 1}
        podium = {n for n,r in actual.items() if type(r["finish"]) is int and r["finish"] <= 3}
        for a, va in usable.items():
            for bname, vb in usable.items():
                if a >= bname:
                    continue
                for model, ranks in ((a, va), (bname, vb)):
                    top = {n for n in actual if ranks[n] <= 5}
                    models[mode, a+" vs "+bname, model].append((len(winners & top), len(winners), len(podium & top), len(podium)))
        if post and dev_time and dev_time < post and str(development.get("race_id")) == rid:
            from .game_ui_frames import normalize_name
            for h in development.get("horses") or []:
                no = str(h.get("horse_no"))
                if no not in actual or normalize_name(h.get("horse_name")) != names[no]:
                    continue
                expected = _positive_int(h.get("corner4_rank"))
                observed = actual[no].get("corner4")
                if expected and observed and expected <= len(names):
                    corner.append(dict(mode=mode, source=str(h.get("corner4_source") or "未確認"),
                                       error=abs(expected-observed)))
    by_corner = defaultdict(list)
    for r in corner:
        by_corner[r["mode"],r["source"]].append(r["error"])
    return dict(
        coverage=[dict(mode=m, item=k, n=n) for (m,k),n in sorted(coverage.items())],
        grade=_summary(grades, ("mode","grade")),
        condition=_summary(evidence, ("mode","grade","group")),
        higher_class=_summary(evidence, ("mode","grade","higher")),
        model_comparison=[dict(mode=m,pair=p,model=k,races=len(v),
                               wins_captured=sum(x[0] for x in v),winners=sum(x[1] for x in v),
                               podium_captured=sum(x[2] for x in v),podium=sum(x[3] for x in v))
                          for (m,p,k),v in sorted(models.items())],
        pace_distribution=[dict(mode=m,source=s,pace=p,n=n) for (m,s,p),n in sorted(pace.items())],
        corner4=[dict(mode=m,source=s,n=len(v),mae=sum(v)/len(v),within2=sum(x<=2 for x in v))
                 for (m,s),v in sorted(by_corner.items())],
    )
