from datetime import date
import pytest
from core.past_clock_evidence import clock, pace, going, corner4, early3f, facts, compact_html
from core.past_clock_reference import references, complete_podiums, key
from core.class_index_context import display_parse_class

def test_parsers_do_not_guess():
    assert clock("1:34.5")=="1:34.5"
    assert clock("1:60.5") is None
    assert pace(" H ")=="H" and pace("ハイ") is None
    assert going("稍")=="稍重"
    assert corner4("- - 6 5",16)==5
    assert corner4("6 5",16) is None
    assert corner4("1 2 3 9",8) is None
    assert early3f("前 35.2")==35.2 and early3f("前----") is None
    assert facts({"finish_time":"0:35.0","past_late3f_seconds":38.0})["past_late3f_seconds"] is None

def test_compact_missing_and_present():
    assert compact_html({},"run_latest")==""
    html=compact_html({"run_latest_finish_time":"1:34.5","run_latest_past_late3f_seconds":34.1,
                       "run_latest_past_pace":"H","run_latest_past_going":"稍","run_latest_past_corner4":5},"run_latest")
    assert "1:34.5 / 上34.1" in html
    assert "稍重" in html and "4角5" in html and "past-pace-H" in html

def sample(n,d,k):
    return [dict(race_id=str(n),horse_name=str(i),day=d,key=k,finish=i,finish_time=90.+i,late3f=35.+i,early_section=55.) for i in (1,2,3)]

def test_reference_podium_complete_and_earlier_only():
    k=("東京","芝",1600,"S")
    d=date(2026,11,1)
    rows=sample(1,d,k)+sample(2,date(2026,11,2),k)[:2]+sample(3,date(2026,11,3),k)
    assert len(complete_podiums(rows))==6
    ref=references(rows,date(2026,11,3),min_races=2)[0]
    assert ref["races"]==1 and ref["finish_median"] is None
    ref=references(rows,date(2026,11,4),min_races=2)[0]
    assert ref["races"]==2 and ref["finish_median"]==92.
    assert ref["late3f_median"]==37.

def test_reference_exact_condition():
    run=dict(venue="東京",surface="芝",distance=1600,
             class_context=display_parse_class("東京","2歳未勝利"),past_turn="左",
             past_going="良",past_pace="S")
    assert key(run)
    assert key(run)!=key(dict(run,past_pace="H"))
    assert key(run)!=key(dict(run,past_going="重"))
    assert key(dict(run,past_pace=None)) is None
    assert key(dict(run,past_turn=None)) is None


def test_result_page_supplements_named_late3f_only():
    from core.race_matchup_time_refresh import result_clock_facts,result_times
    rid="202605040101"
    html=f'<link rel="canonical" href="https://race.netkeiba.com/race/result.html?race_id={rid}">'
    html+='<table><tr><th>着順</th><th>馬名</th><th>タイム</th><th>上り</th></tr>'
    html+='<tr><td>2</td><td><a href="/horse/123/">保存馬1</a></td><td>1:35.2</td><td>36.5</td></tr></table>'
    assert result_clock_facts(html,rid)["保存馬1"]==dict(finish=2,finish_time="1:35.2",past_late3f_seconds=36.5)
    assert result_times(html,rid)["保存馬1"]==(2,"1:35.2")
    assert not result_clock_facts(html,"202605040102")
    assert result_clock_facts(html.replace("上り","他項目"),rid)["保存馬1"]["past_late3f_seconds"] is None


def test_result_page_explicit_historical_pace_going_corner():
    from core.race_matchup_time_refresh import result_clock_facts
    rid="202605040101"
    html=f'<link rel="canonical" href="https://race.netkeiba.com/race/result.html?race_id={rid}">'
    html+='<div class="RaceData01">芝1600m 天候:晴 馬場:良</div><div class="Race_HaronTime">ペース:M</div>'
    html+='<table><tr><th>着順</th><th>馬名</th><th>タイム</th><th>後3F</th><th>コーナー通過順</th></tr>'
    html+='<tr><td>2</td><td><a href="/horse/123/">保存馬1</a></td><td>1:35.2</td><td>36.5</td><td>3-4-4-5</td></tr></table>'
    row=result_clock_facts(html,rid)["保存馬1"]
    assert row["past_pace"]=="M" and row["past_going"]=="良" and row["past_corner4"]==5
    assert row["past_late3f_seconds"]==36.5
    assert "past_corner4" not in result_clock_facts(html.replace("3-4-4-5","4-5"),rid)["保存馬1"]


