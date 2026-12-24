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
    assert n==1 and len(calls)==3 and "sports.yahoo.co.jp" in calls[0]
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
    assert n==1 and len(calls)==3 and "sports.yahoo.co.jp" in calls[0]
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


# Sectional fields transcribed from two complete published JRA result tables.
SPORTS_RESULT_CASES = [{"id":"202608050211","data":[["1","11","ロードクロンヌ","1:49.6","03-03-03-03","36.2"],["2","8","テスティモーネ","1:49.8","01-01-01-01","36.8"],["3","3","パシアンジャン","1:50.1","03-05-03-03","36.6"],["4","5","ヴァルツァーシャル","1:50.2","10-10-09-08","36.1"],["5","10","ムルソー","1:50.2","02-02-02-02","37.1"],["6","4","ビービークローサー","1:50.3","13-13-13-09","35.8"],["7","1","トリポリタニア","1:50.3","07-07-07-06","36.5"],["8","15","ショウナンバンライ","1:50.5","06-05-03-05","37.0"],["9","12","サイモンザナドゥ","1:50.7","10-10-09-10","36.6"],["10","7","マイノワール","1:51.3","15-15-14-13","36.5"],["11","14","ルシュヴァルドール","1:51.4","14-14-14-14","36.6"],["12","9","ラムジェット","1:51.5","16-16-16-16","36.3"],["13","6","シゲルショウグン","1:51.7","07-07-06-06","38.0"],["14","13","レヴォントゥレット","1:52.0","09-09-08-10","38.0"],["15","16","シリウスコルト","1:52.1","12-12-12-12","37.7"],["16","2","バスタードサフラン","1:54.2","03-03-09-15","40.0"]],"venue":"京都","date":"2026-11-08","name":"ロードクロンヌ","late":36.2},{"id":"202605050311","data":[["1","15","ルヴァレドクール","1:35.3","01-01","36.1"],["2","1","ダノンフィーゴ","1:35.3","11-11","35.3"],["3","13","ライノ","1:35.3","02-02","36.0"],["4","7","ヘニーガイスト","1:35.4","04-04","35.9"],["5","10","ジェイパームス","1:35.5","12-11","35.4"],["6","12","ロックターミガン","1:35.7","12-11","35.6"],["7","11","ドンエレクトス","1:35.8","02-02","36.5"],["8","3","バトルクライ","1:35.9","15-14","35.5"],["9","16","ジャスティンアース","1:35.9","04-04","36.4"],["10","4","アピーリングルック","1:35.9","08-08","36.1"],["11","9","トリリオンボーイ","1:35.9","16-16","34.8"],["12","2","クールブロン","1:36.0","09-08","36.1"],["13","14","ハセドン","1:36.1","12-14","35.8"],["14","5","オメガギネス","1:36.2","09-08","36.3"],["15","6","ドンインザムード","1:36.4","06-04","36.8"],["16","8","エンペラーワケア","1:38.8","06-04","39.2"]],"venue":"東京","date":"2026-11-14","name":"ルヴァレドクール","late":36.1}]

