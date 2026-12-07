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
