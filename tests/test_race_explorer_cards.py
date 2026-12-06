from copy import deepcopy

from bs4 import BeautifulSoup
import pytest

from core.final_candidate_selection import select_indices
from core.race_explorer_cards import detail_html, pickup_html


def horse(no=1, mode="jra"):
    metrics = dict(
        ability=dict(value=-2.5, rank=4), distance=dict(value=0, rank=2),
        course=dict(value=31.2, rank=1), average=12.5, maximum=16,
        style="先行", corner=3, plus="○ 同距離実績", caution="△ 斤量増",
    )
    return dict(
        no=str(no), name=f"比較馬{no}", age="牝4", jockey="今回騎手", frame=8,
        mode=mode, mark={1: "◎", 2: "○", 3: "▲", 4: "✔", 5: "△", 6: "✓"}.get(no, "—"),
        rank=no, candidate_formal_score=45.25, formal_member=no <= 5,
        final_metrics=metrics,
        explorer_facts=dict(
            metrics=deepcopy(metrics), current_jockey="今回騎手", previous_jockey="前走騎手",
            jockey_status="changed", jockey_change="乗替：前走騎手 → 今回騎手",
            weight_label="55kg", weight_delta_label="+1kg", rest_label="中2週", training="A",
            features=["東京ダ1600m：2戦1回3着以内", "距離変更", "調教A" if mode == "jra" else "長期休養明け", "省略する4件目"],
            changes=["距離変更 1400m → 1600m"],
            runs=[dict(label=label, date=date, time_index=index, finish=finish,
                       condition="東京・ダ1600m・左", class_raw="2勝クラス", is_maximum=index == 16)
                  for label, date, index, finish in (
                      ("3走前", "2026-07-01", 16, "8"),
                      ("2走前", "2026-08-01", 10, "1"),
                      ("前走", "2026-09-01", 11.5, "3"))],
            condition_records=[dict(key="venue_distance", label="東京ダ1600m", starts=2,
                                    top3=1, unknown=0, scope="開催日前の保存過去3走（近3走の範囲）",
                                    text="東京ダ1600m：2戦1回3着以内（近3走の範囲）")],
            stable_comment_raw="前走は外を回った。\n今回は内枠を生かしたい。 <原文>",
            stable_comment_source="新聞HTML", interpretation="AIによる比較用の考察。",
            plus="○ 同距離実績", caution="△ 斤量増",
        ),
    )


@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_pickup_keeps_exact_existing_membership_deduplication_and_number_order(mode):
    horses = [horse(no, mode) for no in (8, 6, 3, 7, 1, 5, 4, 2)]
    horses.insert(0, deepcopy(horses[-1]))
    before = deepcopy(horses)
    doc = BeautifulSoup(pickup_html(horses), "html.parser")
    expected = [horses[index]["no"] for index in select_indices(horses, "no")]
    assert [card["data-horse-open"] for card in doc.select(".pickup-card")] == expected
    assert expected == ["1", "2", "3", "4", "5", "6"]
    assert len(doc.select(".pickup-card")) == 6
    assert horses == before


@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_pickup_has_no_marks_order_or_formal_scores_and_shares_detail_target(mode):
    horses = [horse(no, mode) for no in range(1, 9)]
    doc = BeautifulSoup(pickup_html(horses), "html.parser")
    text = doc.get_text(" ")
    assert not any(mark in text for mark in "◎○▲✔✓△")
    assert "45.25" not in text and "正式" not in text and "番手候補" not in text
    for card in doc.select(".pickup-card"):
        assert card["aria-controls"] == "horse-detail-" + card["data-horse-open"]
        assert card["type"] == "button" and card["aria-expanded"] == "false"
        assert len(card.select(".pickup-features > span")) == (2 if mode == "jra" else 3)  # JRA調教Aは既存の調教欄と重複
        assert card.select_one(".pickup-ability b").text == "-2.5"
        assert "中2週" in card.text and "+1kg" in card.text and "55kg" in card.text
        assert "前走騎手 → 今回騎手" in card.text
    assert ("調教" in text) == (mode == "jra")


def test_no_reference_does_not_fill_a_sixth_card():
    horses = [horse(no) for no in range(1, 9)]
    horses[5]["mark"] = "—"
    assert len(BeautifulSoup(pickup_html(horses), "html.parser").select(".pickup-card")) == 5
    assert "保存されたレースピックアップはありません" in pickup_html([])


