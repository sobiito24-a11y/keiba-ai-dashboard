from copy import deepcopy
import pytest

from core.decision_evidence import project, body_range_label, saved_horses_hash


def test_70_day_history_and_body_range_are_factual():
    runs = [
        dict(label="前走", date="2026-10-01", venue="門別", class_raw="B2", finish=1),
        dict(label="2走前", date="2026-06-01", venue="大井", class_raw="B1", finish=2),
        dict(label="3走前", date="2026-05-01", venue="東京", class_raw="1勝", finish=4),
    ]
    raw = dict(_body_weight=480, _past_runs=[
        dict(label=r["label"], race_date=r["date"], position=r["finish"],
             previous_body_weight=w) for r,w in zip(runs,["470(+2)","474(-2)","460"])
    ])
    before = deepcopy((raw, runs))
    out = project(raw, runs, "2026-12-16")
    assert out["layoff_counts"] == [1,0,0,0]
    assert out["layoff_known"] == 2
    assert "1-0-0-0" in out["layoff_history"]
    assert "南関東" in out["prior_class_context"] and "中央" in out["prior_class_context"]
    assert "6kg重い" in out["saved_body_weight_label"]
    assert (raw,runs) == before


def test_missing_and_nonadjacent_dates_do_not_create_layoff_evidence():
    runs = [dict(label="前走",date="2026-10-01",finish=1),
            dict(label="3走前",date="2026-01-01",finish=2)]
    assert project({},runs,"2026-12-16")["layoff_known"] == 0
    assert project({},runs,None)["layoff_known"] == 0
    runs.append(dict(label="2走前",date="2026-12-16",finish=2))
    assert project({},runs,"2026-12-16")["layoff_known"] == 0


def test_conflicting_dates_and_weights_abstain():
    runs = [dict(label="前走", date="2026-10-01",finish=1),
            dict(label="2走前",date="2026-06-01",finish=1)]
    raw = dict(_body_weight=460, 馬体重="470(+2)", _past_runs=[
        dict(label="前走",race_date="2026-10-01",previous_date="09/01",position=1,
             previous_body_weight="460")])
    out = project(raw,runs,"2026-12-16")
    assert out["layoff_known"] == 0
    assert out["saved_body_weight_label"] is None


@pytest.mark.parametrize("current,low,high,n,expected", [
    (None,450,460,2,"当日馬体重未取得"), (460,450,460,1,"連対実績1走・参考"),
    (460,450,460,2,"連対時範囲内"), (440,450,460,2,"下限より10kg軽い"),
    (460,450,460,None,"連対時範囲内"),
    (447,411,446,None,"上限より1kg重い"),
    (405,387,393,None,"上限より12kg重い"),
    (463,463,490,None,"連対時範囲内"),
    (461,451,471,None,"連対時範囲内"),
    (450,450,450,None,"連対時の参考値"),
])
def test_range_requires_evidence(current,low,high,n,expected):
    assert body_range_label(current,low,high,n) == expected


def test_horse_hash_stable_but_sensitive_to_saved_values():
    assert saved_horses_hash([{"a":1,"b":2}]) == saved_horses_hash([{"b":2,"a":1}])
    assert saved_horses_hash([{"a":1}]) != saved_horses_hash([{"a":2}])

def test_older_explicit_numbered_history_extends_layoff_sample():
    runs = [dict(label="前走", date="2026-10-01", finish=2),
            dict(label="2走前", date="2026-09-01", finish=1),
            dict(label="3走前", date="2026-06-01", finish=4)]
    source = dict(_past_runs=[dict(label="4走前", race_date="2026-01-01", position=1)])
    out = project(source, runs, "2026-12-16")
    assert out["layoff_known"] == 3
    assert out["layoff_counts"] == [1, 0, 0, 1]
    assert "保存過去走" in out["layoff_history"]

def test_new_cells_in_normal_render_are_readonly():
    from core.race_explorer_columns import records
    from core.race_explorer_ui import lineup_html
    from bs4 import BeautifulSoup
    horse = dict(no="1", name="保存馬", mode="nar", star=dict(value=76, rank=1),
                 explorer_facts=dict(decision_evidence=dict(layoff_history="1-0-0-0（近3走）",
                     prior_class_context="前走 中央 1勝 1着", saved_body_weight_label="保存時 460kg（時刻未確認）")))
    before = deepcopy(horse)
    cells = records([horse])["1"]
    assert cells["star"] == 76 and cells["star_rank"] == 1
    assert cells["layoff_history"].startswith("1-0-0-0")
    doc = BeautifulSoup(lineup_html([horse]), "html.parser")
    assert "76" in doc.select_one("td.col-star").text
    assert "1-0-0-0" in doc.select_one("td.col-layoff_history").text
    assert "中央" in doc.select_one("td.col-prior_class_context").text
    assert "460kg" in doc.get_text()
    assert horse == before


