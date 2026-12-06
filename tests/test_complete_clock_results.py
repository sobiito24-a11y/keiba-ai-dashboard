from datetime import date
from core.complete_clock_results import import_rows, report

def race(rid="202605041001",day="2026-10-17",n=4,**kw):
    out=[]
    for i in range(1,n+1):
        row=dict(race_id=rid,race_date=day,venue="東京",surface="芝",
            distance="1600",layout="左A",going="良",pace="M",class_label="2歳未勝利",
            horse_no=str(i),horse_name="馬"+str(i),finish=str(i),starters=str(n),
            finish_time="1:34.5",late3f="34.5",corner4=str(i),
            source_url="https://race.netkeiba.com/race/result.html?race_id="+rid)
        row.update(kw)
        out.append(row)
    return out

def test_full_field_exact_class_and_no_backdated_acquisition():
    rows,bad=import_rows(race())
    assert len(rows)==4 and not bad
    assert all(r["observed_at"] is None and r["exact"] for r in rows)
    assert import_rows(race()[:3])[0]==[]
    assert import_rows(race(class_label="未勝利"))[0]==[]
    assert import_rows(race(source_url="https://example.org/result"))[0]==[]
    assert import_rows(race(finish="1"))[0]==[]
    mixed=race()
    mixed[-1]["pace"]="H"
    assert import_rows(mixed)[0]==[]
    assert import_rows(race()+race())[0]==[]

def test_cutoff_and_minimum_reference():
    d=date(2026,10,17)
    result=report(race(),d)
    assert result["accepted_races"]==0
    result=report(race(),date(2026,10,18))
    assert result["accepted_races"]==1
    assert not result["production_ready"]
    assert not result["walk_forward"]
    assert not any(x["qualified"] for x in result["venue_references"])
