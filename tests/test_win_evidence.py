from copy import deepcopy
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch
import math
import sys
from types import SimpleNamespace

from core.win_evidence import capture as c


def fixture():
    now = datetime.now(timezone.utc)
    generated = (now - timedelta(minutes=2)).isoformat()
    post = now + timedelta(minutes=20)
    date = post.astimezone(c.JST).date().isoformat()
    ids = list(range(1, 7))
    rows = [dict(horse_no=i, horse_name=f"馬{i}") for i in ids]
    ip = dict(race_id="202607040501", mode="jra", post_time=post.isoformat(),
              horses=[dict(horse_no=i, name=f"馬{i}", load_change=-2 if i == 6 else 0,
                           corner4=i, known_withdrawn=False) for i in ids])
    p = dict(status="reference", origin="new_prediction", model_id=c.algorithm.attach.__globals__["MODEL"],
             race_id=ip["race_id"], mode="jra", input=ip, input_hash=c.digest(ip),
             generated_at=generated, historical_only=True, model_hash="test",
             horses=[dict(horse_no=i, name=f"馬{i}", win=i/21, place=.5) for i in ids])
    d = dict(race_id=ip["race_id"], race_mode="jra", generated_at=generated,
             horses=[dict(horse_no=i, horse_name=f"馬{i}", formal_candidate=i <= 5,
                          selected_check=i == 6) for i in ids],
             development_plus_horses=[rows[5]], development_caution_horses=[rows[0]])
    m = dict(independent_ai_v3=p, race_development_display=d, horses=[
        dict(**r, recent_races=[dict(time_index=v, surface="芝", distance=1400, finish="1着") for v in (99, 95, 89)],
             jockey_change=False, resolved_mark={}) for r in rows], result_file=dict(results=[], payoffs={}))
    return dict(race_id=ip["race_id"], race_mode="jra", date=date, distance=1600,
                surface="芝", horses=rows, mobile_snapshot=m)


def test_seven_way_preserves_exact_original_and_normalizes():
    r = fixture()
    p = c.capture(r)
    assert c.validated(p), p
    assert set(p["probabilities"]["win"]) == set(c.METHODS)
    assert p["probabilities"]["win"]["original"] == [i/21 for i in range(1, 7)]
    for m in c.METHODS:
        assert math.isclose(sum(p["probabilities"]["win"][m]), 1)
        assert math.isclose(sum(p["probabilities"]["place"][m]), 3)
    assert p["rows"][-1]["features"]["check"] == 1
    assert p["rows"][-1]["features"]["dev_plus"] == 1
    assert p["rows"][-1]["features"]["weight_2"] == 1
    assert p["rows"][-1]["features"]["drop_front"] == 0
    assert p["rows"][-1]["features"]["near_good"] == 1
    assert p["rows"][-1]["features"]["growth"] == 1
    assert c.freeze(dict(r, **{c.KEY:p}))[c.KEY] is p
    assert c.KEY not in r


def test_bad_inputs_and_poststart_rejected():
    for change in ("late", "hash", "roster", "withdrawal", "result", "source"):
        r = fixture(); m = r["mobile_snapshot"]; p = m["independent_ai_v3"]
        if change == "late":
            p["input"]["post_time"] = datetime.now(timezone.utc).isoformat()
            p["input_hash"] = c.digest(p["input"])
        elif change == "hash": p["input"]["horses"][0]["load_change"] = -5
        elif change == "roster": m["race_development_display"]["horses"][0]["horse_name"] = "別馬"
        elif change == "withdrawal":
            p["input"]["horses"][0]["known_withdrawn"] = True
            p["input_hash"] = c.digest(p["input"])
        elif change == "result": m["result_file"]["results"] = [1]
        else: p["origin"] = "current_reference"
        assert c.capture(r)["status"] == "unavailable", change


def test_immutable_file_and_tamper(tmp_path):
    p = c.capture(fixture())
    assert c.persist(p,tmp_path) == "saved"
    path = next(tmp_path.glob("*.json"))
    before = path.read_bytes()
    assert c.persist(c.capture(fixture()),tmp_path) == "already_saved"
    assert path.read_bytes() == before
    bad = deepcopy(p)
    bad["probabilities"]["win"]["original"][0] = 0.9
    assert not c.validated(bad)
    assert c.persist(bad,tmp_path) == "unavailable"


def test_display_projection_separate_from_trial():
    r = fixture(); p = r["mobile_snapshot"]["independent_ai_v3"]
    view = [dict(no=str(i), name=f"馬{i}", mode="jra", formal_member=i<=5,
                 mark="✓" if i==6 else "", corner=i, weight_delta=-2 if i==6 else 0) for i in range(1,7)]
    # UI selector/metric projection are separate existing modules. Stub the
    # functions to prove the observer consumes exactly their returned indices.
    modules = {"core.final_candidate_selection": SimpleNamespace(select_indices=lambda *a:[0,2,5]),
               "core.game_ui_comparison": SimpleNamespace(comparisons=lambda *a:[dict(key="corner",cards=[dict(index=1)])])}
    with patch.dict(sys.modules,modules):
        obs = c.display_observation(view,p,r["race_id"],surface="dashboard")
    assert c.matches_observation(obs,p,r["race_id"])
    assert [h["no"] for h in obs["rows"] if h["pickup"]] == [1,3,6]
    assert [h["no"] for h in obs["rows"] if h["corner_comparison_pick"]] == [2]
    assert c.capture(r)["rows"][1]["features"]["formal"] == 1
    assert not c.matches_observation(dict(obs, race_id="999999999999"),p,r["race_id"])