@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_detail_keeps_oldest_first_distinguishes_finish_and_index_and_preserves_original(mode):
    h = horse(mode=mode)
    h["explorer_facts"]["runs"].reverse()
    before = deepcopy(h)
    doc = BeautifulSoup(detail_html(h), "html.parser")
    runs = doc.select(".detail-run")
    assert [run.h5.text for run in runs] == ["3走前", "2走前", "前走"]
    result = runs[0].select(".detail-run-result > span")
    assert result[0].small.text == "着順" and result[0].b.text == "8"
    assert result[1].small.text == "タイム指数" and result[1].b.text.strip() == "16 ★"
    assert len(doc.select(".maximum-match")) == 1
    assert "2勝クラス" in runs[0].text and "東京・ダ1600m・左" in runs[0].text
    assert doc.select_one(".detail-comment-original").text == h["explorer_facts"]["stable_comment_raw"]
    assert "AIによる比較用" not in doc.select_one(".detail-source-comment").text
    assert "AIによる比較用" in doc.select_one(".detail-interpretation").text
    assert "2戦1回3着以内" in doc.select_one(".detail-conditions").text
    assert "近3走の範囲" in doc.select_one(".detail-conditions").text
    assert "45.25" not in doc.select_one(".detail-evaluation").text
    assert "最終評価" not in doc.select_one(".detail-evaluation").text
    for rank in doc.select('.metric-rank'):
        rank.extract()  # The new index-rank glyphs are not formal AI marks.
    assert not any(mark in doc.get_text() for mark in "◎○▲✔✓△")
    assert h == before


def test_html_escaping_covers_pickup_attributes_detail_text_and_full_source_comment():
    h = horse()
    h["no"] = '1" onclick="evil()'
    h["name"] = '<script>alert("name")</script>'
    facts = h["explorer_facts"]
    facts["current_jockey"] = '<img src=x onerror="evil()">'
    facts["features"] = ['<svg onload="evil()">']
    facts["stable_comment_raw"] = '原文\n<script>alert("source")</script> &末尾'
    facts["interpretation"] = '<iframe src="evil">'
    facts["runs"][0]["class_raw"] = '<a href="evil">クラス</a>'
    doc = BeautifulSoup(pickup_html([h]) + detail_html(h), "html.parser")
    assert not doc.select("script,img,svg,iframe,a,[onclick],[onerror],[onload]")
    assert doc.select_one(".pickup-card")["data-horse-open"] == h["no"]
    assert doc.select_one(".detail-comment-original").text == facts["stable_comment_raw"]


@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_missing_facts_remain_missing_and_never_create_features_or_condition_claims(mode):
    h = dict(no="1", name="未取得馬", mode=mode, formal_member=True, rank=1,
             frame=None, candidate_formal_score=None)
    before = deepcopy(h)
    pickup = BeautifulSoup(pickup_html([h]), "html.parser")
    detail = BeautifulSoup(detail_html(h), "html.parser")
    assert not pickup.select(".pickup-features")
    assert len(detail.select(".detail-run")) == 3
    assert detail.select_one(".detail-comment-original").text == "未取得"
    assert "条件別実績は未取得" in detail.text
    assert "初ダート" not in detail.text and "初ブリンカー" not in detail.text
    assert all("未取得" in run.text for run in detail.select(".detail-run"))
    assert h == before


@pytest.mark.parametrize("missing_value", [None, float("nan"), float("inf"), "未取得"])
def test_missing_detail_indices_are_compact_without_hiding_zero_or_negative_values(missing_value):
    h = horse()
    metrics = h["explorer_facts"]["metrics"]
    metrics["distance"] = dict(value=missing_value, rank=1)
    metrics["course"] = dict(value=missing_value, rank=1)
    metrics["maximum"] = missing_value
    metrics["average"] = 0
    before = deepcopy(h)
    doc = BeautifulSoup(detail_html(h), "html.parser")
    assert doc.select_one(".detail-missing-metrics").text == "未取得：距離・コース・★最高"
    stats = doc.select(".detail-stat")
    assert not any("未取得" in stat.text for stat in stats)
    by_label = {stat.small.text: stat for stat in stats}
    assert set(by_label) == {"純能力指数", "3走平均指数", "4角想定"}
    assert by_label["3走平均指数"].b.text == "0"
    assert by_label["純能力指数"].b.text == "-2.5"
    assert h == before


def test_fully_missing_detail_has_one_small_summary_and_keeps_formal_rank_out_of_stats():
    h = dict(no="1", name="未取得馬", mode="nar", formal_member=True, rank=1,
             candidate_formal_score=None)
    doc = BeautifulSoup(detail_html(h), "html.parser")
    assert not doc.select(".detail-stat")
    missing = doc.select(".detail-missing-metrics")
    assert len(missing) == 1
    assert missing[0].text == "未取得：純能力・距離・コース・3走平均・★最高・4角想定"

