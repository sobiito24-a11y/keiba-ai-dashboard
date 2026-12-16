"""Every normal table cell can be sorted/filtered without predicting anew."""
from copy import deepcopy
import json

import pytest

from core.race_explorer_columns import columns, records


def horse(no="7", mode="jra"):
    return dict(
        no=no, name="保存馬", mode=mode, frame=3, age="牝4", jockey="今回騎手",
        candidate_formal_score=92.123456789, rank="3", ability="83.7", ability_rank="2",
        distance=dict(value=70.3, rank=5), course=dict(value=65.1, rank=7),
        mark="◎", formal_member=True, score="9.9", internal_score=-999,
        style="差", corner=9, odds="13.6", popularity=6,
        sort_values=dict(odds=13.6, popularity=6),
        odds_time="2026-10-22 14:00", odds_received_at="2026-10-22 14:01",
        odds_source="manual HTML", odds_label="発走前の観測値",
        explorer_facts=dict(
            current_jockey="今回騎手", current_weight=56.0, weight_delta=-1.0,
            weight_label="56kg", weight_delta_label="−1kg", jockey_change="前走騎手 → 今回騎手",
            rest_days=21, rest_label="中2週", training="A",
            metrics=dict(ability=dict(value=83.7, rank=2), distance=dict(value=70.3, rank=5),
                         course=dict(value=65.1, rank=7), average=70.1, maximum=93.2),
            runs=[dict(label=label, time_index=index, condition=condition, date=date,
                       is_maximum=peak) for label, index, condition, date, peak in (
                           ("前走", 71, "京都・芝1800m・右", "2026-10-01", False),
                           ("3走前", 46, "東京・芝1600m・左", "2026-08-01", False),
                           ("2走前", 93.2, "東京・芝1600m・左", "2026-09-01", True))],
            condition_records=[dict(key=key, text=text) for key, text in (
                ("venue", "京都（芝・ダート通算）：1戦1回3着以内（近3走の範囲）"),
                ("surface_distance", "芝1800m：1戦1回3着以内（近3走の範囲）"),
                ("venue_distance", "京都芝1800m：1戦1回3着以内（近3走の範囲）"))],
            plus=["○ 保存済みの好材料", "指数の根拠"], caution="△ 保存済みの注意材料"),
    )


@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_schema_covers_every_comparison_cell_and_has_no_ai_mark_or_membership(mode):
    view=[horse(mode=mode)]
    specs=columns(view)
    keys=[item["key"] for item in specs]
    assert len(keys)==len(set(keys))
    assert next(s for s in specs if s["key"] == "popularity").get("table_hidden")
    assert not next(s for s in columns(view, review=True) if s["key"] == "popularity").get("table_hidden")
    assert next(s for s in specs if s["key"] == "independent_ai_rank")["label"] == "独立AI順"
    visible = [spec["key"] for spec in specs if not spec.get("table_hidden")]
    assert visible == [
        "user", "frame", "no", "name", "odds",
        ('jra_body_weight' if mode == 'jra' else 'nar_body_weight'),
        "research_sabcd", "ability", "record_venue_distance", "jockey", "style",
        *(['training'] if mode == 'jra' else []),
        "distance", "course", "star", "record_venue", "record_distance",
        "run_old", "run_middle", "run_latest", "average", "maximum",
        "rest_days", "layoff_history", "weight", "weight_delta", "prior_class_context",
        "ai_memo", "independent_ai_points", "unified_trial_points", "condition_attention", "class_attention",
    ]
    if mode == "nar":
        assert "nar_hybrid_score" in keys and "nar_hybrid_rank" in keys
        assert "nar_form_rank" not in keys and "frozen_review" not in keys
    else:
        assert "nar_hybrid_score" not in keys
    assert all(spec["table_hidden"] for spec in specs[len(visible):])
    assert keys[keys.index("run_old"):keys.index("run_old")+5]==[
        "run_old", "run_middle", "run_latest", "average", "maximum"]
    assert ("training" in keys)==(mode=="jra")
    assert all(item["type"] in ("number", "rank", "text", "grade", "boolean") for item in specs)
    assert not set(keys).intersection(("score", "reference_score", "mark", "formal_member", "candidate", "pickup", "focus_label"))
    assert {"record_venue", "record_distance", "record_venue_distance", "materials"}.issubset(keys)
    assert all(key not in visible for key in ("away", "corner", "career_course", "place_odds", "jockey_change"))
    assert ("training" in visible) == (mode == "jra")
    if mode == "jra":
        assert visible.index("training") == visible.index("style") + 1
    assert any(spec["key"]=="odds" and spec["label"]=="オッズ単複" for spec in specs)
    record=records(view)["7"]
    assert record["popularity"] == 6
    assert all(key in record for key in keys)
    assert all(record[item["text_key"]] for item in specs if "text_key" in item)
    if mode=="jra":
        assert next(item for item in specs if item["key"]=="training")["options"]==["A", "B", "C", "D"]
    else:
        assert record["training"] is None


