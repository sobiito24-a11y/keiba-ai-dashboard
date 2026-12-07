from bs4 import BeautifulSoup
from core.newspaper_incidents import newspaper_blinkers, incident_labels
from core.race_explorer_ui import _cell

RID="202607010104"
def newspaper(rows):
    return f'<link rel="canonical" href="https://race.netkeiba.com/race/newspaper.html?race_id={RID}">'+rows

def entry(no,name,marker,past=""):
    return f'<dl class="HorseList"><dt class="Waku_Horse">{no}</dt><dt class="HorseName"><a>{name}</a>{marker}</dt><dd class="Past_Wrapper">{past}</dd></dl>'

def test_equipment_identity_and_unknown():
    html=newspaper(entry(1,"馬一",'<span class="Blinker" style="color:red">B</span>')+
                   entry(2,"馬二",'<span title="ブリンカー着用">B</span>')+
                   entry(3,"馬三","",'<span title="初ブリンカー">B</span>')+
                   entry(4,"馬四",'<span title="ブリンカー非着用">なし</span>'))
    names={"1":"馬一","2":"馬二","3":"馬三","4":"馬四"}
    assert newspaper_blinkers(html,RID,names)=={"1":"初B","2":"B","4":"なし"}
    assert newspaper_blinkers(html,"202607010105",names)=={}
    assert "1" not in newspaper_blinkers(html,RID,{**names,"1":"別馬"})
    assert "1" not in newspaper_blinkers(html+entry(1,"馬一",""),RID,names)

def test_incidents_only_from_published_position_annotation():
    html='<li class="Past"><div class="Data20"><span class="Corner">12<small>出遅れ</small></span><span>10</span><span title="直線不利">8</span></div></li>'
    assert incident_labels(BeautifulSoup(html,"html.parser"))=="出遅れ／直線不利"
    html='<li class="Past"><div class="Data20">12 10 8</div></li>'
    assert incident_labels(BeautifulSoup(html,"html.parser"))==""

def test_blinker_display_does_not_infer_first():
    h={"no":"1","name":"馬一","current_blinker":"初B"}
    text=_cell(h,{"name":"馬一","age":"牡3"},"name")
    assert "初B" in text and "初ブリンカー" in text
    assert "初B" not in _cell({"no":"1","name":"馬一"},{"name":"馬一","age":"牡3"},"name")


def test_public_yuma_racecard_actual_initial_blinker_structure():
    from core.newspaper_incidents import yuma_blinkers
    identity={"mode":"jra","race_id":"202607040104","horses":[
        {"horse_no":1,"name":"ホウキフジ"},{"horse_no":2,"name":"コルシカ"},
        {"horse_no":3,"name":"エクセルブリーズ"}]}
    info={"race_date":"2026-12-05","venue":"中京"}
    url="https://www.keiba.jp/db/race/202612050704/"
    def row(n,name,marker):
        return f'<tr><td class="waku horse-number">{n}</td><td class="horse-detail"><div class="line_1st"><a><h3 class="name">{name}</h3></a>{marker}<span class="riding-style">◁◁◁◀</span></div></td></tr>'
    page='<table class="racecard-table_top" data-opdt="20261205" data-rcoursecd="07" data-rno="04">'+row(1,"ホウキフジ",'<span class="bold">初B</span>')+row(2,"コルシカ","")+row(3,"エクセルブリーズ",'<span class="bold">B</span>')+'</table>'
    assert yuma_blinkers(page,url,identity,info)=={"1":"初B","2":"なし","3":"B"}
    assert not yuma_blinkers(page,url.replace("0704","0705"),identity,info)
    assert not yuma_blinkers(page.replace("コルシカ","別馬"),url,identity,info)
    assert not yuma_blinkers(page.replace('data-rno="04"','data-rno="05"'),url,identity,info)


def test_official_jra_racecard_blinker_icon_in_number_column():
    from core.newspaper_incidents import official_jra_blinkers
    identity={"mode":"jra","race_id":"202607040104","horses":[
        {"horse_no":1,"name":"ホウキフジ"},{"horse_no":2,"name":"コルシカ"}]}
    info={"race_date":"2026-12-05","venue":"中京"}
    url="https://jra.jp/JRADB/accessD.html?CNAME=pw01dde1007202604010420261205%2F45"
    def row(n,name,marker):
        return f'<tr><td class="waku"></td><td class="num">{n}{marker}</td><td class="horse"><div class="name"><a>{name}</a></div></td><td class="jockey"></td><td></td><td></td><td></td><td></td></tr>'
    page='<h1>出馬表2026年12月5日（土曜）4回中京1日 4レース</h1><table><thead><tr><th>馬番</th><th>馬名</th><th>前走</th></tr></thead><tbody>'+row(1,"ホウキフジ",'<span class="horse_icon blinker"><img alt="ブリンカー着用" src="/JRADB/img/kigo/icon_blinker.png"></span>')+row(2,"コルシカ","")+'</tbody></table>'
    assert official_jra_blinkers(page,url,identity,info)=={"1":"B","2":"なし"}


def test_incident_in_note_and_tooltip():
    soup=BeautifulSoup('<li class="Past"><div class="Data24">出遅れ</div><div class="Data20"><span class="Corner" title="直線不利">12</span></div></li>',"html.parser")
    assert set(incident_labels(soup).split("／"))=={"出遅れ","直線不利"}