def test_factual_detail_keeps_distance_strength_independent_from_model_contribution():
    from core.race_explorer_cards import _factual_observations, _index_trend_html
    cells = dict(ability=4.9, ability_rank=9, distance=60, distance_rank=2,
                 course=16, course_rank=9, run_old=-4, run_middle=14, run_latest=-51,
                 run_old_finish="9着", run_middle_finish="7着", run_latest_finish="10着")
    facts = dict(condition_records=[dict(key="venue_distance", starts=3, top3=0,
        counts=[0,0,0,3], unknown=0)])
    before = deepcopy((cells, facts))
    strengths, cautions, context = _factual_observations(cells, facts)
    assert ("距離指数・上位3位", "60（2位）") in strengths
    assert any("9着 → 7着 → 10着" in v for _,v in cautions)
    assert any("14 → -51（-65）" in v for _,v in cautions)
    assert any("0-0-0-3" in v for _,v in cautions)
    assert any(k == "指数と実績の違い" for k,_ in context)
    soup = BeautifulSoup(_index_trend_html(cells), "html.parser")
    assert [x.b.text for x in soup.select(".detail-trend-item")] == ["-4","14","-51"]
    assert (cells,facts) == before


@pytest.mark.parametrize("mode", ["jra","nar"])
def test_factual_detail_precedes_collapsed_model_drawer(mode):
    h = horse(mode=mode)
    before = deepcopy(h)
    soup = BeautifulSoup(detail_html(h), "html.parser")
    drawer = soup.select_one("details.detail-model-drawer")
    assert not drawer.has_attr("open")
    assert drawer.select_one(".detail-independent-reasons")
    assert soup.select_one(".detail-factual-observations").find_parent("details").get("class") == ["detail-history-drawer"]
    assert not soup.select_one(".detail-history-drawer").has_attr("open")
    assert not soup.select_one(".detail-context-drawer").has_attr("open")
    assert soup.select_one(".four-ability-detail").find_parent("details") is drawer
    assert not soup.select_one(".detail-history").find_parent("details")
    assert h == before


def test_factual_observations_do_not_invent_strength_or_caution_from_missing():
    from core.race_explorer_cards import _factual_observations
    strengths, cautions, context = _factual_observations(
        {"distance":None,"distance_rank":2,"run_old_finish":None,"run_latest":0},
        {"condition_records":[{"key":"venue_distance","starts":0,"top3":0,"unknown":3}]})
    assert not strengths and not cautions
    assert any("未取得" in desc for _,desc in context)

def test_past_run_review_flags_only_observed_declines_and_explicit_status():
    from core.race_explorer_cards import run_review_flags, _past_run_review_html
    cells = {"run_old":-4,"run_middle":14,"run_latest":-51}
    flags = run_review_flags(cells)
    assert list(flags) == ["run_latest"] and "-65" in flags["run_latest"]
    assert run_review_flags({"run_latest":-51}) == {}
    assert "run_latest" in run_review_flags({"run_latest_finish":"競走中止"})
    h = {"race_context":{"race_date":"2026-12-02"}}
    facts = {"runs":[{"label":"前走","date":"2026-11-05","race_id":"202650110504","passing_order":"6-6-10-10"}]}
    html = BeautifulSoup(_past_run_review_html(h,cells,facts),"html.parser")
    assert "原因未確認" in html.text and "6-6-10-10" in html.text
    assert html.a["href"].endswith("202650110504/")
    facts["runs"][0]["date"]="2026-12-02"
    assert BeautifulSoup(_past_run_review_html(h,cells,facts),"html.parser").a is None

def test_class_history_display_keeps_explicit_dates_and_zero_index():
    from core.race_explorer_cards import _class_history_html
    facts = {"saved_class_history":[dict(date="2026-09-17",venue="園田",surface="ダ",distance="1400m",class_raw="C3二",finish="2着",time_index=0)]}
    before = deepcopy(facts)
    soup = BeautifulSoup(_class_history_html({"mode":"nar"},facts),"html.parser")
    assert "2026-09-17" in soup.text and "2着" in soup.text
    assert soup.select_one("tbody tr td:last-child").text == "0"
    assert facts == before

def test_class_history_compact_columns_have_all_five_fields():
    from core.race_explorer_cards import _class_history_html
    facts = {"saved_class_history":[dict(date="2026-11-19",venue="大井",
        surface="ダ",distance="1200m",class_raw="2歳五 六",finish="2着",time_index=0)]}
    before = deepcopy(facts)
    soup = BeautifulSoup(_class_history_html({"mode":"nar"},facts),"html.parser")
    table = soup.select_one(".detail-class-history-table")
    assert table and len(table.select("colgroup col")) == 5
    assert [h.text for h in table.select("thead th")] == ["開催日","条件","クラス・組","着順","指数"]
    assert len(table.select("tbody tr td")) == 5
    assert table.select_one("tbody td:last-child").text == "0"
    assert facts == before