def test_projection_uses_saved_exact_numbers_and_dated_run_labels_without_mutation():
    view=[horse(),horse("2")]
    before=deepcopy(view)
    cells=records(view)
    item=cells["7"]
    assert item["user"] is False
    assert (item["frame"],item["no"],item["score"],item["rank"])==(3,7,92.123456789,3)
    assert (item["ability"],item["ability_rank"])==(83.7,2)
    assert (item["distance"],item["distance_rank"],item["course"],item["course_rank"])==(70.3,5,65.1,7)
    assert [item[key] for key in ("run_old","run_middle","run_latest")]==[46,93.2,71]
    assert item["run_old_condition"]=="東京・芝1600m・左"
    assert item["run_latest_date"]=="2026-10-01"
    assert not item["run_old_is_maximum"] and item["run_middle_is_maximum"]
    assert (item["average"],item["maximum"],item["rest_days"],item["weight_delta"])==(70.1,93.2,21,-1)
    assert item["jockey_change"]=="前走騎手 → 今回騎手"
    assert "芝・ダート通算" in item["record_venue"]
    assert "近3走の範囲" in item["record_distance"]
    assert "保存済みの好材料" in item["materials"] and "保存済みの注意材料" in item["materials"]
    assert not any(mark in item["materials"] for mark in "◎○▲✔△✓")
    json.dumps(cells,allow_nan=False)
    assert view==before
    cells["7"]["score"]=-100
    assert view==before


@pytest.mark.parametrize("bad", [None, "未取得", "—", "nan", "NaN", "Infinity", float("inf"), -float("inf"), True, {"value":7}, 10**1000])
def test_unknown_or_invalid_numeric_cells_are_json_null_never_zero(bad):
    h=horse()
    h.update(candidate_formal_score=bad,rank=bad,frame=bad,corner=bad,popularity=bad,odds=bad)
    h["sort_values"].update(odds=bad,popularity=bad)
    facts=h["explorer_facts"]
    facts.update(current_weight=bad,weight_delta=bad,rest_days=bad)
    facts["metrics"].update(average=bad,maximum=bad,ability=dict(value=bad,rank=bad))
    for run in facts["runs"]:
        run["time_index"]=bad
    item=records([h])["7"]
    for key in ("score","rank","frame","corner","popularity","odds","place_odds","place_odds_high","weight","weight_delta","rest_days",
                "average","maximum","ability","ability_rank","run_old","run_middle","run_latest"):
        assert item[key] is None,key
    assert not item["run_middle_is_maximum"]
    json.dumps(item,allow_nan=False)


def test_zero_and_negative_indices_keep_their_meaning_and_ranks_are_not_recomputed():
    h=horse()
    h["explorer_facts"]["metrics"].update(ability=dict(value=-2.5,rank=12),distance=dict(value=0,rank=18),
                                        course=dict(value=1,rank=1.5),average=0,maximum=-1)
    h["explorer_facts"].update(weight_delta=0,rest_days=0)
    result=records([h])["7"]
    assert (result["ability"],result["ability_rank"],result["distance"],result["distance_rank"])==(-2.5,12,0,18)
    assert result["course_rank"] is None
    assert result["average"]==result["weight_delta"]==result["rest_days"]==0
    assert result["maximum"]==-1


