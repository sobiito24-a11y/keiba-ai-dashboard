from core.pedigree_fit import collect,index,profile

INFO = dict(race_date="2026-12-20", racecourse="中山", distance=1600, surface="芝")
HORSE = dict(name="本人", sire="種牡馬", damsire="母父馬")


def row(h, when="2026-12-01", obs="2026-12-20", place=3, venue="中山"):
    return [obs,when,"202606050101",h,"種牡馬","母父馬",venue,"芝",1600,"良","延長",place]


def test_only_previous_runs_from_available_fields():
    all_rows = [row("本人"),row("別馬"),row("別馬"),row("当日","2026-12-20"),
                row("未来の入手",obs="2026-12-21"),row("地方",venue="盛岡")]
    stats, move = profile(index(all_rows, INFO["race_date"]), INFO, HORSE, [])
    assert stats["父","全距離"] == stats["母父","距離1600"] == (1,1,1)
    assert stats["父","場中山"] == (1,1,1)
    assert not move and ("父","馬場良") not in stats


def test_conflicts_and_condition_change():
    db = index([row("同馬"),row("同馬",place=6),row("別馬",place=6)],INFO["race_date"])
    recent = [dict(label="前走",distance=1200,race_date="2026-11-11",surface="芝")]
    result, move = profile(db,INFO,HORSE,recent)
    assert move=="延長" and result["父",move] == (0,1,1)
    assert profile(db,dict(INFO,surface="ダ"),HORSE,recent) == ({}, "転換")


def test_collect_excludes_unverified_positions_and_dates():
    p = dict(horses={"1":HORSE})
    r = dict(race_id="202606050103",race_date="2026-12-01",position=3,
             racecourse="中山",surface="芝",distance=1600)
    assert len(list(collect(INFO,p,{"1":[r,dict(r,position=None),dict(r,race_date="2026-12-20")]}))) == 1
