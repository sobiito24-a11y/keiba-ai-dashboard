from copy import deepcopy
from core.event_past_history_batch import KEY,minimal_view,collect,enrich_event,restore
from core.prediction_snapshot import keiba_bytes,load_keiba,restore_prediction_result
from tests.test_final_candidate_archive import _saved_event,_view
from core.race_explorer_columns import records
from core.game_race_ui import document
from bs4 import BeautifulSoup


def fixture():
    event=_saved_event("jra")
    race=event["races"][0]
    race["prediction_result"]["race_info"]["race_date"]=race["date"]
    table=race["prediction_result"]["overall_table"]
    table["columns"].append("_past_runs")
    table["records"][0]["_past_runs"]=[dict(label="前走",race_date="2026-07-01",race_id="202605030101",
         racecourse="東京",surface="芝",distance=1600,direction="左",position=2,value=80)]
    return event


def test_batch_archive_preserves_predictions_and_restores_normal_html(monkeypatch):
    import core.event_past_history_batch as batch
    import requests
    event=fixture()
    race=event["races"][0]
    before=deepcopy(race["prediction_result"])
    view=minimal_view(race)
    assert len(view)==8
    no=str(race["prediction_result"]["overall_table"]["records"][0]["馬番"])
    raw=next(h for h in view if h["no"]==no)["explorer_facts"]["runs"][0]
    def unavailable(*args,**kwargs):
        raise requests.ConnectionError("test")
    def results(view,rid,date,**kw):
        assert kw["result_cache"] is not None
        return {no:[dict(raw,finish_time="1:34.5",past_late3f_seconds=34.1,
              past_late3f_rank=2,past_late3f_field=12,past_head_count=12,
              past_initial_position=7,past_last_position=4)]},1
    monkeypatch.setattr(batch.requests,"get",unavailable)
    monkeypatch.setattr(batch,"fetch_missing_times",results)
    updated,report=enrich_event(event,"jra")
    assert event["races"][0].get(KEY) is None
    assert updated["races"][0]["prediction_result"]==before
    assert report[0]["past_late3f_seconds"]==1
    reloaded=load_keiba(keiba_bytes(updated))["races"][0]
    result=restore_prediction_result(reloaded)
    restored=restore(_view(result),reloaded)
    cell=records(restored)[no]
    assert cell["run_latest_past_late3f_seconds"]==34.1
    html=BeautifulSoup(document(restored,reloaded["race_id"]),"html.parser")
    text=html.select_one(f'tr[data-horse="{no}"] td.col-run_latest').text
    assert "上34.1" in text and "2位" in text and "序盤7→終盤4" in text
    bad=deepcopy(reloaded)
    bad[KEY]["horses"][no]["name"]="別馬"
    assert records(restore(_view(result),bad))[no].get("run_latest_past_late3f_seconds") is None


def test_batch_scope_and_failure_isolation():
    event=fixture()
    other=deepcopy(event["races"][0])
    other["race_id"]="202605040102"
    other["race_mode"]="nar"
    event["races"].append(other)
    calls=[]
    def collector(race,cache,**kwargs):
        calls.append(race["race_id"])
        raise ValueError("failure")
    updated,report=enrich_event(event,"jra",collector=collector)
    assert len(calls)==len(report)==1 and report[0]["status"]=="error"
    assert updated==event