def test_partial_odds_or_withdrawal_cannot_revive_stale_saved_price_or_popularity():
    h=horse()
    h.update(odds="13.6",popularity=None)
    h["sort_values"].update(odds=None,popularity=None)
    result=records([h])["7"]
    assert result["odds"] is None and result["popularity"] is None
    h["popularity"]=6  # An explicit null observation must also win over stale rank text.
    assert records([h])["7"]["popularity"] is None
    assert result["odds_time"]=="2026-10-22 14:00"
    assert result["odds_received_at"]=="2026-10-22 14:01"
    h["odds"]="取消・除外"
    result=records([h])["7"]
    assert result["withdrawn"] and result["odds"] is None
    h.pop("sort_values")
    h.update(odds="4.2",popularity=None)
    result=records([h])["7"]
    assert result["odds"]==4.2 and result["popularity"] is None


def test_explicit_missing_formal_score_never_uses_reference_or_research_b_score():
    h=horse()
    h.update(candidate_formal_score=None,reference_score=dict(kind="reference",value=99),score=99)
    assert records([h])["7"]["score"] is None
    h.update(active_model="B",score=999,rank="1",internal_score=999,
             model_a=dict(score=92.123456789,rank="3"),model_b=dict(score=999,rank=1))
    assert records([h])["7"]["score"] is None
    assert records([h])["7"]["rank"]==3
    h["candidate_formal_score"]=92.123456789
    assert records([h])["7"]["score"]==92.123456789


def test_missing_malformed_display_substructures_stay_renderable_and_uninvented():
    h=dict(no="1",name="</script>保存馬",mode="jra",explorer_facts={
        "metrics":"bad", "runs":"bad", "condition_records":None,"training":"X"},
        final_metrics="bad",sort_values=None)
    before=deepcopy(h)
    item=records([h])["1"]
    assert item["name"]=="</script>保存馬"  # Escaping belongs to HTML/JSON renderer.
    assert all(item[key] is None for key in ("score","ability","distance","maximum","run_old","record_venue","training"))
    assert h==before
    assert records([])=={} and len(columns([]))>=30


def test_malformed_optional_peak_and_condition_metadata_do_not_hide_the_field():
    import pandas as pd
    h=horse()
    h["explorer_facts"]["condition_records"].append(dict(key=[],text="壊れた条件キー"))
    h["explorer_facts"]["runs"][0]["is_maximum"]=pd.NA
    h["odds"]=pd.NA
    item=records([h])["7"]
    assert item["run_latest"]==71 and not item["run_latest_is_maximum"]
    assert item["record_venue_distance"].startswith("京都芝1800m：1戦1回")
    assert item["score"]==92.123456789
    assert not item["withdrawn"]
    json.dumps(item,allow_nan=False)


def test_removed_final_and_reference_scores_are_not_available_as_columns():
    h=horse(mode="nar")
    h["reference_score"]=dict(kind="reference",value=91.9)
    labels=[spec["label"] for spec in columns([h])]
    assert "NAR最終評価スコア" not in labels
    assert "参考スコア（正式評価外）" not in labels
    assert "純能力" in labels and "コース指数" in labels
    assert "今回評価" in labels
    assert "NAR前走参考順位" not in labels
    assert "NAR見直し" not in labels
    assert records([h])["7"]["reference_score"]==91.9  # audit data preserved


def test_nar_hybrid_is_read_only_typed_and_has_reason_audit():
    h = horse(mode="nar")
    h.update(nar_hybrid_score=91.35, nar_hybrid_rank=1,
             nar_hybrid_reason="同会場近距離+2.6 / 実4角と着順+2.3")
    before = deepcopy(h)
    row = records([h])["7"]
    assert (row["nar_hybrid_score"], row["nar_hybrid_rank"]) == (91.35, 1)
    assert "同会場近距離" in row["nar_hybrid_reason"]
    assert records([h])["7"]["ability"] == 83.7
    assert h == before
    h["nar_hybrid_score"] = None
    h["nar_hybrid_rank"] = None
    assert records([h])["7"]["nar_hybrid_score"] is None
    assert records([h])["7"]["nar_hybrid_rank"] is None


