from copy import deepcopy
from datetime import datetime
import json
from tempfile import TemporaryDirectory
from pathlib import Path

from core.axis_model.five_way import (MODELS, INPUT_VERSION, KEY, digest, freeze, persist,
                                     validated, spec)


def example():
    rows=[dict(no=i,name=f"馬{i}",**{k+"_rank":i for k in MODELS},
               **{k+"_point":float(100-i) for k in MODELS}) for i in range(1,5)]
    raw=dict(race_id="202655121901",date="2026-12-19",mode="nar",venue="佐賀",
        model_version=spec["version"],input_version=INPUT_VERSION,kind="dashboard_adapter_prestart",
        status="ready",same_day=True,rows=rows,prediction_created_at="2026-12-19T09:00:00+09:00",
        input_captured_at="2026-12-19T09:01:00+09:00",generated_at="2026-12-19T09:02:00+09:00",
        scheduled="2026-12-19T10:00:00+09:00")
    return dict(raw,record_sha256=digest(raw))


def test_immutable_persistence_and_guard():
    p=example()
    assert validated(p)
    with TemporaryDirectory() as d:
        assert persist(p,d)=="saved"
        target=Path(d)/"202655121901.json"
        original=target.read_bytes()
        other=deepcopy(p);other.pop("record_sha256")
        other["generated_at"]="2026-12-19T09:03:00+09:00"
        other["record_sha256"]=digest(other)
        assert persist(other,d)=="already_saved" and target.read_bytes()==original
        bad=deepcopy(p);bad["rows"][0]["old_point"]=3
        assert not validated(bad)
        assert persist(bad,d)=="unavailable"
    race={KEY:p}
    assert freeze(race) is race


def test_late_or_missing_field_rejected():
    p=example();p.pop("record_sha256");p["generated_at"]=p["scheduled"]
    p["record_sha256"]=digest(p)
    assert not validated(p)
    x=freeze({"race_id":"202655121901","date":"2026-12-19","race_mode":"nar"})
    assert x[KEY]["status"]=="unavailable" and not x[KEY]["rows"]
