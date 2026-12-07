from core.nar_official_card_reference import parse
from core.game_ui_frames import supplement_class_facts
import pytest

ID={"mode":"nar","race_id":"202643120701","horses":[{"horse_no":8,"name":"メローニ"},{"horse_no":12,"name":"サンダーアイ"}]}
INFO={"race_date":"2026-12-07","venue":"船橋"}
def card():
    return """<h4>2026年12月7日（月） 船 橋 第1競走</h4><table>
    <tr><td>8</td><td><a href="/KeibaWeb/DataRoom/HorseMarkInfo?k_lineageLoginCode=30036405317">メローニ</a></td><td rowspan="3">全 2-0-0-1<br>場 0-0-0-0</td><td>1 26.10.21 重 12頭<br>門別 右1200 9番</td></tr>
    <tr><td>父</td><td>460<br>(-8)</td><td><a href="/KeibaWeb/TodayRaceInfo/RaceMarkTable?k_babaCode=36&amp;k_raceDate=2026%2F10%2F21&amp;k_raceNo=10">前走</a></td></tr>
    <tr><td>母</td><td>馬主</td><td>1:13.9　1-1　38.0</td></tr>
    <tr><td>12</td><td><a href="/KeibaWeb/DataRoom/HorseMarkInfo?k_lineageLoginCode=30036405318">サンダーアイ</a></td><td rowspan="3">全 0-1-1-0</td><td>3 26.11.02 良 12頭<br>船橋 左1200 12番</td></tr>
    <tr><td>父</td><td>466 (+6)</td><td><a href="/KeibaWeb/TodayRaceInfo/RaceMarkTable?k_babaCode=19&amp;k_raceDate=2026%2F11%2F02&amp;k_raceNo=1">前走</a></td></tr>
    <tr><td>母</td><td>馬主</td><td>1:17.2　6-4-3　40.3</td></tr></table>"""
def test_official_multiline_card_observations_and_scope():
    result=parse(card(),ID,INFO)
    assert result["weights"]=={"8":(460,-8),"12":(466,6)}
    assert result["profiles"]["8"]==("30036405317",(2,0,0,1))
    r=result["histories"]["8"][0]
    assert (r["race_id"],r["past_initial_position"],r["past_last_position"],r["past_late3f_seconds"])==("202630102110",1,1,38.0)
    assert "past_late3f_rank" not in r
    saved=dict(runs=[dict(label="前走",date="2026-10-21",venue="門別",distance=1200,finish="1着",surface="ダ",time_index=46)])
    supplement_class_facts(saved,[r],"2026-12-07")
    assert saved["runs"][0]["time_index"]==46 and saved["runs"][0]["past_last_position"]==1
    assert result["histories"]["12"][0]["past_initial_position"]==6
def test_wrong_field_and_day_rejected():
    with pytest.raises(ValueError):parse(card().replace("メローニ","別馬"),ID,INFO)
    with pytest.raises(ValueError):parse(card().replace("12月7日","12月8日"),ID,INFO)