@pytest.mark.parametrize("mode,hidden", [
    ("jra", "frozen_review"), ("nar", "nar_hybrid_score")
])
def test_research_composite_columns_are_hidden_not_deleted(mode, hidden):
    h=horse(mode=mode)
    h["frozen_review_label"] = "調教注意"
    h["frozen_review_reason"] = "保存研究のチェック"
    h["nar_hybrid_score"] = 52.5
    h["nar_hybrid_rank"] = 3
    h["nar_hybrid_reason"] = "保存研究の根拠"
    view=[h]
    specs=columns(view)
    visible=[item["key"] for item in specs if not item.get("table_hidden")]
    assert hidden not in visible
    assert "class_attention" in visible
    assert visible[-5:] == ["ai_memo", "independent_ai_points", "unified_trial_points", "condition_attention", "class_attention"]
    assert "ability" in visible
    assert visible.index("research_sabcd") + 1 == visible.index("ability")
    if mode=="nar":
        assert "nar_hybrid_rank" not in visible
    else:
        assert "frozen_review_reason" not in visible
    data=records(view)["7"]
    if mode=="jra":
        assert data["frozen_review"] == "調教注意"
        assert data["frozen_review_reason"] == "保存研究のチェック"
    else:
        assert data["nar_hybrid_score"] == 52.5
        assert data["nar_hybrid_rank"] == 3
        assert data["nar_hybrid_reason"] == "保存研究の根拠"


def test_class_summary_matches_latest_run_and_never_shows_sponsor():
    h = horse(mode="nar")
    h["profile"] = {"class_attention": {
        "display": "前走 ブリーダーズスタリオ 1着",
        "reason": "保存された過去3走のみ（加点なし）",
        "scoring_effect": 0}}
    run = h["explorer_facts"]["runs"][0]
    run.update(race_id="202635110810", date="2026-11-08",
               venue="盛岡", race_name="ブリーダーズスタリオ", finish="1着")
    before = deepcopy(h)
    cell = records([h])["7"]
    assert cell["class_attention"] == cell["run_latest_class"] == "C1五組"
    assert cell["class_attention_reason"] == h["profile"]["class_attention"]["reason"]
    assert h == before
    run.update(race_id=None, class_raw="3歳三 四", venue="大井")
    assert records([h])["7"]["class_attention"] == "3歳三 四"
    run.update(class_raw="未取得", race_name="スポンサー名")
    assert records([h])["7"]["class_attention"] is None
    h["mode"] = "jra"
    run.update(class_raw="3勝クラス", venue="京都", surface="芝")
    assert records([h])["7"]["class_attention"] == "3勝"


def test_place_observation_bounds_are_preserved_as_numeric_sort_values():
    h=horse()
    h["place_odds"]="1.2〜1.6"
    h["sort_values"]["place_odds_low"]=1.2
    h["sort_values"]["place_odds_high"]=1.6
    before=deepcopy(h)
    rec=records([h])["7"]
    assert (rec["odds"],rec["place_odds"],rec["place_odds_high"])==(13.6,1.2,1.6)
    assert h==before
    h["sort_values"]["place_odds_low"]=None
    h["sort_values"]["place_odds_high"]=None
    assert records([h])["7"]["place_odds"] is None
    assert records([h])["7"]["place_odds_high"] is None


def test_place_range_never_uses_win_as_fallback():
    h=horse()
    h["place_odds"]="未取得"
    assert records([h])["7"]["place_odds"] is None
    h["place_odds"]="2.0〜5.2"
    h["sort_values"].pop("place_odds_low",None)
    h["sort_values"].pop("place_odds_high",None)
    assert records([h])["7"]["place_odds"] == 2.0
    h["place_odds"]="取消・除外"
    h["odds"]="取消・除外"
    assert records([h])["7"]["place_odds"] is None

def test_fixed_place_odds_value_keeps_same_lower_and_upper():
    h=horse()
    h["place_odds"]="1.2"
    h["sort_values"].pop("place_odds_low",None)
    h["sort_values"].pop("place_odds_high",None)
    result=records([h])["7"]
    assert result["place_odds"]==1.2 and result["place_odds_high"]==1.2



