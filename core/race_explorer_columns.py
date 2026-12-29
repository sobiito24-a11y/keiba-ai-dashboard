"""Typed, read-only cells for the normal all-runner comparison table.

The browser may sort and filter these values, but they are never prediction
inputs.  In particular ranks are saved ranks, prices come from the existing
race-wide odds overlay, and absent values remain JSON null rather than zero.
"""
from collections.abc import Mapping
from math import isfinite
import re
import unicodedata

from .final_candidate_selection import formal_score
from .race_condition_index_display import condition_cell, display_facts
from .decision_evidence import body_range_label, existing_negative_evidence
from .race_explorer_common import material_text
from .ai_evaluation_memo import evaluation_memo


_MISSING = frozenset(("", "—", "―", "－", "-", "未取得", "不明", "対象外",
                      "データなし", "未計算", "none", "nan", "nat", "<na>",
                      "inf", "+inf", "-inf", "infinity", "+infinity", "-infinity"))
_RUNS = (("run_old", "3走前"), ("run_middle", "2走前"), ("run_latest", "前走"))


def _past_finish(value):
    """Only show a saved prior result; never treat an index as a finish."""
    label = _text(value)
    if label is None:
        return None
    match = re.fullmatch(r"([1-9]\d?)(?:\.0)?(?:着)?", label)
    if match:
        return str(int(match.group(1))) + "着"
    if label in ("中止", "競走中止", "失格", "取消", "除外", "降着"):
        return label
    return None


def _past_class(run, mode=None):
    """Display a saved past-race class without upgrading an unknown result.

    NAR class subdivisions are not interchangeable: C29, C2九 and C2九組
    remain exactly as published in the saved source, rather than collapsing
    them all to C2. This is a read-only label, not a model class input.
    """
    raw = _text(run.get("class_raw"))
    race_name = _text(run.get("race_name"))
    venue = _text(run.get("venue"))
    from .class_index_context import JRA_VENUES, NAR_CLASSES, display_past_class
    if venue in NAR_CLASSES and any(re.search(r"Jpn", _text(run.get(k)) or "", re.I) for k in ("class_raw","class_grade_raw","race_name","official_class_label")):
        parsed=display_past_class(run)
        if parsed and parsed["kind"]=="grade" and parsed["grade"].startswith("JPN"):
            return "Jpn"+parsed["grade"][-1]
    if venue in JRA_VENUES or mode == "jra":
        parsed=display_past_class(run)
        if parsed:
            if parsed["kind"] in ("grade","jump_grade"):
                return ("Jpn"+parsed["grade"][-1]) if parsed["grade"].startswith("JPN") else parsed["grade"]
            if parsed["kind"]=="jra_flat" and len(parsed["classes"])==1:
                return parsed["classes"][0]
            return parsed["raw"]
    if mode == "nar":
        if (run.get("official_class_source") == "nar_official_horse_history" or run.get("source") == "nar_official_horse_history") and _text(run.get("official_class_label")):
            return _text(run.get("official_class_label"))
        from .nar_past_class_display import official_class
        label, _ = official_class(run)
        if label:
            return label
    if not venue or not (raw or race_name or _text(run.get("class_grade_raw"))):
        return None
    if mode == "nar":
        from .nar_past_class_display import display_class
        label, _ = display_class(run)
        if label:
            return label
        # Explicit A/B/C classes with numeric or kanji subdivisions.
        # Preserve the matched token verbatim, including a trailing 組.
        # E.g. C29, C2九, C2九組, C2-9組, C2 9組, B1, 2歳三組.
        class_pattern = (
            r"(?<![A-Za-z0-9])"
            r"[ABC](?:[1-9]\d?|[一二三四五六七八九十百]+)"
            r"(?:\s*[-ー－‐−]\s*[一二三四五六七八九十百\d]+|\s+[1-9]\d?|[一二三四五六七八九十百]+)?"
            r"(?:\s*組)?"
            r"(?![A-Za-z0-9])"
        )
        age_pattern = r"(?<!\d)[23]歳\s*[-ー－]?\s*[一二三四五六七八九十百\d]+\s*(?:組)?"
        # Prefer explicit class tokens in the dated archive; race names may
        # contain only a sponsor name and must not be treated as class facts.
        for evidence in (raw, race_name):
            if not evidence:
                continue
            # Normalize full-width racecard digits while retaining precise
            # numeric/kanji division labels and their group suffix.
            normalized = unicodedata.normalize("NFKC", evidence)
            found = re.search(class_pattern, normalized)
            if found:
                return found.group(0).strip()
            found = re.search(age_pattern, normalized)
            if found:
                return found.group(0).strip()
    from .newspaper_v2_enrichment import conservative_class
    found = conservative_class(dict(
        race_name=raw or race_name, venue=venue, surface=_text(run.get("surface")),
        race_grade=_text(run.get("class_grade_raw")),
    ))
    label = found.get("class_label_v2")
    return _text(label) if label not in (None, "不明") else None