def test_comparison_excludes_withdrawals_and_handles_missing_values():
    from core.lineup_four_axes import compare
    rows = {str(i):dict(ability=i,star=i,star_rank=5-i,style='逃',corner=i) for i in range(1,5)}
    rows['5'] = dict(ability=90,withdrawn=True)
    before = deepcopy(rows)
    summary,notes = compare(rows)
    assert '4/4頭' in summary and '5' not in notes
    assert '全頭中央値（2.5）+1.5' in notes['4'] and '★同条件1位' in notes['4']
    assert '★同条件3位' in notes['2'] and '★同条件' not in notes['1']
    assert '逃げ複数' not in notes['4'] and rows == before
    rows['2']['ability'] = None
    assert '全頭中央値 未取得' in compare(rows)[1]['4']


def test_condition_badges_require_index_rank_and_four_known_runners():
    from core.lineup_four_axes import compare
    rows = {i: dict(star=90-i, star_rank=i) for i in range(1, 5)}
    rows[5] = dict(star_rank=1)
    rows[6] = dict(star=80)
    notes = compare(rows)[1]
    for no in (5, 6):
        assert '適性指数不明' not in notes[no] and '★同条件' not in notes[no]
    assert '★同条件' not in compare({i: rows[i] for i in (1, 2, 3)})[1][1]


def test_readable_opponent_comparisons():
    from core.lineup_four_axes import compare
    cells = {i:dict(ability=v) for i,v in enumerate([30.6,12.6,10,20])}
    notes = compare(cells)[1]
    assert '全頭中央値（16.3）+14.3' in notes[0]
    assert '全頭中央値（16.3）-6.3' in notes[2]
    assert '全頭中央値（2）±0' in compare({i:dict(ability=v) for i,v in enumerate([2,1,3])})[1][0]


@pytest.mark.parametrize('kg,alert', [(477,True),(478,True),(481,True),(482,False),(491,False),(492,False),(500,False),(518,False),(519,False),(522,False),(528,False),(529,True),(532,True),(533,True)])
def test_body_attention_uses_distance_outside_band(kg,alert):
    from core.lineup_four_axes import compare
    row = dict(jra_body_weight=kg,jra_body_weight_min=492,jra_body_weight_max=518,
               jra_body_weight_change=30,style='逃',corner=3)
    summary,notes = compare({'10':row,'6':dict(style='逃',corner=1)})
    assert '逃げ 2頭' in summary and '逃げ複数' not in notes['10']
    assert ('axis-watch' in notes['10']) is alert


def test_flow_board_separates_forecasts_and_excludes_withdrawals():
    from core.position_lanes import lanes_html
    from bs4 import BeautifulSoup
    view = [dict(no=i,third_rank=None if i==1 else i) for i in range(1,6)]
    cells = {str(i):dict(no=i,name=f'馬{i}',start_rank=i,corner=6-i,ability=i,
                        withdrawn=i==5) for i in range(1,6)}
    original = deepcopy(cells)
    doc = BeautifulSoup(lanes_html(view,cells),'html.parser')
    assert not doc.select('[data-flow-no="5"]')
    assert '未取得' in doc.select_one('.flow-s1 [data-flow-no="1"]').text
    assert [x['data-flow-no'] for x in doc.select('.flow-stat:first-of-type button')] == ['4','3','2']
    assert cells == original


def test_ver11_existing_negative_evidence_not_invented():
    from core.decision_evidence import existing_negative_evidence, comparison_warnings
    from core.axis_panel import pickup_facts
    from core.lineup_four_axes import compare
    from core.race_display_highlights import highlight
    horse={"mode":"jra","training":"C","candidate_evidence":{
        "minus":["展開：コース傾向と脚質（S想定）","調教C"],
        "audit":{"development":{"source":"course_development_mark/reason","facts":"S想定","reason":"コース傾向と脚質","bias":"前有利"}}}}
    row={"style":"差","weight_delta":2,"rest_days":70,"existing_negative_evidence":existing_negative_evidence(horse)}
    warnings=comparison_warnings(row)
    assert len(warnings)==3
    assert "調教C" not in warnings
    assert comparison_warnings({"training": "D"})==["調教D"]
    assert comparison_warnings({"training": "C", "existing_negative_evidence": ["調教C"]})==[]
    assert pickup_facts(row,4)["checks"] == warnings
    assert all(x in compare({"1":row})[1]["1"] for x in warnings)
    assert highlight(horse,row,"style")[0]=="focus-risk"
    horse["candidate_evidence"]["audit"]={}
    assert existing_negative_evidence(horse)==["調教C"]
    assert comparison_warnings({"style":"逃","corner":1})==[]
    assert not comparison_warnings(dict(row,withdrawn=True))


def test_recent_paired_count_does_not_require_known_body_weight_or_infer_missing_finishes():
    rows=[dict(label="前走",date="2026-11-10",finish=2),dict(label="2走前",date="2026-11-01",finish=4),
          dict(label="3走前",date="2026-10-10",finish=3)]
    out=project({},rows,"2026-12-16")
    assert (out['recent_paired_count'],out['recent_finish_count'])==(1,3)
    assert out['saved_paired_weights']['count']==0
    out=project({},[dict(rows[0],finish="—"),*rows[1:]],"2026-12-16")
    assert (out['recent_paired_count'],out['recent_finish_count'])==(0,2)
    out=project({},[dict(rows[0],date=rows[1]['date']),*rows[1:]],"2026-12-16")
    assert (out['recent_paired_count'],out['recent_finish_count'])==(0,1)