@pytest.mark.parametrize("mode, venue, surface, classes, expected", [
    ("jra", "東京", "芝", ("1勝クラス", "3勝クラス", "G2"), ("1勝", "3勝", "G2")),
    ("nar", "浦和", "ダ", ("C2二", "2歳三", "B1"), ("C2二", "2歳三", "B1")),
])
def test_recent_three_finish_and_class_use_saved_history_only(mode, venue, surface, classes, expected):
    h = horse(mode=mode)
    original = deepcopy(h)
    runs = h["explorer_facts"]["runs"]
    for run, finish, cls in zip(runs, ("1着", "4着", "12着"), classes):
        run.update(finish=finish, class_raw=cls, venue=venue, surface=surface)
    original = deepcopy(h)
    row = records([h])["7"]
    assert [row[k + "_finish"] for k in ("run_old", "run_middle", "run_latest")] == [
        "4着", "12着", "1着"
    ]
    assert [row[k + "_class"] for k in ("run_old", "run_middle", "run_latest")] == [
        expected[1], expected[2], expected[0]
    ]
    assert [row[k] for k in ("run_old", "run_middle", "run_latest")] == [46, 93.2, 71]
    assert h == original


@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_unknown_history_does_not_invent_finish_or_class(mode):
    h = horse(mode=mode)
    for run in h["explorer_facts"]["runs"]:
        run.update(finish=None, class_raw="根拠不明の固有名", venue="東京" if mode == "jra" else "浦和",
                   surface="芝" if mode == "jra" else "ダ")
    r = records([h])["7"]
    for key in ("run_old", "run_middle", "run_latest"):
        assert r[key + "_finish"] is None
        assert r[key + "_class"] is None
        assert r[key] is not None  # An index never substitutes for finish.


def test_past_run_grade_evidence_only_from_saved_grade():
    h = horse(mode="jra")
    h["explorer_facts"]["runs"][0].update(
        finish="2", class_raw="芝の名前付き重賞", class_grade_raw="GII",
        venue="東京", surface="芝")
    r = records([h])["7"]
    assert r["run_latest_finish"] == "2着"
    assert r["run_latest_class"] == "G2"



@pytest.mark.parametrize("archived, expected", [
    ("C29", "C29"),
    ("Ｃ２九組", "C2九組"),
    ("Ｃ２９組", "C29組"),
    ("C2九", "C2九"),
    ("C2九組", "C2九組"),
    ("C2-9組", "C2-9組"),
    ("C2 9組", "C2 9組"),
    ("C2二", "C2二"),
    ("C3十", "C3十"),
    ("B1", "B1"),
    ("2歳三", "2歳三"),
    ("2歳三組", "2歳三組"),
])
def test_nar_previous_class_keeps_exact_subdivision(archived, expected):
    h = horse(mode="nar")
    run = h["explorer_facts"]["runs"][0]
    run.update(class_raw=archived, venue="浦和", surface="ダ", finish="3着")
    original = deepcopy(h)
    result = records([h])["7"]
    assert result["run_latest_class"] == expected
    assert result["run_latest_finish"] == "3着"
    assert h == original


def test_nar_specific_class_can_come_from_saved_dated_race_name():
    h = horse(mode="nar")
    h["explorer_facts"]["runs"][0].update(
        class_raw="重賞名など分類不能", race_name="C2九組", venue="浦和", surface="ダ")
    assert records([h])["7"]["run_latest_class"] == "C2九組"


@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_independent_ai_rank_is_separate_and_never_falls_back(mode):
    a, b = horse(no="1", mode=mode), horse(no="2", mode=mode)
    a["independent_ai_sabcd"] = dict(grade="B", rank=2, score=0.4,
        source_model_id="independent_ai_v3_20261012_beta1",
        version="independent-ai-sabcd-shadow-20261120-v1")
    a["unified_sabcd"] = dict(grade="B", rank=2, retro=False)
    b["unified_sabcd"] = dict(grade="A", rank=1, retro=False)
    view = [a, b]
    before = deepcopy(view)
    spec = next(s for s in columns(view) if s["key"] == "independent_ai_rank")
    assert spec["type"] == "rank" and spec["table_hidden"] is True
    cells = records(view)
    assert cells["1"]["independent_ai_rank"] == 2
    assert cells["1"]["research_sabcd"] is None  # old rank must never substitute
    assert cells["1"]["independent_ai_sabcd_score"] == 0.4
    assert cells["2"]["research_sabcd"] is None
    assert cells["2"]["independent_ai_sabcd_score"] is None
    assert records([a], detail=True)["1"]["independent_ai_rank"] == 2
    assert cells["2"]["independent_ai_rank"] is None
    assert view == before
    a["unified_sabcd"]["retro"] = True
    assert records(view)["1"]["independent_ai_rank"] is None
    a["unified_sabcd"]["retro"] = False
    a["independent_ai_sabcd"]["rank"] = 3
    assert records(view)["1"]["independent_ai_rank"] is None