def _trend_context(runs, classes):
    """Compare saved race conditions, never infer transfer or ability change."""
    from .class_index_context import JRA_VENUES, NAR_CLASSES, parse_class
    venues = [unicodedata.normalize("NFKC", str(r.get("venue") or "")).strip().removesuffix("競馬場").removeprefix("J") for r in runs]
    modes = ["中央" if v in JRA_VENUES else "地方" if v in NAR_CLASSES else None for v in venues]
    if "中央" in modes and "地方" in modes:
        if all(modes):
            sequence = [m for i,m in enumerate(modes) if i == 0 or m != modes[i-1]]
            if len(sequence) == 2:
                return "→".join(sequence)
        return "中央・地方混在"
    surfaces = []
    distances = []
    for r in runs:
        surface = unicodedata.normalize("NFKC", str(r.get("surface") or "")).strip()
        surfaces.append({"芝":"芝","ダ":"ダ","ダート":"ダ","障":"障","障害":"障"}.get(surface))
        distance = unicodedata.normalize("NFKC", str(r.get("distance") or "")).strip().removesuffix("m")
        distances.append(int(distance) if distance.isdecimal() and int(distance)>0 else None)
    if len(set(v for v,m in zip(venues,modes) if m)) > 1:
        return "競馬場変更"
    if len(set(x for x in surfaces if x)) > 1 or len(set(x for x in distances if x)) > 1:
        return "馬場・距離変更"
    parsed = [parse_class(v,c) if c else None for v,c in zip(venues,classes)]
    signatures = [tuple(p[k] for k in ("kind","classes","groups","age","flags","grade")) for p in parsed if p]
    if len(set(signatures)) > 1:
        return "クラス変更"
    if not all(modes) or not all(surfaces) or not all(distances) or not all(parsed):
        return "条件未確認"
    return None


def _mapping(item):
    return item if isinstance(item, Mapping) else {}


def _number(item):
    if isinstance(item, bool):
        return None
    try:
        result = float(item)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if isfinite(result) else None


def _integer(item, minimum=1, maximum=None):
    result = _number(item)
    if result is None or not result.is_integer() or result < minimum:
        return None
    return int(result) if maximum is None or result <= maximum else None


def _text(item):
    if item is None or isinstance(item, (bool, Mapping, list, tuple, set)):
        return None
    result = str(item).strip()
    return None if result.casefold() in _MISSING else result


def _material(item):
    values = item if isinstance(item, (list, tuple)) else (item,)
    result = [clean for value in values
              if (raw := _text(value)) and (clean := _text(material_text(raw)))]
    return " / ".join(result) or None


def _compact_class_attention(value):
    """Only shorten the wide-table label; preserve dated source details.

    In this column the class/finish is obviously from the previous race.
    E.g. '昇級 · 前走 C1組 2着' -> '昇級 · C1組 2着'.
    """
    label = _text(value)
    if label is None:
        return None
    return label.replace("前走情報未取得", "情報未取得").replace("前走 ", "", 1)


def _spec(key, label, kind, **extra):
    return dict(key=key, label=label, type=kind, **extra)