@pytest.mark.parametrize("case", SPORTS_RESULT_CASES)
def test_real_jra_result_rows_reach_ordinary_ui(case,monkeypatch):
    from core.historical_result_alternates import alternate_url,parse_result
    from core.race_matchup_time_refresh import fetch_missing_times
    from core.race_class_history_ui import _overlay
    from core.race_explorer_columns import records
    from core.race_explorer_ui import lineup_html
    from bs4 import BeautifulSoup
    import core.race_matchup_time_refresh as refresh
    rid=case["id"]; when=case["date"]; venue=case["venue"]
    d=date.fromisoformat(when)
    run=dict(date=when,race_id=rid,venue=venue,distance=1800 if venue=="京都" else 1600,surface="ダ",finish=1,time_index=113,label="前走",finish_time=case["data"][0][3])
    url=alternate_url(rid,run)
    html=f'<div class="hr-predictRaceInfo"><div class="hr-predictRaceInfo__raceNumber">11R</div><div>{d.year}年{d.month}月{d.day}日</div><div>5回{venue}2日</div><span>馬場：<div>良</div></span></div>'
    html+='<table class="hr-table"><tr><th>着順</th><th>馬番</th><th>馬名<p>性齢/馬体重/B</p></th><th>タイム<p>着差</p></th><th>通過順位<p>上がり3Fタイム</p></th></tr>'
    for f,no,name,t,passing,late in case["data"]:
        html+=f'<tr><td>{f}</td><td>{no}</td><td><a>{name}</a><p>牡5</p></td><td>{t}<p>-</p></td><td>{passing}<p>{late}</p></td></tr>'
    html+='</table>'
    rows=parse_result(html,url,rid,run,16)
    assert len(rows)==16 and rows[case["name"]]["past_late3f_seconds"]==case["late"]
    rank=1+sum(float(row[-1])<case["late"] for row in case["data"])
    assert rows[case["name"]]["past_late3f_rank"]==rank
    from tests.test_race_explorer_ui import field
    _,_,info,view=field("jra",9)
    h=view[0];h.update(name=case["name"],race_context=dict(race_date="2026-12-06"))
    h["explorer_facts"].update(runs=[run],saved_class_history=[run])
    class Response:
        content=html.encode("utf-8")
        def raise_for_status(self):pass
    calls=[]
    def get(u,**kw):
        calls.append(u)
        response=Response();response.url=u
        if u==url:
            assert "Windows" in kw["headers"]["User-Agent"]
        else:
            # A short passing sequence without labelled turns is not
            # enough for 4角; exercise the remaining verified-source fallbacks.
            response.content=b'<html></html>'
        return response
    monkeypatch.setattr(refresh.requests,"get",get)
    histories,n=fetch_missing_times([h],"202607040211","2026-12-06")
    assert n==1 and calls[0]==url
    assert len(calls)==(1 if case['name']=='ロードクロンヌ' else 3)
    shown=_overlay([h],histories,"2026-12-06")
    cells=records(shown)[str(h["no"])]
    assert cells["run_latest_past_late3f_seconds"]==case["late"]
    doc=BeautifulSoup(lineup_html(shown),"html.parser")
    cell=doc.select_one("td.col-run_latest")
    assert f"上{case['late']:.1f}" in cell.text and f"{rank}位" in cell.text


def test_jra_result_without_canonical_requires_exact_final_url_and_table():
    from core.race_matchup_time_refresh import result_clock_facts
    rid="202605050608"
    url=f"https://race.netkeiba.com/race/result.html?race_id={rid}"
    # Exact header and sectional field shape of the reported Tokyo 8R history.
    html='<div class="RaceData02"><span>東京</span><span>16頭</span></div>'
    html+='<table id="All_Result_Table"><tr><th>着<br>順</th><th>馬名</th><th>タイム</th><th>後3F</th></tr>'
    html+='<tr><td>2</td><td><a href="https://db.netkeiba.com/horse/2023103696">マーゴットサンズ</a></td><td>1:24.3</td><td>37.0</td></tr></table>'
    assert result_clock_facts(html,rid)=={}
    row=result_clock_facts(html,rid,response_url=url)["マーゴットサンズ"]
    assert row["finish_time"]=="1:24.3" and row["past_late3f_seconds"]==37.0
    assert "past_late3f_rank" not in row
    assert result_clock_facts(html,rid,response_url=url.replace(rid,"202605050609"))=={}
    assert result_clock_facts(html.replace("All_Result_Table","other"),rid,response_url=url)=={}
    assert result_clock_facts('<link rel="canonical" href="'+url.replace(rid,"202605050609")+'">'+html,rid,response_url=url)=={}

def test_jra_provider_audit_tracks_received_and_matched_sectionals(monkeypatch):
    from core.race_matchup_time_refresh import fetch_missing_times
    import core.race_matchup_time_refresh as refresh
    rid="202605050608"
    run=dict(label="前走",date="2026-11-23",race_id=rid,venue="東京",distance=1400,
             surface="ダ",finish=2,finish_time="1:24.3")
    horse=dict(no="3",name="マーゴットサンズ",mode="jra",race_context={"race_date":"2026-12-06"},
               explorer_facts={"runs":[run]})
    html='<div class="RaceData02">東京 16頭</div><table id="All_Result_Table"><tr><th>着順</th><th>馬名</th><th>タイム</th><th>後3F</th></tr>'
    html+='<tr><td>2</td><td><a href="/horse/2023103696">マーゴットサンズ</a></td><td>1:24.3</td><td>37.0</td></tr></table>'
    class Response:
        def __init__(self,url):
            self.url=url
            self.content=(html if "race.netkeiba.com" in url else "<html></html>").encode()
        def raise_for_status(self):pass
    monkeypatch.setattr(refresh.requests,"get",lambda u,**kw:Response(u))
    audit=[]
    histories,n=fetch_missing_times([horse],"202607040212","2026-12-06",audit=audit)
    assert n==1 and histories["3"][0]["past_late3f_seconds"]==37.0
    assert next(a for a in audit if a["provider"]=="race.netkeiba.com")["matched_sectional"]==1
    assert next(a for a in audit if a["provider"]=="sports.yahoo.co.jp")["matched_sectional"]==0