def test_condition_review_preserves_zero_and_negative_indices_and_excludes_future():
    from core.race_explorer_cards import _condition_review
    h = dict(mode="nar",race_context=dict(race_date="2026-12-02",race_name="C3二"))
    facts = dict(current_condition=dict(venue="園田",surface="ダ",distance=1400),
        runs=[dict(date="2026-11-01",venue="園田",surface="ダ",distance=1400,finish=1,time_index=0,class_raw="C3二"),
              dict(date="2026-11-10",venue="園田",surface="ダ",distance=1400,finish=3,time_index=54,class_raw="C3二"),
              dict(date="2026-11-20",venue="園田",surface="ダ",distance=1800,finish=8,time_index=-30,class_raw="C3一"),
              dict(date="2026-12-02",venue="園田",surface="ダ",distance=1400,finish=1,time_index=999)])
    before=deepcopy((h,facts))
    x=_condition_review({},facts,h)
    assert (x["all_avg"],x["all_n"],x["course_avg"],x["course_n"]) == (8,3,27,2)
    assert x["previous_dist"] == 1800 and x["current_dist"] == 1400
    assert x["class_n"] == 2 and x["class_top3"] == 2
    assert _condition_review({},facts,{})["all_n"]==0
    assert (h,facts)==before

def test_four_ability_facts_dated_sample_sizes_and_negative_values():
    from core.race_explorer_cards import four_ability_facts, _four_ability_detail_html
    h=dict(mode="nar",race_context=dict(race_date="2026-12-02",race_name="C3二"))
    def run(date,index,dist=1400,klass="C3二",finish=2):
        return dict(date=date,venue="園田",surface="ダ",distance=dist,
                    class_raw=klass,finish=finish,time_index=index)
    runs=[run("2026-11-25",-50,1800,"C3一"),run("2026-11-10",60),run("2026-11-01",65)]
    facts=dict(current_condition=dict(venue="園田",surface="ダ",distance=1400),
        runs=runs,saved_class_history=runs+[run("2026-10-15",0),run("2026-10-01",None),run("2026-12-02",999)])
    cells=dict(ability=0,ability_rank=9,research_sabcd="D")
    before=deepcopy((h,cells,facts))
    x=four_ability_facts(h,cells,facts)
    assert x["base"]==0 and x["grade"]=="D"
    assert x["recent"]["mean"]==25 and x["recent"]["median"]==60
    assert x["same"]["n"]==3 and x["same"]["starts"]==4
    assert x["same"]["median"]==60 and x["same"]["maximum"]==65
    assert x["same_class"]["n"]==3 and x["same_condition_class"]["n"]==3
    assert x["class_baseline"] is None and x["history"]["starts"]==5
    assert (h,cells,facts)==before
    soup=BeautifulSoup(_four_ability_detail_html(h,cells,facts),"html.parser")
    assert len(soup.select(".four-ability-panel"))==4
    assert "未算出" in soup.text
    missing=four_ability_facts({}, {}, facts)
    assert missing["history"]["n"]==0 and missing["recent"]["mean"] is None


def test_four_ability_single_run_is_not_stability_and_cancelled_not_counted():
    from core.race_explorer_cards import four_ability_facts
    h=dict(mode="jra",race_context=dict(race_date="2026-12-02",race_name="1勝クラス"))
    facts=dict(current_condition=dict(venue="東京",surface="ダ",distance=1600),
        runs=[dict(date="2026-11-01",venue="東京",surface="ダ",distance=1600,
                   finish=1,time_index=0,class_raw="1勝クラス"),
              dict(date="2026-11-10",venue="東京",surface="ダ",distance=1600,
                   finish="取消",time_index=99,class_raw="1勝クラス")])
    x=four_ability_facts(h,{},facts)
    assert x["same"]["n"]==1 and x["same"]["mean"]==0
    assert x["recent"]["sd"] is None

def test_four_trial_missing_and_relative_breakdown():
    from core.four_ability_trial import evaluate
    def data(v, missing=False, too_few=False):
        return dict(base=v,same=dict(n=2,median=v),same_class=dict(n=0 if missing else 2,mean=v),
                    recent=dict(n=1 if too_few else 3,median=v,sd=0))
    facts={"1":data(90),"2":data(50),"3":data(10),"4":data(80,missing=True),"5":data(20,missing=True,too_few=True)}
    before=deepcopy(facts)
    rows=evaluate(facts)
    assert rows["1"]["grade"]=="S" and rows["1"]["coverage"]==4
    assert rows["4"]["status"]=="provisional" and rows["4"]["axes"]["class"]["percentile"] is None
    assert rows["4"]["axes"]["class"]["contribution"]==12.5
    assert rows["5"]["grade"] is None and rows["5"]["score"] is None
    assert sum(r["contribution"] for r in rows["4"]["axes"].values())==rows["4"]["score"]
    assert facts==before