def columns(view, *, review=False):
    """Return the comparison schema, with training present only for JRA.

    Paired ranks remain independently sortable/filterable but share the value
    cell in the table rather than consuming another horizontal column.

    A numeric historical-index column also has a ``text_key`` pointing to its
    saved condition/date text.  This permits condition searches without
    converting the numeric sort or index range into a lexical comparison.
    """
    jra = bool(view and _mapping(view[0]).get("mode") == "jra")
    result = [
        _spec("user", "自分の✓", "boolean"),
        _spec("frame", "枠番", "number"), _spec("no", "馬番", "number"),
        _spec("name", "馬名・性齢", "text"), _spec("age", "性齢", "text", table_hidden=True),
        _spec("running_late_count", "末脚（回数）", "number", table_hidden=True),
        _spec("running_front_count", "先行粘り（回数）", "number", table_hidden=True),
        _spec("jockey", "騎手・複勝率", "text"),
        _spec("jockey_place_rate", "騎手複勝率", "number", table_hidden=True),
        _spec("jockey_sample_size", "騎手対象走数", "number", table_hidden=True),
        _spec("odds", "オッズ単複", "number"),
        _spec("place_odds", "複勝", "number"),
        _spec("popularity", "人気", "rank"),
        # Formal pre-race rank, not research SABCD and not pure ability.
        # NAR rows without an actual formal score remain unavailable.
        _spec("rank", "旧正式順位（比較用）", "rank", table_hidden=True),
        _spec("ability", "純能力", "number", rank_key="ability_rank"),
        _spec("current_trend", "近走指数推移（参考）", "text", table_hidden=True),
        _spec("condition_attention", "クラス", "text"),
        _spec("exact_condition_status", "条件", "text"),
        _spec("ability_rank", "純能力順位", "rank", table_hidden=True),
        _spec("current_form_rank", "現在能力順（試験）", "rank", table_hidden=True),
        _spec("current_form_review", "近走再確認（参考）", "text", table_hidden=True),
        _spec("distance", "距離指数", "number", rank_key="distance_rank"),
        _spec("distance_rank", "距離順位", "rank", table_hidden=True),
        _spec("course", "コース指数", "number", rank_key="course_rank"),
        _spec("course_rank", "コース順位", "rank", table_hidden=True),
    ]
    # Keep JRA opponent evidence in the research projection, not the wide table.
    if jra:
        position = next(i for i, spec in enumerate(result) if spec["key"] == "ability_rank") + 1
        result.insert(position, _spec("frozen_review", "JRA相手比較", "text", table_hidden=True))
        result.append(_spec("frozen_review_reason", "研究チェック根拠", "text", table_hidden=True))
    if jra:
        # All-career course records are only shown when an actual saved
        # newspaper Performance row matches the current course exactly.
        insert_at = next(i for i, spec in enumerate(result) if spec["key"] == "course_rank") + 1
        result.insert(insert_at, _spec("career_course", "同コース全戦績", "text"))
    # One weight column for both JRA and NAR, shown beside odds in the visible table.
    # Only the read-only evidence source differs by race mode.
    result.insert(
        next(i for i, spec in enumerate(result) if spec["key"] == "popularity") + 1,
        _spec("jra_body_weight" if jra else "nar_body_weight", "馬体重", "number"))
    if not jra:
        # Keep the NAR hybrid research score available to filters/details, not in the wide table.
        # It never alters the formal model or the saved pure-ability values.
        position = next(i for i, spec in enumerate(result) if spec["key"] == "ability")
        result.insert(position, _spec("nar_hybrid_score", "今回評価", "number", rank_key="nar_hybrid_rank", table_hidden=True))
        result.insert(position + 1, _spec("nar_hybrid_rank", "今回評価順位", "rank", table_hidden=True))
        result.append(_spec("nar_hybrid_reason", "今回評価の根拠", "text", table_hidden=True))
    # New read-only column: no impact on existing saved marks or ranking.
    at = next(i for i, spec in enumerate(result) if spec["key"] == "ability_rank") + 1
    result.insert(at, _spec("class_attention", "前走クラス", "text"))
    # One visible research grade: the weight/class shadow model.
    # The old 8-feature grade is retained only as hidden audit data.
    result.insert(at + 1, _spec("research_sabcd", "SABCD", "grade", options=["S", "A", "B", "C", "D"]))
    result.append(_spec("independent_ai_points", "独立AI点（研究）", "number"))
    result.append(_spec("unified_trial_points", "新統合AI点（試験）", "number"))
    result.append(_spec("unified_trial_rank", "新統合AI順位（試験）", "rank", table_hidden=True))
    result.append(_spec("research_sabcd_old", "旧研究SABCD", "text", table_hidden=True))
    result.append(_spec("class_attention_reason", "クラス・重賞根拠", "text", table_hidden=True))
    result.append(_spec("research_sabcd_reason", "研究SABCDの根拠", "text", table_hidden=True))
    result.append(_spec("research_sabcd_score", "統合相対強度（非確率）", "number", table_hidden=True))
    result.append(_spec("unified_sabcd_rank", "統合研究順位", "rank", table_hidden=True))
    result.append(_spec("independent_ai_rank", "独立AI順", "rank", table_hidden=True))
    result.append(_spec("unified_sabcd_status", "統合評価の取得状況", "text", table_hidden=True))
    result.append(_spec("research_sabcd_weight_class_score", "斤量クラスモデル値", "number", table_hidden=True))
    result.append(_spec("research_sabcd_weight_class_normalized", "全頭合計調整参考値", "number", table_hidden=True))
    result.append(_spec("research_sabcd_weight_class_reason", "斤量クラス研究版の根拠", "text", table_hidden=True))
    result.append(_spec("research_sabcd_sort", "研究SABCD順", "number", table_hidden=True))
    # Opt-in sortable research projection; never a second visible headline grade.
    result.append(_spec("research_fusion_rank", "研究統合順位（未校正）", "rank", table_hidden=True))
    result.append(_spec("research_positioning_label", "研究・馬券候補", "text", table_hidden=True))
    result.append(_spec("research_positioning_reason", "候補の根拠と注意", "text", table_hidden=True))
    result.append(_spec("research_suitability_label", "6項目の適性注目", "text", table_hidden=True))
    result.append(_spec("research_suitability_reason", "適性注目の根拠", "text", table_hidden=True))
    result.append(_spec("research_index_rescue_label", "指数適性再点検（研究）", "text", table_hidden=True))
    result.append(_spec("research_index_rescue_reason", "指数適性再点検の根拠", "text", table_hidden=True))
    # A/B/C/D remains untouched. Archive-backed C hypothesis is hidden audit.
    result.append(_spec("research_current_eval_c_candidate", "今回評価C補正候補（研究）", "boolean", table_hidden=True))
    result.append(_spec("research_current_eval_c_reason", "今回評価C補正候補の根拠", "text", table_hidden=True))
    result.append(_spec("research_current_eval_c_conflict", "近走状態の保存材料矛盾", "boolean", table_hidden=True))
    result.append(_spec("ai_memo", "AI評価メモ", "text"))
    for key, label in (("star", "同場同距離指数"), ("away", "別場同距離指数")):
        if key == "star" or any(_number(condition_cell(_mapping(horse), key).get("value")) is not None for horse in view or ()):
            result.extend((_spec(key, label, "number", rank_key=key + "_rank"),
                           _spec(key + "_rank", label + "順位", "rank", table_hidden=True)))
    result.extend([
        *(_spec(key, label, "number", text_key=key + "_condition")
          for key, label in _RUNS),
        _spec("average", "3走平均", "number"),
        _spec("maximum", "★最高指数", "number"),
        _spec("style", "脚質・位置", "text"),
        _spec("corner", "4角想定", "rank"),
        _spec("layoff_history", "休み明け実績（70日以上）", "text"),
        _spec("rest_days", "間隔", "number", unit="日"),
    ])
    if jra:
        result.append(_spec("training", "調教", "grade", options=["A", "B", "C", "D"]))
    result.extend((
        _spec("weight", "今回斤量", "number", unit="kg"),
        _spec("weight_delta", "前走比", "number", unit="kg"),
        _spec("jockey_change", "騎手変更", "text"),
        _spec("prior_class_context", "前走歴・会場/クラス", "text"),
        _spec("record_venue", "同競馬場実績", "text"),
        _spec("record_distance", "同距離実績", "text"),
        _spec("record_venue_distance", "同競馬場・同距離実績", "text"),
        _spec("record_turn", "同馬場・同回り実績", "text", table_hidden=True),
        # Keep full material data available to filters and horse detail,
        # but restore the compact table: show materials only on horse selection.
        _spec("materials", "判断材料", "text", table_hidden=True),
    ))
    # Reading-first racing-paper layout: compare horses and their expected
    # positions before examining detailed historical conditions. The original
    # scalar cells, hidden rank filters, past-run metrics and audit details
    # remain intact; this only sets visible table order and column grouping.
    # The separate place-odds field stays filterable while the table presents
    # win/place in a single column.
    visible_keys = (
        "user", "frame", "no", "name", "odds", "popularity",
        ("jra_body_weight" if jra else "nar_body_weight"),
        "ability", "jockey", "style",
        *(("training",) if jra else ()),
        "distance", "course", "star", "record_venue", "record_distance", "record_venue_distance",
        "run_old", "run_middle", "run_latest", "average", "maximum",
        "rest_days", "layoff_history", "weight", "weight_delta", "prior_class_context",
        "class_attention", "ai_memo", "research_sabcd", "independent_ai_points", "unified_trial_points",
    )
    # Live comparison: retain popularity in saved records and the audit/review
    # schema, but omit its table column and place the current grade beside ability.
    if not review:
        live_keys = [key for key in visible_keys if key not in ("popularity", "research_sabcd")]
        for key in ("record_venue_distance", "class_attention"):
            live_keys.remove(key)
        at = live_keys.index("ability")
        live_keys[at:at+1] = ["research_sabcd", "ability", "record_venue_distance"]
        live_keys.extend(("condition_attention", "class_attention"))
        visible_keys = tuple(live_keys)
    visible = set(visible_keys)
    existing = {spec["key"]: spec for spec in result}
    if len(existing) != len(result) or not visible.issubset(existing):
        raise ValueError("比較表の列定義が不完全です")
    # Same-condition index is visible; away index remains optional/filterable.
    for spec in result:
        if spec["key"] not in visible:
            spec["table_hidden"] = True
    return [existing[key] for key in visible_keys] + [
        spec for spec in result if spec["key"] not in visible
    ]