def test_late3f_rank_full_field_ties_and_missing():
    from core.race_matchup_time_refresh import result_clock_facts
    from core.past_clock_evidence import late_label
    rid="202605040101"
    html=f'<link rel="canonical" href="https://race.netkeiba.com/race/result.html?race_id={rid}">'
    html+='<div class="RaceData02">3歳以上 4頭</div><table><tr><th>着順</th><th>馬名</th><th>タイム</th><th>後3F</th></tr>'
    for n,t in enumerate(("35.1","34.0","34.0","35.0"),1):
        html+=f'<tr><td>{n}</td><td><a href="/horse/{n}/">馬{n}</a></td><td>1:35.2</td><td>{t}</td></tr>'
    html+="</table>"
    rows=result_clock_facts(html,rid)
    assert [rows["馬"+str(n)]["past_late3f_rank"] for n in range(1,5)]==[4,1,1,3]
    assert late_label(rows["馬2"])=="34.0秒（1位/4頭）"
    for partial in (html.replace("4頭","5頭"),html.replace("35.1","---"),html.replace("4頭","")):
        assert all("past_late3f_rank" not in r for r in result_clock_facts(partial,rid).values())
    cells={"run_latest_"+k:v for k,v in rows["馬2"].items()}
    assert 'class="late3f-top"' in compact_html(cells,"run_latest")
    assert "1位" in compact_html(cells,"run_latest")
    assert facts(dict(rows["馬2"],past_late3f_field=0))["past_late3f_rank"] is None

def test_single_horse_past_race_is_refreshed(monkeypatch):
    from core.race_matchup_time_refresh import fetch_missing_times
    import core.race_matchup_time_refresh as refresh
    rid="202605040101"
    run=dict(date="2026-10-01",race_id=rid,venue="東京",distance=1600,surface="芝",
             finish=2,finish_time="1:35.2",past_late3f_seconds=36.5)
    horse=dict(no="1",name="馬1",mode="jra",race_context={"race_date":"2026-12-06"},
               explorer_facts={"runs":[run]})
    html=f'<link rel="canonical" href="https://race.netkeiba.com/race/result.html?race_id={rid}">'
    html+='<div class="RaceData02">2頭</div><table><tr><th>着順</th><th>馬名</th><th>タイム</th><th>上り</th></tr>'
    html+='<tr><td>1</td><td><a href="/horse/2/">馬2</a></td><td>1:35.1</td><td>36.7</td></tr>'
    html+='<tr><td>2</td><td><a href="/horse/1/">馬1</a></td><td>1:35.2</td><td>36.5</td></tr></table>'
    class Response:
        content=html.encode("utf-8")
        def raise_for_status(self):pass
    calls=[]
    def get(url,**kw):
        calls.append(url)
        return Response()
    monkeypatch.setattr(refresh.requests,"get",get)
    histories,n=fetch_missing_times([horse],"202607060901","2026-12-06")
    assert n==1 and len(calls)==1
    assert histories["1"][0]["past_late3f_rank"]==1


def test_historical_database_fallback_matches_real_result_shape(monkeypatch):
    from core.race_matchup_time_refresh import result_clock_facts,fetch_missing_times
    import core.race_matchup_time_refresh as refresh
    rid="202606030110"
    # Minimal fixture of the publicly reported 2026-03-28 Nakayama 10R result.
    values=[("ダノンバーボン","1:50.9","37.3"),("ドンエレクトス","1:51.5","38.2"),
            ("チャーリー","1:51.5","37.4"),("イッテラッシャイ","1:51.7","37.8"),
            ("サンライズケヴィン","1:52.5","39.1"),("サンダーヴィント","1:52.8","38.7"),
            ("テーオーカイザー","1:54.5","40.7"),("リベッチオ","1:55.1","41.0"),
            ("ラッキーキッド","1:55.1","41.3"),("アメリカンスタイル","1:55.3","40.9")]
    html=f'<link rel="canonical" href="https://db.netkeiba.com/race/{rid}/">'
    html+='<table><tr><th>着<br>順</th><th>馬名</th><th>タイム</th><th>上り</th></tr>'
    for n,(name,t,l) in enumerate(values,1):
        html+=f'<tr><td>{n}</td><td><a href="/horse/{n}/">{name}</a></td><td>{t}</td><td>{l}</td></tr>'
    html+='</table>'
    row=result_clock_facts(html,rid,expected_heads=10)["チャーリー"]
    assert row["past_late3f_rank"]==2 and row["past_late3f_seconds"]==37.4
    assert row["finish_time"]=="1:51.5"
    assert "past_late3f_rank" not in result_clock_facts(html,rid,expected_heads=11)["チャーリー"]
    assert result_clock_facts(html,"202606030111",expected_heads=10)=={}
    run=dict(date="2026-03-28",race_id=rid,venue="中山",distance=1800,surface="ダ",
             finish=3,past_head_count=10)
    horse=dict(no="16",name="チャーリー",mode="jra",race_context={"race_date":"2026-12-06"},
               explorer_facts={"runs":[run]})
    calls=[]
    class Response:
        def __init__(self,content): self.content=content.encode("utf-8")
        def raise_for_status(self):pass
    def get(url,**kw):
        calls.append(url)
        return Response(html if "db.netkeiba.com" in url else "<html>unavailable</html>")
    monkeypatch.setattr(refresh.requests,"get",get)
    histories,n=fetch_missing_times([horse],"202607060901","2026-12-06")
    assert n==1 and len(calls)==2
    assert histories["16"][0]["past_late3f_rank"]==2

