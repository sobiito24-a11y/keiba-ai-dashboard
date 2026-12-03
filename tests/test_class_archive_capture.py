from copy import deepcopy
from datetime import datetime, timezone, timedelta
import json
from core.class_archive_capture import capture, merge, export, SCHEMA

NOW=datetime(2026,12,3,13,tzinfo=timezone(timedelta(hours=9)))
RID="202605050811"

def fixture():
    run=dict(date="2026-11-15",race_id="202605050411",venue="東京",surface="ダ",distance=1600,finish=2,time_index=90)
    old=[dict(no="5",name="馬A",explorer_facts=dict(runs=[run],saved_class_history=[run]))]
    shown=deepcopy(old)
    shown[0]["explorer_facts"]["runs"][0]["class_raw"]="2勝クラス"
    return old,shown

def test_capture_preserves_original_index_and_actual_observation_time():
    old,shown=fixture()
    before=deepcopy(old)
    rows=capture(old,shown,RID,"2026-11-30",now=NOW)
    assert rows and all(r["time_index"]==90 and r["observed_at"].startswith("2026-12-03") for r in rows)
    assert old==before
    book=merge({},rows)
    assert len(merge(book,rows))==len(book)==1
    assert json.loads(export(book))["schema"]==SCHEMA

def test_conflicting_identity_and_unknown_class_not_saved():
    old,shown=fixture()
    shown[0]["explorer_facts"]["runs"][0]["finish"]=1
    assert not capture(old,shown,RID,"2026-11-30",now=NOW)
    old,shown=fixture()
    shown[0]["name"]="別馬"
    assert not capture(old,shown,RID,"2026-11-30",now=NOW)

def test_live_observation_cannot_be_backdated():
    old,shown=fixture()
    assert not capture(old,shown,RID,"2026-12-04",now=NOW)