def test_independent_points_missing_or_invalid_are_not_replaced():
    a = horse(no="1", mode="jra")
    a["unified_sabcd"] = dict(grade="A", rank=1, retro=False)
    a["independent_ai_sabcd"] = dict(grade="A", rank=1, score=.59999,
        source_model_id="independent_ai_v3_20261012_beta1",
        version="independent-ai-sabcd-shadow-20261120-v1")
    assert records([a])["1"]["independent_ai_sabcd_score"] == .59999
    for invalid in (None, True, float("nan"), -0.1, 1.1):
        a["independent_ai_sabcd"]["score"] = invalid
        row = records([a])["1"]
        assert row["research_sabcd"] is None
        assert row["independent_ai_rank"] is None
        assert row["independent_ai_sabcd_score"] is None



def test_official_class_in_history_is_display_only():
    h = horse(mode="nar")
    run = h["explorer_facts"]["runs"][0]
    run.update(race_id="202635110810", date="2026-11-08", venue="盛岡",
               class_raw="ブリーダーズスタリオ", race_name="ブリーダーズスタリオ", finish="1")
    before = deepcopy(h)
    row = records([h])["7"]
    assert row["run_latest_class"] == "C1五組"
    assert row["run_latest_class_source"].startswith("https://www.keiba.go.jp/")
    assert row["run_latest_finish"] == "1着"
    assert h == before

def test_factual_jockey_and_historical_paired_weight_do_not_invent_missing_rates():
    h = horse()
    h["explorer_facts"].update(previous_jockey="前走騎手",
        saved_paired_weights=dict(low=480, high=490, count=2, known_paired=2, scope="近3走・保存実績"))
    h["candidate_evidence"] = dict(audit=dict(jockey=dict(
        current_jockey_name="今回騎手", current_jockey_place_rate=31.2,
        current_jockey_sample_size=25, jockey_stat_condition="東京ダ1600")))
    before = deepcopy(h)
    row = records([h])["7"]
    assert (row["jockey_place_rate"], row["jockey_sample_size"], row["previous_jockey"]) == (31.2, 25, "前走騎手")
    assert row["jra_body_weight"] is None
    assert (row["jra_body_weight_min"], row["jra_body_weight_max"], row["jra_body_weight_paired_count"]) == (480, 490, 2)
    assert row["jra_body_weight_paired_scope"] == "近3走・保存実績"
    assert h == before
    h["candidate_evidence"]["audit"]["jockey"]["current_jockey_sample_size"] = 0
    assert records([h])["7"]["jockey_place_rate"] is None
    h["candidate_evidence"]["audit"]["jockey"].update(current_jockey_name="別人", current_jockey_sample_size=25)
    assert records([h])["7"]["jockey_place_rate"] is None


def test_factual_condition_counts_exclude_unknown_and_withdrawn():
    from core.race_explorer_facts import _records
    current = dict(venue="東京", surface="ダ", distance=1600)
    runs = [dict(date="2026-11-01", venue="東京", surface="ダート", distance="1600m", finish=1),
            dict(date="2026-10-10", venue="東京", surface="ダート", distance="1600m", finish=3),
            dict(date="2026-09-10", venue="東京", surface="ダート", distance="1600m", finish="取消")]
    rec = next(x for x in _records(current, runs) if x["key"] == "venue_distance")
    assert rec["counts"] == [1,0,1,0]
    assert rec["starts"] == 2 and "1-0-1-0" in rec["counts_text"]