def test_legacy_history_preserves_observed_clock_fields():
    from core.game_ui_frames import saved_class_evidence
    source={"_past_runs":[dict(date="2026-03-28",race_id="202606030110",venue="中山",
        distance=1800,surface="ダ",finish=3,head_count=10,finish_time="1:51.5",
        past_late3f_seconds=37.4,past_late3f_rank=2,past_late3f_field=10,
        past_pace="H",past_going="重",past_corner4=7)]}
    row=saved_class_evidence(source)[0]
    assert row["past_late3f_seconds"]==37.4 and row["past_late3f_rank"]==2
    assert row["past_pace"]=="H" and row["past_going"]=="重"


def test_champions_cup_legacy_nar_start_is_not_lost():
    from core.game_ui_frames import saved_class_evidence, supplement_class_facts,historical_venue
    from core.race_matchup_display import _history
    from core.race_explorer_columns import _past_class
    source={"_past_runs":[dict(label="前走",position=1,race_date="2026-09-30",
        race_id="202643093011",racecourse="",surface="ダ",distance=1800,direction="左",
        race_name="第73回日本テレビ盃 JpnII",value=96,class_label="G2")]}
    saved=saved_class_evidence(source)[0]
    assert saved["venue"]=="船橋"
    assert _past_class(saved,"jra")=="Jpn2"
    original=dict(saved,venue="未取得",label="前走",condition="ダ1800m・左",time_index=96)
    facts=dict(runs=[original],saved_class_history=[original])
    supplement_class_facts(facts,[saved],"2026-12-06")
    run=facts["runs"][0]
    assert run["venue"]=="船橋" and run["time_index"]==96 and "船橋" in run["condition"]
    h=dict(no="11",name="ミッキーファイト",mode="jra",race_context={"race_date":"2026-12-06"},explorer_facts=facts)
    history,_=_history(h)
    assert "202643093011" in history
    assert historical_venue("202643093011","2026-09-29") is None
    assert historical_venue("202643093011","2026-09-30")=="船橋"


def test_independent_result_source_routes_and_reads_named_columns():
    from core.historical_result_alternates import alternate_url,parse_result
    rid="202643093011"
    run=dict(date="2026-09-30",venue="船橋")
    url=alternate_url(rid,run)
    assert "keiba.go.jp" in url and "k_babaCode=19" in url
    html='<h4>2026年9月30日（水） 船 橋 第11競走 競走成績 2頭</h4>'
    html+='<table><tr><th>着順</th><th>馬名</th><th>タイム</th><th>上り3F</th><th>通過順</th></tr>'
    html+='<tr><td>1</td><td>ミッキーファイト</td><td>1:52.1</td><td>36.8</td><td>3-3-3-1</td></tr>'
    html+='<tr><td>2</td><td>テスト馬</td><td>1:52.7</td><td>37.4</td><td>1-1-1-2</td></tr></table>'
    rows=parse_result(html,url,rid,run,2)
    assert rows["ミッキーファイト"]["past_late3f_seconds"]==36.8
    assert rows["ミッキーファイト"]["past_late3f_rank"]==1
    assert parse_result(html.replace("9月30日","9月29日"),url,rid,run,2)=={}
    assert parse_result(html,url.replace("k_raceNo=11","k_raceNo=10"),rid,run,2)=={}
    assert alternate_url("202608050211",dict(date="2026-11-08",venue="京都"))=="https://sports.yahoo.co.jp/keiba/race/result/2608050211"