def test_first_section_and_position_are_independent_of_finish_and_late_rank():
    from core.past_clock_evidence import initial_position, compact_html, early_label
    from core.race_matchup_time_refresh import result_clock_facts
    assert initial_position("- - 8 5",16)==8
    assert initial_position("03-02",16)==3
    assert initial_position("17-2",16) is None
    assert initial_position("36.5",16) is None
    rid="202605050608"
    html=f'<link rel="canonical" href="https://race.netkeiba.com/race/result.html?race_id={rid}">'
    html+='<div class="RaceData02">3頭</div><table><tr><th>着順</th><th>馬名</th><th>タイム</th><th>前3F</th><th>後3F</th><th>通過順</th></tr>'
    for i,(early,late,pos) in enumerate(((36.5,35.0,"3-2"),(35.5,36.5,"1-1"),(35.5,37.0,"2-3")),1):
        html+=f'<tr><td>{i}</td><td><a href="/horse/{i}/">馬{i}</a></td><td>1:24.3</td><td>{early}</td><td>{late}</td><td>{pos}</td></tr>'
    html+='</table><table><tr><th>3コーナー</th><td>1,2,3</td></tr><tr><th>4コーナー</th><td>1,3,2</td></tr></table>'
    rows=result_clock_facts(html,rid)
    assert [rows["馬"+str(i)]["past_early3f_rank"] for i in (1,2,3)]==[3,1,1]
    assert rows["馬1"]["past_initial_position"]==3 and rows["馬1"]["past_corner4"]==2
    cells={"run_latest_"+k:v for k,v in rows["馬1"].items()}
    cells["run_latest_historical_jra"]=True
    out=compact_html(cells,"run_latest")
    assert "前36.5" in out and "序盤3→4角2" in out and "後35.0" in out
    assert early_label(rows["馬1"])=="36.5秒（3位/3頭）"
    partial=result_clock_facts(html.replace("36.5</td><td>35.0","---</td><td>35.0"),rid)
    assert all("past_early3f_rank" not in r for r in partial.values())
    cells["run_latest_historical_jra"]=False
    assert "前36.5" not in compact_html(cells,"run_latest")
    assert "序盤3→4角2" in compact_html(cells,"run_latest")


def test_passing_endpoints_from_newspaper_boxes_and_two_corner_result():
    from core.past_clock_evidence import passing_endpoints,compact_html
    from core.race_matchup_time_refresh import result_clock_facts
    assert passing_endpoints("- - 2 2",16)==(2,2)
    assert passing_endpoints("2 2 2 1",12)==(2,1)
    assert passing_endpoints("- - 8 10",16)==(8,10)
    assert passing_endpoints("02-01",12)==(2,1)
    assert passing_endpoints("2 3 - -",12)==(2,3)
    assert passing_endpoints("- - - -",16)==(None,None)
    assert passing_endpoints("- - - 1",16)==(None,None)
    assert passing_endpoints("1 - - -",16)==(None,None)
    assert passing_endpoints("- - 17 2",16)==(None,None)
    rid="202605050608"
    html=f'<link rel="canonical" href="https://race.netkeiba.com/race/result.html?race_id={rid}">'
    html+='<table id="All_Result_Table"><tr><th>着順</th><th>馬名</th><th>タイム</th><th>後3F</th><th>コーナー<br/>通過順</th></tr>'
    html+='<tr><td>2</td><td><a href="/horse/2023103696">マーゴットサンズ</a></td><td>1:24.3</td><td>37.0</td><td>2-2</td></tr></table>'
    row=result_clock_facts(html,rid)["マーゴットサンズ"]
    assert row["past_initial_position"]==row["past_last_position"]==2
    assert "past_corner4" not in row
    cells={"run_latest_"+k:v for k,v in row.items()}
    rendered=compact_html(cells,"run_latest")
    assert "序盤2→終盤2" in rendered and "上37.0" in rendered
    cells["run_latest_past_corner4"]=2
    assert "序盤2→4角2" in compact_html(cells,"run_latest")

