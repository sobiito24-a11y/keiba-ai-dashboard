from copy import deepcopy
from core import nar_blood as b


def test_window_boundaries():
    assert b.window("2026-12-01")[2][-1] == "202611"
    assert b.window("2024-02-29")[0] == "20210228"
    assert len(b.window("2026-12-21")[2]) == 37


def test_exclude_self_sparse_and_wet_only():
    info = dict(race_date="2026-12-21", racecourse="大井", surface="ダート", distance=1600, going="重")
    horse = dict(name="馬", sire="父", damsire="母父", dam="母")
    c = ("ダ",1600)
    stats = {(c,None):(20,7,10), (c,("父","父")):(7,5,4)}
    own = {("馬","父","母父","母"):({c:(2,2)},1200)}
    db = stats,{"馬":list(own)},"20261220",own
    x,why,detail = b.evidence(db,info,horse,[])
    assert abs(x-(3-5*2/13)/25)<1e-10 and why==["地方前走比400m延長"]
    assert detail[0]["出走"]==5 and detail[0]["頭数"]==3
    own[next(iter(own))]=({c:(2,2)},1400)
    stats[c,("父","父")]=(7,5,3)
    assert b.evidence(db,info,horse,[])[:2]==(None,[])


def test_projection_preserves_source_and_limits():
    view = [{"no":i,b.KEY:.2,b.PLACE_KEY:600} for i in range(1,6)]
    pred = {"horses":[{"horse_no":i,"place":.6} for i in range(1,6)]}
    old = deepcopy((view,pred))
    effects = {str(i):(.1,[],[]) for i in range(1,6)}
    base, after = b.project(view,pred,effects)
    assert base==after
    effects["1"]=(.1,["新馬"],[])
    base, after = b.project(view,pred,effects)
    assert sum(after.values())==3000 and after["1"]>base["1"]
    assert min(after.values())>=200 and max(after.values())<=1000
    assert old==(view,pred)

def test_truncation_requires_unique_horse_and_all_parents():
    row = ("馬","マジェスティックウォリアー","母父","母")
    db = {},{"馬":[row]},"",{}
    horse = dict(name="馬", sire="マジェスティックウォリ", damsire="母父", dam="母")
    assert b.resolve(db,horse)==row
    assert b.resolve(db,dict(horse,dam="別")) is None
    db[1]["馬"].append(row)
    assert b.resolve(db,horse) is None
