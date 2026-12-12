"""Regression checks for single-pass archive loading and session-local graph reuse."""
import copy
import io
import json
import zipfile

import pytest

from core import research_bundle as bundle
from core import prediction_snapshot as snapshots
from core import nar_hybrid_evaluation as hybrid
from tests.test_nar_hybrid_evaluation import fixture


def archive():
    event = {"format": snapshots.KEIBA_FORMAT, "schema_version": 1,
             "races": [fixture() | {"prediction_result": {}}]}
    return snapshots.keiba_bytes(event)


def test_strict_load_once_and_no_repeat_for_same_upload(monkeypatch):
    raw = archive()
    calls = []
    def loader(data):
        calls.append(data)
        return snapshots.load_keiba(data)
    state = {}
    original, event = bundle.attach_upload(raw, state, False, event_loader=loader)
    assert original == raw and event["races"][0]["race_id"] == fixture()["race_id"]
    assert bundle.attach_upload(raw, state, False, event_loader=loader)[1] is event
    assert calls == [raw]
    assert state["research_loaded"]["upload_raw"] is raw
    with pytest.raises(ValueError):
        bundle.attach_upload(b"invalid", state, False, event_loader=loader)
    assert "research_loaded" not in state


def test_strict_validation_not_bypassed_by_previous_permissive_load():
    raw = archive()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        files = {name: z.read(name) for name in z.namelist()}
    manifest = json.loads(files["manifest.json"])
    manifest["format"] = "not-keiba"
    files["manifest.json"] = json.dumps(manifest).encode()
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    state = {}
    bundle.attach_upload(out.getvalue(), state, False)
    with pytest.raises(ValueError):
        bundle.attach_upload(out.getvalue(), state, False, event_loader=snapshots.load_keiba)
    assert "research_loaded" not in state


def test_hybrid_graph_reused_for_same_day_and_invalidated_on_replacement(monkeypatch):
    a = fixture()
    b = copy.deepcopy(a)
    b["race_id"] = "202611040002"
    view = [dict(mode="nar", no="1"), dict(mode="nar", no="2")]
    original = copy.deepcopy([a, b])
    expected = hybrid.with_nar_hybrid_evaluation(view, a, [a,b])
    expected_b = hybrid.with_nar_hybrid_evaluation(view, b, [a,b])
    counts = {"extract":0, "graph":0}
    extract, graph = hybrid._extract, hybrid._graph_asof
    def counted_extract(*args):
        counts["extract"] += 1
        return extract(*args)
    def counted_graph(*args):
        counts["graph"] += 1
        return graph(*args)
    monkeypatch.setattr(hybrid, "_extract", counted_extract)
    monkeypatch.setattr(hybrid, "_graph_asof", counted_graph)
    cache = {}
    assert hybrid.with_nar_hybrid_evaluation(view, a, [a,b], cache=cache) == expected
    assert hybrid.with_nar_hybrid_evaluation(view, b, [a,b], cache=cache) == expected_b
    assert hybrid.with_nar_hybrid_evaluation(view, a, [a,b], cache=cache) == expected
    assert counts == {"extract":2,"graph":1}
    assert [a,b] == original
    changed = copy.deepcopy(a)
    changed["horses"][0]["ability_value"] = 56
    reference = hybrid.with_nar_hybrid_evaluation(view, changed, [changed,b])
    assert hybrid.with_nar_hybrid_evaluation(view, changed, [changed,b], cache=cache) == reference
    assert cache["refs"][0] is changed
    assert reference != expected


def test_open_does_not_transfer_archive_without_explicit_save(monkeypatch):
    from core import dashboard_application as app
    from core import dashboard_browser_resume as resume
    from types import SimpleNamespace
    raw = archive()
    class State(dict):
        __getattr__ = dict.__getitem__
        __setattr__ = dict.__setitem__
    state = State(dashboard_loaded_signature="", dashboard_event_snapshot=None)
    monkeypatch.setattr(app.st, "session_state", state)
    monkeypatch.setattr(app.st, "query_params", {})
    monkeypatch.setattr(app.st, "file_uploader", lambda *a, **k: SimpleNamespace(name="all.keiba",getvalue=lambda:raw))
    from contextlib import nullcontext
    monkeypatch.setattr(app.st, "spinner", lambda *a,**k:nullcontext())
    for name in ("caption","subheader","success","info","warning"):
        monkeypatch.setattr(app.st,name,lambda *a,**k:None)
    clicked = {"dashboard_open_selected"}
    monkeypatch.setattr(app.st,"button",lambda *a,**k:k.get("key") in clicked)
    sent = []
    monkeypatch.setattr(resume,"browser_resume",lambda **kwargs:sent.append(kwargs) or None)
    monkeypatch.setattr(bundle,"local_reports",lambda *a,**k:({},[]))
    app._render_saved_prediction_open()
    assert state["dashboard_event_snapshot"]["races"]
    assert sent[-1]["save"] is None
    clicked.clear()
    app._render_saved_prediction_open()
    assert sent[-1]["save"] is None
    clicked.add("dashboard_save_device_explicit")
    app._render_saved_prediction_open()
    assert resume.decode_archive(dict(sent[-1]["save"],kind="restore")) == ("all.keiba",raw)


def test_warm_worker_legacy_attach_upload_is_compatible(monkeypatch):
    from core import dashboard_application as app
    raw = archive()
    calls = []
    def legacy_attach(data, state, allow_local=True):
        calls.append(data)
        original, event, reports = bundle.load(data)
        state["research_loaded"] = {"original": original, "event": event,
                                    "reports": reports, "upload_sha256": bundle.sha(data)}
        return original, event
    monkeypatch.setattr(bundle, "attach_upload", legacy_attach)
    state = {}
    original, event = app._attach_validated_upload(raw, state)
    assert original == raw
    assert event == snapshots.load_keiba(raw)
    assert state["research_loaded"]["event"] is event
    assert state["research_loaded"]["upload_raw"] is raw
    assert calls == [raw]
    # A stale research module must not weaken strict manifest validation.
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        files = {name: z.read(name) for name in z.namelist()}
    manifest = json.loads(files["manifest.json"])
    manifest["format"] = "invalid"
    files["manifest.json"] = json.dumps(manifest).encode()
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    with pytest.raises(snapshots.KeibaSnapshotError):
        app._attach_validated_upload(out.getvalue(), {})


def test_warm_worker_current_loader_internal_typeerror_not_retried(monkeypatch):
    from core import dashboard_application as app
    calls = []
    def current_attach(data, state, *, event_loader):
        calls.append(event_loader)
        raise TypeError("internal loader error")
    monkeypatch.setattr(bundle, "attach_upload", current_attach)
    with pytest.raises(TypeError, match="internal loader error"):
        app._attach_validated_upload(archive(), {})
    assert calls == [app.load_keiba]