def test_running_observation_does_not_stop_at_rank_only():
    from core.race_matchup_time_refresh import complete_running_observation
    assert not complete_running_observation({"past_late3f_rank":1})
    assert not complete_running_observation({"past_late3f_rank":1,"past_initial_position":2})
    assert not complete_running_observation({"past_late3f_rank":1,"past_initial_position":2,"past_last_position":1})
    assert complete_running_observation({"past_late3f_rank":1,"past_initial_position":2,"past_last_position":1,"past_corner4":1})
    assert not complete_running_observation({"past_late3f_rank":1}, {"past_initial_position","past_last_position"})
    assert complete_running_observation({"past_late3f_rank":1}, {"past_initial_position","past_last_position","past_corner4"})
    assert complete_running_observation({"past_late3f_rank":1}, {"past_initial_position","past_last_position"},require_corner4=False)

def test_oi_official_short_corner_labels_complete_existing_partial_observation(monkeypatch):
    """NAR 2026/11/30 Oi 1R: シューキング 6-6, 3角/4角 explicitly published."""
    from core.historical_result_alternates import alternate_url,parse_result
    from core.race_matchup_time_refresh import fetch_missing_times
    import core.race_matchup_time_refresh as refresh
    rid='202644113001'
    run=dict(date='2026-11-30',race_id=rid,venue='大井',distance=1200,surface='ダ',
             finish=2,finish_time='1:15.6',past_going='重',past_pace='M',past_late3f_seconds=38.3,
             past_late3f_rank=3,past_late3f_field=15,past_head_count=15,
             past_initial_position=6,past_last_position=6,label='前走')
    url=alternate_url(rid,run)
    html='<h4>2026年11月30日（月） 大 井 第1競走 競走成績 15頭</h4>'
    html+='<table><tr><th>着順</th><th>馬番</th><th>馬名</th><th>所属</th><th>タイム</th><th>上がり3F</th><th>コーナー通過順</th></tr>'
    html+='<tr><td>1</td><td>8</td><td>ヘニーアイリス</td><td>大井</td><td>1:15.4</td><td>38.8</td><td>1-1</td></tr>'
    html+='<tr><td>2</td><td>11</td><td>シューキング</td><td>大井</td><td>1:15.6</td><td>38.3</td><td>6-6</td></tr></table>'
    summary='<h4>全馬コーナー通過順</h4><table><tr><td>３角</td><td>8-3,(5,6),4,11</td></tr><tr><td>４角</td><td>8-3,6,4,5,(14,11,13)</td></tr></table>'
    partial=parse_result(html,url,rid,run,15)
    assert 'past_corner4' not in partial['シューキング']
    parsed=parse_result(html+summary,url,rid,run,15)
    assert parsed['シューキング']['past_corner4']==6
    assert parsed['ヘニーアイリス']['past_corner4']==1
    assert 'past_corner4' not in parse_result(html+summary.replace('４角','２角'),url,rid,run,15)['シューキング']
    class Response:
        def __init__(self,u):self.url=u;self.content=(html+summary).encode()
        def raise_for_status(self):pass
    calls=[]
    def get(u,**kwargs):
        calls.append(u);return Response(u)
    monkeypatch.setattr(refresh.requests,'get',get)
    h=dict(no='1',name='シューキング',mode='nar',race_context={'race_date':'2026-12-24'},
           explorer_facts={'runs':[run]})
    out,jobs=fetch_missing_times([h],'202644122401','2026-12-24')
    assert jobs==1 and calls==[url] and out['1'][0]['past_corner4']==6
    assert run.get('past_corner4') is None


def test_result_corner4_requires_published_labels_for_short_sequences():
    from core.past_clock_evidence import result_corner4
    assert result_corner4('6-6',{3,4},15)==6
    assert result_corner4('06-04',{3,4},12)==4
    assert result_corner4('5-5-2',{2,3,4},15)==2
    assert result_corner4('1-2',{1,2},15) is None
    assert result_corner4('1-2',{1,3,4},15) is None
    assert result_corner4('2-17',{3,4},15) is None
    assert result_corner4('1-1',set(),15) is None
    assert result_corner4('- - 8 10',set(),16)==10