def test_factual_class_prefers_explicit_group_not_sponsor_title():
    from core.nar_past_class_display import display_class
    assert display_class(dict(venue="名古屋", class_raw="C1", race_name="C15組"))[0] == "C15組"
    assert display_class(dict(venue="盛岡", class_raw="C2", race_name="C2九組"))[0] == "C2九組"
    assert display_class(dict(venue="大井", class_raw="未取得", race_name="スポンサー名"))[0] is None


def test_trial_score_requires_complete_verified_version_and_field_total():
    view = [horse(str(n)) for n in range(1,5)]
    for n, h in enumerate(view, 1):
        h["unified_no_class_trial"] = dict(version="unified-no-class-trial-20261202-v1",
            score=(.9,.8,.7,.6)[n-1], rank=n, status="research_only_uncalibrated")
    before = deepcopy(view)
    assert records(view)["1"]["unified_trial_points"] == 90
    assert view == before
    view[0]["unified_no_class_trial"]["version"] = "other"
    assert all(x["unified_trial_points"] is None for x in records(view).values())


def test_current_trend_is_unadjusted_and_missing_when_history_incomplete():
    from core.race_explorer_ui import _lineup_cell
    h=horse(mode="jra")
    runs=h["explorer_facts"]["runs"]
    for row in runs:
        row.update(finish="2着", venue="京都", surface="芝", distance=1800,
                   race_name="1勝クラス", class_raw="1勝クラス")
        row["time_index"]={"3走前":29,"2走前":44,"前走":55}[row["label"]]
    item=records([h])["7"]
    assert item["current_trend"] == "指数上昇（未補正）"
    html=_lineup_cell(h,item,"current_trend")
    assert "29 → 44 → 55" in html and "未補正" in html and "<svg" not in html
    assert "raw-trend-label" in html and "指数上昇" in html
    runs[0]["time_index"]=None
    assert records([h])["7"]["current_trend"] is None


def test_trend_does_not_label_cross_circuit_or_class_change_as_ability_decline():
    from core.race_explorer_ui import _lineup_cell
    from core.race_explorer_columns import _trend_context
    h=horse(mode="nar")
    runs=h["explorer_facts"]["runs"]
    for row in runs:
        label=row["label"]
        venue,distance,klass,index={
            "3走前":("札幌",1700,"3歳未勝利",69),
            "2走前":("園田",1400,"C2",56),
            "前走":("園田",1400,"C1",51)}[label]
        row.update(venue=venue,surface="ダート",distance=distance,
                   class_raw=klass,race_name=klass,time_index=index,finish="2着")
    item=records([h])["7"]
    assert item["current_trend"]=="指数下降／中央→地方（未補正）"
    html=_lineup_cell(h,item,"current_trend")
    assert "中央→地方・未補正" in html and "69 → 56 → 51" in html
    assert "指数下降" in html and "能力下降" not in html
    assert "連続下降" not in html and "<svg" not in html
    assert _trend_context([dict(venue="園田",surface="ダ",distance=1400)]*3,["C2","C2","C1"])=="クラス変更"
    assert _trend_context([dict(venue="園田",surface="ダ",distance=1400)]*3,["C1",None,"C1"])=="条件未確認"
    assert _trend_context([dict(venue="園田",surface="ダ",distance=d) for d in (1400,1700,1400)],["C1"]*3)=="馬場・距離変更"


@pytest.mark.parametrize("values,expected", [
    ((78,78,59),"指数下降"), ((29,44,44),"指数上昇"),
    ((57,38,44),"指数変動"), ((40,40,40),"横ばい"),
])
def test_trend_direction_is_numeric_only_and_keeps_context(values,expected):
    h=horse(mode="jra")
    for row in h["explorer_facts"]["runs"]:
        i=("3走前","2走前","前走").index(row["label"])
        row.update(finish="2着", venue="京都", surface="芝", distance=1800 if i==2 else 1600,
                   race_name="1勝クラス", class_raw="1勝クラス",time_index=values[i])
    item=records([h])["7"]
    assert item["current_trend_direction"]==expected
    assert item["current_trend_context"]=="馬場・距離変更"
    assert item["current_trend"]==expected+"／馬場・距離変更（未補正）"