def _metric(horse, metrics, key):
    """Read the existing metric cell; an explicit missing cell stays missing."""
    cell = _mapping(metrics.get(key)) if key in metrics else _mapping(horse.get(key))
    if key == "ability" and key not in metrics:
        cell = dict(value=horse.get("ability"), rank=horse.get("ability_rank"))
    index = _number(cell.get("value"))
    return index, _integer(cell.get("rank")) if index is not None else None


def _a_values(horse):
    # The normal route receives A.  If a research projection is accidentally
    # passed here, copied B scores must not become the A column values.
    if horse.get("active_model") == "B":
        model_a = _mapping(horse.get("model_a"))
        score = (_number(horse.get("candidate_formal_score"))
                 if "candidate_formal_score" in horse else _number(model_a.get("score")))
        rank = _integer(model_a.get("rank"))
        return score, None if horse.get("mode") == "nar" and score is None else rank
    try:
        score = _number(formal_score(horse))
    except (TypeError, ValueError, OverflowError):
        score = None
    rank = _integer(horse.get("rank"))
    # NAR may retain a reference display rank below Top5. It does not attest to
    # a formal score/rank, and must never be shown as such in the normal UI.
    return score, None if horse.get("mode") == "nar" and score is None else rank


def _reference_score(horse):
    saved = _mapping(horse.get("reference_score"))
    return _number(saved.get("value")) if horse.get("mode") == "nar" and saved.get("kind") == "reference" else None


def _record_text(facts):
    raw = facts.get("condition_records")
    return {item.get("key"): _text(item.get("counts_text") or item.get("text")) for item in raw
            if isinstance(item, Mapping) and isinstance(item.get("key"), str)} if isinstance(raw, (list, tuple)) else {}


def _place_range(raw):
    """Only accept an explicitly supplied place-odds range; never infer it from win odds."""
    if not isinstance(raw, str):
        return (None, None)
    label = raw.strip().replace("～", "〜").replace("−", "〜").replace("-", "〜")
    if re.fullmatch(r"\d+(?:\.\d+)?", label):
        n = _number(label)
        return (n, n) if n is not None and n >= 1 else (None, None)
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*〜\s*(\d+(?:\.\d+)?)", label)
    if not match:
        return (None, None)
    lo, hi = (_number(v) for v in match.groups())
    return (lo, hi) if lo is not None and hi is not None and 1 <= lo <= hi else (None, None)


