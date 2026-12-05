from datetime import date, datetime, timezone
from types import SimpleNamespace
from core.model_b import race_identity, freeze
from core.class_index_reference_research import class_key, references, collect
from core.class_index_context import display_parse_class
import pandas as pd


def test_model_b_filename_id_and_input_observation():
    rows=[dict(馬番=i,馬名="馬"+str(i),ver3_ability_core=90-i,
               _jockey_course_place_rate=30,_jockey_course_starts=20) for i in range(1,8)]
    result=SimpleNamespace(overall_table=pd.DataFrame(rows), debug_info={},
        race_info={"race_date":"2026-12-05"}, race_mode="nar",
        source_files={"newspaper":"202654120501_newspaper.html"})
    report=freeze(result)
    assert report["race_id"]=="202654120501"
    assert report["input_snapshot_observed_at"]
    assert report["input_acquisition_status"]=="unverified"
    assert report["prestart_inputs_verified"] is False
    result.race_info.update(race_id="202654120501", raceId="202654120502")
    assert not race_identity(result)


def run(label, venue="高知"):
    return dict(venue=venue, surface="ダ",distance=1400,
                class_context=display_parse_class(venue,label))


def test_class_reference_separates_tiers_groups_and_age():
    assert class_key(run("B-2")) != class_key(run("B-3"))
    assert class_key(run("AB混合")) is None
    assert class_key(run("B")) is None
    assert class_key(run("2歳")) is None
    assert class_key(run("2歳1勝","中京")) != class_key(run("3歳以上1勝","中京"))


def test_reference_is_prior_only_and_abstains():
    key=class_key(run("B-2"))
    assert key is not None
    def row(n,day,index,finish,observed):
        return dict(race_id=str(n),horse_name=str(n),day=date(2026,11,day),
                    key=key,index=index,finish=finish,
                    observed=datetime(2026,11,observed,tzinfo=timezone.utc))
    rows=[row(1,1,50,3,2),row(2,2,60,1,3),row(3,2,100,4,3),
          row(4,4,70,1,5),row(5,1,999,1,6)]
    output=references(rows,min_horses=2,min_races=2)
    assert output[0]["reference_median"] is None
    assert output[3]["reference_median"]==55
    assert output[3]["index_delta"]==15


def test_empty_archives_do_not_invent_indices():
    rows,coverage=collect([{"date":"2026-12-05","horses":[]}])
    assert not rows
    assert coverage["unique"]==0
