from datetime import date
import pytest
from core.youth_evaluation_trial import candidates, last_finish, race_type, review


def test_race_type_is_explicit():
    def race(header,mode="jra"):
        return {"race_mode":mode,"prediction_result":{"race_info":{"race_data2":header}}}
    assert race_type(race("サラ系２歳 未勝利"))=="maiden"
    assert race_type(race("サラ系2歳 1勝クラス"))=="one_win"
    assert race_type(race("サラ系2歳 新馬"))=="newcomer"
    assert race_type(race("サラ系2歳 2歳 9頭","nar"))=="nar_youth"
    assert race_type(race("サラ系3歳以上 1勝クラス")) is None
    assert race_type(race("サラ系2歳以上")) is None


def test_last_finish_no_retro_or_substitution():
    target=date(2026,12,5)
    rows=[dict(label="前走",date="2026-11-07",finish="3着"),
          dict(label="2走前",date="2026-10-06",finish="1着")]
    assert last_finish(rows,target)==3
    assert last_finish(rows[1:],target) is None
    assert last_finish([dict(rows[0],date="2026-12-05")],target) is None
    assert last_finish([dict(rows[0],finish="取消")]+rows[1:],target) is None


def test_candidates_leave_missing_last_neutral():
    a=candidates(.3,3,1)
    b=candidates(.3,None,None)
    assert a["last_medium"]-a["baseline"]==pytest.approx(.5)
    assert b["last_medium"]==b["baseline"]
    assert "shrink_only" not in b
    assert candidates(.3,4,3)["last_medium"]==a["baseline"]
    with pytest.raises(ValueError): candidates(float("nan"),3,1)


def test_no_data_is_not_a_failure():
    assert review([])["comparisons"]==[]


def test_normalized_finish_and_missingness():
    from core.youth_past_evidence import finish_quality, parse_head_count, parse_late3f
    assert finish_quality(5,16)==pytest.approx(11/15)
    assert finish_quality(5,6)==pytest.approx(1/5)
    assert finish_quality(8,6) is None
    assert parse_head_count("１６頭","３着")==16
    assert parse_late3f("後 38.6")==38.6
    assert parse_late3f("RankData_7") is None
    assert parse_late3f("未取得") is None
    a=candidates(.3,5,1,heads=16)
    b=candidates(.3,5,1,heads=6)
    assert a["finish_quality"]>b["finish_quality"]
    assert candidates(.3,5,1)["finish_quality"]==a["baseline"]
    assert candidates(.3,5,1)["margin_reference"]==a["baseline"]
    assert candidates(.3,5,1,margin="(0.2)",past_distance=1600)["margin_reference"]>a["baseline"]
    assert candidates(.3,5,1,margin="(-0.2)",past_distance=1600)["margin_reference"]==a["baseline"]