def _verified_independent(independent, unified, *, maximum=None):
    """Return only the saved, matched independent projection; never legacy values."""
    rank = _integer(independent.get("rank"), maximum=maximum)
    score = _number(independent.get("score"))
    grade = independent.get("grade")
    if (independent.get("source_model_id") != "independent_ai_v3_20261012_beta1"
            or independent.get("version") != "independent-ai-sabcd-shadow-20261120-v1"
            or grade not in ("S", "A", "B", "C", "D")
            or grade != unified.get("grade") or rank is None
            or rank != _integer(unified.get("rank"))
            or unified.get("retro") is not False
            or score is None or not 0 <= score <= 1):
        return None, None, None
    return grade, rank, score


def records(view, *, detail=False, career=False):
    """Return horse-number keyed JSON scalar cells without changing the view.

    ``user`` is deliberately false for every row.  The browser replaces that
    one cell with its separate manual-selection set.  No AI membership/mark is
    serialized here and no rank is calculated from scores or odds.
    """
    result = {}
    # Mirror the trial panel's all-runner validity check. A partial or
    # mismatched packet never becomes a new integrated score.
    trial_rows = {}
    for raw in view or ():
        h = _mapping(raw)
        t = _mapping(h.get("unified_no_class_trial"))
        p = _number(t.get("score"))
        rank = _integer(t.get("rank"))
        no = _integer(h.get("no"))
        if (t.get("version") != "unified-no-class-trial-20261202-v1"
                or t.get("status") != "research_only_uncalibrated"
                or p is None or not 0 <= p <= 1 or rank is None or no is None or no in trial_rows):
            trial_rows = {}
            break
        trial_rows[no] = (p, rank)
    if (len(trial_rows) <= 3 or len(trial_rows) != len(view or ())
            or {rank for p, rank in trial_rows.values()} != set(range(1, len(trial_rows)+1))
            or abs(sum(p for p, rank in trial_rows.values()) - 3) > 1e-7):
        trial_rows = {}
    for raw in view or ():
        horse = _mapping(raw)
        no = str(horse.get("no", ""))
        facts = display_facts(horse)
        metrics = _mapping(facts.get("metrics")) or _mapping(horse.get("final_metrics"))
        sort = _mapping(horse.get("sort_values"))
        prices = _number(sort.get("odds") if "odds" in sort else horse.get("odds"))
        # Partial batches and withdrawals have explicit null overlay cells;
        # never revive an older raw horse price or a guessed popularity rank.
        odds = prices if prices is not None and prices > 0 else None
        # The overlay always sets explicit sort_values keys, including None
        # for missing quotes. Never resurrect the saved/older place price.
        parsed_place_low, parsed_place_high = _place_range(horse.get("place_odds"))
        place_low = _number(sort["place_odds_low"]) if "place_odds_low" in sort else parsed_place_low
        place_high = _number(sort["place_odds_high"]) if "place_odds_high" in sort else parsed_place_high
        explicitly_withdrawn = isinstance(horse.get("odds"), str) and horse.get("odds") == "取消・除外"
        if (place_low is None or place_high is None or
                not 1 <= place_low <= place_high or explicitly_withdrawn):
            place_low = place_high = None
        popularity = _integer(sort.get("popularity") if "popularity" in sort else horse.get("popularity"))
        score, rank = _a_values(horse)
        ability, ability_rank = _metric(horse, metrics, "ability")
        distance, distance_rank = _metric(horse, metrics, "distance")
        course, course_rank = _metric(horse, metrics, "course")
        star, star_rank = _metric(horse, {"star": condition_cell(horse, "star")}, "star")
        away, away_rank = _metric(horse, {"away": condition_cell(horse, "away")}, "away")
        condition = _record_text(facts)
        plus, caution = _material(facts.get("plus")), _material(facts.get("caution"))
        materials = " / ".join(label + text for label, text in (
            ("プラス：", plus), ("注意：", caution)) if text) or None
        grade = _text(facts.get("training"))
        grade = grade if grade in ("A", "B", "C", "D") and horse.get("mode") == "jra" else None
        current_weight = _number(facts.get("current_weight"))
        mode_jra = horse.get("mode") == "jra"
        body = _mapping(horse.get("jra_body_weight_research" if mode_jra else "nar_body_weight_research"))
        body_kg = _integer(body.get("current_kg"), minimum=250, maximum=750)
        raw_change = body.get("change_kg")
        body_delta = (_integer(abs(raw_change), minimum=0, maximum=99)
                      if isinstance(raw_change, int) and not isinstance(raw_change, bool) else None)
        if body_delta is not None and raw_change < 0:
            body_delta = -body_delta
        paired_low = _integer(body.get("paired_min_kg"), minimum=250, maximum=750)
        paired_high = _integer(body.get("paired_max_kg"), minimum=250, maximum=750)
        paired_scope = ("取得元の連対時実績（JRA直近4走）" if mode_jra else "取得元の連対時実績") if paired_low is not None and paired_high is not None and paired_low <= paired_high else None
        paired_count = _integer(body.get("paired_count"), minimum=0)
        if paired_scope is None:
            prior = _mapping(_mapping(facts.get("decision_evidence")).get("saved_paired_weights")) or _mapping(facts.get("saved_paired_weights"))
            lo = _integer(prior.get("low"), minimum=250, maximum=750)
            hi = _integer(prior.get("high"), minimum=250, maximum=750)
            count = _integer(prior.get("count"))
            paired_low, paired_high = (lo, hi) if lo is not None and hi is not None and lo <= hi and count else (None, None)
            paired_count = count
            paired_scope = "近3走・保存実績" if paired_low is not None else None
        class_attention = _mapping(_mapping(horse.get("profile")).get("class_attention"))
        sabcd = _mapping(horse.get("research_sabcd"))
        sabcd_trial = _mapping(horse.get("research_sabcd_weight_class"))
        unified = _mapping(horse.get("unified_sabcd"))
        independent = _mapping(horse.get("independent_ai_sabcd"))
        fusion = _mapping(horse.get("research_formal_sabcd_fusion"))
        positioning = _mapping(horse.get("research_positioning"))
        suitability = _mapping(horse.get("research_suitability_attention"))
        index_review = _mapping(horse.get("research_index_rescue"))
        current_eval_review = _mapping(horse.get("research_current_eval_c_floor"))
        trial_tier = sabcd_trial.get("grade") if sabcd_trial.get("grade") in ("S", "A", "B", "C", "D") else None
        _, ai_rank, ai_score = _verified_independent(
            independent, unified, maximum=None if detail else len(view))
        from .sabcd_fixed_candidate import display_grade
        merged_tier = display_grade(horse) if ai_rank is not None else None
        fixed = _mapping(horse.get("sabcd_fixed_candidate")) if merged_tier else {}
        tier = sabcd.get("grade") if sabcd.get("grade") in ("S", "A", "B", "C", "D") else None
        # Use the existing saved, horse-matched jockey audit, never a new estimate.
        jockey_audit = _mapping(_mapping(_mapping(horse.get("candidate_evidence")).get("audit")).get("jockey"))
        jockey_name = _text(facts.get("current_jockey", horse.get("jockey")))
        previous_jockey = _text(facts.get("previous_jockey"))
        from .jockey_positive import identity
        matched_jockey = (bool(jockey_name) and identity(jockey_name) ==
                          identity(jockey_audit.get("current_jockey_name")))
        jockey_n = _integer(jockey_audit.get("current_jockey_sample_size"), minimum=0) if matched_jockey else None
        jockey_rate = _number(jockey_audit.get("current_jockey_place_rate")) if matched_jockey else None
        if jockey_n is None or jockey_n == 0 or jockey_rate is None or not 0 <= jockey_rate <= 100:
            jockey_rate = None
        from .running_evidence import summarize as running_summary
        running = running_summary(horse)
        item = dict(
            running_late_count=running["late_count"] if running["late_n"] else None,
            running_front_count=running["front3"] if running["pos_n"] else None,
            running_late_n=running["late_n"], running_front_n=running["pos_n"],
            user=False, frame=_integer(horse.get("frame"), maximum=8),
            no=_integer(horse.get("no")), name=_text(horse.get("name")),
            age=_text(horse.get("age")),
            jockey=jockey_name, previous_jockey=previous_jockey,
            jockey_place_rate=jockey_rate, jockey_sample_size=jockey_n,
            jockey_stat_condition=_text(jockey_audit.get("jockey_stat_condition")) if matched_jockey else None,
            odds=odds, place_odds=place_low, place_odds_high=place_high,
            popularity=popularity, score=score, rank=rank,
            body_range_status=body_range_label(body_kg, paired_low, paired_high, paired_count),
            recent_paired_count=_integer(_mapping(facts.get("decision_evidence")).get("recent_paired_count"), minimum=0, maximum=3),
            recent_finish_count=_integer(_mapping(facts.get("decision_evidence")).get("recent_finish_count"), minimum=0, maximum=3),
            saved_body_weight=_text(_mapping(facts.get("decision_evidence")).get("saved_body_weight_label")),
            nar_body_weight=body_kg if not mode_jra else None,
            jra_body_weight=body_kg if mode_jra else None,
            nar_body_weight_change=body_delta if not mode_jra else None,
            jra_body_weight_change=body_delta if mode_jra else None,
            nar_body_weight_change_label=_text(body.get("change_label")) if not mode_jra else None,
            jra_body_weight_change_label=_text(body.get("change_label")) if mode_jra else None,
            nar_body_weight_min=paired_low if not mode_jra else None,
            jra_body_weight_min=paired_low if mode_jra else None,
            nar_body_weight_max=paired_high if not mode_jra else None,
            jra_body_weight_max=paired_high if mode_jra else None,
            nar_body_weight_paired_scope=paired_scope if not mode_jra else None,
            jra_body_weight_paired_scope=paired_scope if mode_jra else None,
            nar_body_weight_paired_count=paired_count if not mode_jra else None,
            jra_body_weight_paired_count=paired_count if mode_jra else None,
            nar_body_weight_prestart=(body.get("prestart_observed") is True) if not mode_jra else False,
            jra_body_weight_prestart=(body.get("prestart_observed") is True) if mode_jra else False,
            nar_body_weight_observed_at=_text(body.get("retrieved_at")) if not mode_jra else None,
            jra_body_weight_observed_at=_text(body.get("retrieved_at")) if mode_jra else None,
            ability=ability, ability_rank=ability_rank,
            class_attention=None,
            class_attention_reason=_text(class_attention.get("reason")),
            ai_memo=evaluation_memo(horse),
            research_sabcd=merged_tier,
            research_positioning_label=_text(positioning.get("label")),
            research_positioning_reason=_text(positioning.get("reason")),
            research_suitability_label=_text(suitability.get("label")),
            research_suitability_reason=_text(suitability.get("reason")),
            research_index_rescue_label=_text(index_review.get("label")),
            research_index_rescue_reason=_text(index_review.get("reason")),
            research_current_eval_c_candidate=current_eval_review.get("candidate") is True,
            research_current_eval_c_reason=_text(current_eval_review.get("reason")),
            research_current_eval_c_conflict=current_eval_review.get("form_conflict") is True,
            research_sabcd_score=_number(unified.get("strength")),
            research_fusion_rank=_integer(fusion.get("rank")),
            research_sabcd_reason=("中央・地方別の新SABCD。発走前の保存モデル値を全頭整合して分類（未校正）。" if merged_tier else "新SABCD未取得。旧評価による代用なし。"),
            research_sabcd_provisional=fixed.get("low_grade_provisional") is True,
            unified_sabcd_rank=_integer(unified.get("rank")),
            independent_ai_rank=ai_rank,
            independent_ai_sabcd_score=ai_score,
            independent_ai_points=ai_score * 100 if ai_score is not None else None,
            unified_trial_points=(trial_rows[_integer(horse.get("no"))][0] * 100
                                  if _integer(horse.get("no")) in trial_rows else None),
            unified_trial_rank=(trial_rows[_integer(horse.get("no"))][1]
                                if _integer(horse.get("no")) in trial_rows else None),
            unified_sabcd_status=("暫定・評価根拠不足" if fixed.get("low_grade_provisional") is True else "発走前確認済み・未校正") if merged_tier else "未取得",
            # Historical 8-feature model stays available for auditing only.
            research_sabcd_old=tier,
            research_sabcd_weight_class=trial_tier,
            research_sabcd_weight_class_score=_number(sabcd_trial.get("score")),
            research_sabcd_weight_class_normalized=_number(sabcd_trial.get("normalized_score")),
            research_sabcd_weight_class_reason=_text(sabcd_trial.get("reason")),
            research_sabcd_notes=_text("・".join(sabcd.get("notes") or ())),
            # Active independent grade comes from the archived pre-start forecast;
            # do not leak the retro flag from an unrelated legacy model.
            research_sabcd_retro=(unified.get("retro") is True if horse.get("independent_ai_sabcd")
                                  else sabcd_trial.get("retro") is True),
            research_sabcd_sort={"S": 1, "A": 2, "B": 3, "C": 4, "D": 5}.get(merged_tier),
            nar_hybrid_score=_number(horse.get("nar_hybrid_score")) if horse.get("mode") == "nar" else None,
            nar_hybrid_rank=_integer(horse.get("nar_hybrid_rank")) if horse.get("mode") == "nar" else None,
            nar_hybrid_reason=_text(horse.get("nar_hybrid_reason")) if horse.get("mode") == "nar" else None,
            frozen_review=_text(horse.get("frozen_review_label")),
            frozen_review_reason=_text(horse.get("frozen_review_reason")),
            career_course=(
                "-".join(str(int(horse["jra_career_current_course"][key]))
                         for key in ("wins", "seconds", "thirds", "other"))
                if (horse.get("mode") == "jra"
                    and isinstance(horse.get("jra_career_current_course"), Mapping)
                    and all(isinstance(horse["jra_career_current_course"].get(key), int)
                            for key in ("wins", "seconds", "thirds", "other")))
                else None
            ),
            distance=distance, distance_rank=distance_rank,
            course=course, course_rank=course_rank,
            star=star, star_rank=star_rank, away=away, away_rank=away_rank,
            reference_score=_reference_score(horse),
            average=_number(metrics.get("average")), maximum=_number(_mapping(horse.get("condition_index_display")).get("maximum", metrics.get("maximum"))),
            style=_text(metrics.get("style", horse.get("style"))),
            start_rank=_integer(horse.get("start_rank")),
            corner=_integer(metrics.get("corner", horse.get("corner"))),
            rest_days=_integer(facts.get("rest_days"), minimum=0), training=grade,
            weight=current_weight if current_weight is not None and current_weight > 0 else None,
            weight_delta=_number(facts.get("weight_delta")),
            jockey_change=_text(facts.get("jockey_change")),
            layoff_history=_text(_mapping(facts.get("decision_evidence")).get("layoff_history")),
            prior_class_context=_text(_mapping(facts.get("decision_evidence")).get("prior_class_context")),
            record_venue=condition.get("venue"),
            record_distance=condition.get("surface_distance"),
            record_venue_distance=condition.get("venue_distance"), record_turn=None, materials=materials,
            rest_label=_text(facts.get("rest_label")),
            weight_label=_text(facts.get("weight_label")),
            weight_delta_label=_text(facts.get("weight_delta_label")),
            plus=plus, caution=caution,
            existing_negative_evidence=existing_negative_evidence(horse),
            odds_label=_text(horse.get("odds_label")),
            odds_source=_text(horse.get("odds_source")),
            odds_time=_text(horse.get("odds_time")),
            odds_received_at=_text(horse.get("odds_received_at")),
            withdrawn=isinstance(horse.get("odds"), str) and horse.get("odds") == "取消・除外",
        )
        raw_runs = facts.get("runs")
        if not isinstance(raw_runs, (list, tuple)):
            raw_runs = metrics.get("runs")
        runs = {run.get("label"): run for run in raw_runs if isinstance(run, Mapping)} if isinstance(raw_runs, (list, tuple)) else {}
        from .class_index_context import class_display_evidence, run_relation_description, _day
        class_evidence = class_display_evidence(horse) if career else None
        current_class = class_evidence["current"] if class_evidence else None
        cutoff = _day((horse.get("race_context") or {}).get("race_date") or (horse.get("race_context") or {}).get("date"))
        notes = _mapping(horse.get("jra_past_short_notes")) if horse.get("mode") == "jra" else {}
        for key, label in _RUNS:
            run = _mapping(runs.get(label))
            # Date-gated explorer facts are the only permitted historical source.
            # When evidence is absent, keep the index/finish/class independent.
            from .past_finish_margin import finish_margin, short_note
            item[key + "_note"] = short_note(run.get("past_short_note")) or _text(notes.get(label))
            item[key + "_newspaper_comment"] = (short_note(run.get("past_newspaper_comment"))
                if cutoff and _day(run.get("date")) and _day(run.get("date")) < cutoff
                and not run.get("past_newspaper_comment_conflict") else None)
            item[key + "_margin"] = finish_margin(run.get("finish_margin"), run.get("finish"))
            from .past_clock_evidence import facts as clock_facts, historical_jra
            item[key+"_historical_jra"]=historical_jra(run)
            if cutoff and _day(run.get("date")) and _day(run.get("date")) < cutoff:
                item.update({key+"_"+k:v for k,v in clock_facts(run).items()})
                from .clock_reference_display import reference as clock_reference
                if item.get(key+"_finish_time"):
                    item[key+"_clock_reference"] = clock_reference(run,cutoff)
            item[key] = _number(run.get("time_index"))
            item[key + "_condition"] = _text(run.get("condition"))
            item[key + "_date"] = _text(run.get("date"))
            item[key + "_finish"] = _past_finish(run.get("finish"))
            item[key + "_class"] = _past_class(run, mode=horse.get("mode"))
            if career:
                item[key + "_relation"] = run_relation_description(run,current_class,cutoff)
            from .nar_past_class_display import official_class
            item[key + "_class_source"] = official_class(run)[1] if horse.get("mode") == "nar" else None
            item[key + "_is_maximum"] = run.get("is_maximum") is True and item[key] is not None
        # The summary uses the exact same class as the latest-run cell.
        # Do not revive sponsor titles or inferred classes from old attention labels.
        item["class_attention"] = item["run_latest_class"]
        values = [item.get(k) for k in ("run_old", "run_middle", "run_latest")]
        dates = [item.get(k+"_date") for k in ("run_old", "run_middle", "run_latest")]
        from .candidate_profile import day
        parsed_dates = [day(d) for d in dates]
        item["current_trend"] = None
        item["current_trend_direction"] = None
        item["current_trend_context"] = None
        if (all(v is not None for v in values) and all(parsed_dates)
                and parsed_dates[0] < parsed_dates[1] < parsed_dates[2]
                and all(re.fullmatch(r"[1-9][0-9]?着", item.get(k+"_finish") or "") for k in ("run_old", "run_middle", "run_latest"))):
            a,b,c = values
            direction = ("横ばい" if a==b==c else "指数上昇" if a<=b<=c
                         else "指数下降" if a>=b>=c else "指数変動")
            context = _trend_context([runs[label] for _,label in _RUNS],
                                     [item[k+"_class"] for k,_ in _RUNS])
            item["current_trend_direction"] = direction
            item["current_trend_context"] = context
            item["current_trend"] = direction + ("／"+context if context else "")+"（未補正）"
        item["condition_attention"] = None
        item["condition_attention_note"] = None
        item["exact_condition_status"] = None
        if career:
            from .career_condition_records import display_cells
            item.update(display_cells(horse))
            item["recent_class_results"] = class_evidence["rows"]
            item["condition_attention"] = class_evidence["label"]
            item["condition_attention_note"] = class_evidence["note"]
            signals = class_evidence["signals"]
            example = signals[0]["example"] if signals else None
            item["condition_attention_example"] = (
                f'{example["class_label"]}・{example["finish"]}着'
                if example and example.get("class_label") and example.get("finish") is not None else None)
            from .condition_evidence import exact_condition_positive, exact_condition_status
            item["exact_condition_label"], item["exact_condition_note"] = exact_condition_positive(horse)
            item["exact_condition_status"], item["exact_condition_status_note"] = exact_condition_status(horse)
            item["current_class_label"] = current_class["raw"] if current_class else None
            item["class_comparison_version"] = class_evidence["version"]
        result[no] = item
    from .current_form_display import annotate
    return annotate(result)
