from copy import deepcopy
import hashlib
from pathlib import Path

import pytest
from core import dashboard_cloud_archive as cloud
from core.prediction_snapshot import keiba_bytes, load_keiba
from tests.test_final_candidate_archive import _saved_event


TOKEN="test-only-key-"+"x"*40
HASH=hashlib.sha256(TOKEN.encode()).hexdigest()


def cfg(tmp_path):
    return cloud.config({"KEIBA_ARCHIVE_LOCAL_SQLITE":str(tmp_path/"archives.sqlite3"),
                         "KEIBA_ARCHIVE_LOCAL_TEST":"1","KEIBA_ARCHIVE_ADMIN_SHA256":HASH})


def test_config_fails_closed_and_requires_admin():
    assert cloud.config({}) is None
    with pytest.raises(cloud.ArchiveError):
        cloud.config({"KEIBA_ARCHIVE_POSTGRES_DSN":"postgresql://secret"})
    with pytest.raises(cloud.ArchiveError):
        cloud.config({"KEIBA_ARCHIVE_LOCAL_SQLITE":"/tmp/db",
                      "KEIBA_ARCHIVE_ADMIN_SHA256":HASH})
    assert cloud.key_matches(TOKEN,HASH)
    assert not cloud.key_matches("wrong",HASH)
    assert not cloud.key_matches("",HASH)
    assert not cloud.authorized({},cloud.Config("postgres","secret",HASH))
    assert cloud.authorized({"_cloud_archive_authorized":HASH},cloud.Config("postgres","secret",HASH))


@pytest.mark.parametrize("mode",["jra","nar"])
def test_archive_durable_original_duplicate_and_selected_race_updates(tmp_path,mode):
    c=cfg(tmp_path)
    archive=_saved_event(mode)
    raw=keiba_bytes(archive)
    store=cloud.Store(c)
    aid,created=store.register("20261018.keiba",raw)
    assert created and aid==cloud.sha(raw)
    assert store.register("same.keiba",raw)==(aid,False)
    # A fresh store instance/read connection simulates a new user session.
    fresh=cloud.Store(c)
    assert len(fresh.list_archives())==1
    name,loaded,rev=fresh.open(aid)
    assert name=="20261018.keiba" and loaded==raw and rev=={}
    original=load_keiba(raw)
    r=deepcopy(original["races"][0]);rid=r["race_id"]
    assert fresh.save_race(aid,r,0)==(0,False)
    r["prediction_result"]["debug_info"]["cloud_reference_test"]={"observed":1}
    assert fresh.save_race(aid,r,0)==(1,True)
    assert cloud.Store(c).save_race(aid,r,0)==(1,False)  # retry idempotent
    newer=deepcopy(r);newer["prediction_result"]["debug_info"]["cloud_reference_test"]["observed"]=2
    stale=deepcopy(r);stale["prediction_result"]["debug_info"]["cloud_reference_test"]["observed"]=3
    assert cloud.Store(c).save_race(aid,newer,1)==(2,True)
    with pytest.raises(cloud.ArchiveConflict):
        cloud.Store(c).save_race(aid,stale,1)
    _,saved,revs=cloud.Store(c).open(aid)
    assert revs=={rid:2}
    result=load_keiba(saved)
    assert result["races"][0]==newer
    assert result["races"][0]["horses"]==original["races"][0]["horses"]
    assert result["races"][0]["prediction_result"]["overall_table"]==original["races"][0]["prediction_result"]["overall_table"]
    # Original bytes in the DB remain immutable through every refresh.
    with fresh.db() as cur:
        cur.execute(f"SELECT payload FROM {fresh.a} WHERE id=?",(aid,))
        assert cur.fetchone()[0]==raw
    bad=deepcopy(newer)
    bad["prediction_result"]["overall_table"]["records"][0]["ver3_ability_core"]=999
    with pytest.raises(cloud.ArchiveError,match="元のAI予想"):
        fresh.save_race(aid,bad,2)
    bad_model=deepcopy(newer)
    bad_model["mobile_snapshot"]["independent_ai_v3"]={"invalid": True}
    with pytest.raises(cloud.ArchiveError,match="元のAI予想"):
        fresh.save_race(aid,bad_model,2)
    with pytest.raises(cloud.ArchiveError,match="元のAI予想"):
        fresh.save_race(aid,dict(newer,race_id="unknown"),0)
    assert load_keiba(cloud.Store(c).open(aid)[1])==result


def test_invalid_archive_never_creates_storage_record(tmp_path):
    store=cloud.Store(cfg(tmp_path))
    with pytest.raises(ValueError):
        store.register("corrupt.keiba",b"broken")
    with pytest.raises(cloud.ArchiveError):
        store.register("not-keiba.zip",b"broken")
    assert store.list_archives()==[]


def test_private_ui_never_connects_before_login_and_clears_private_session(monkeypatch,tmp_path):
    from core import dashboard_cloud_archive_ui as ui
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("KEIBA_ARCHIVE_LOCAL_SQLITE",str(tmp_path/"private.sqlite3"))
    monkeypatch.setenv("KEIBA_ARCHIVE_LOCAL_TEST","1")
    monkeypatch.setenv("KEIBA_ARCHIVE_ADMIN_SHA256",HASH)
    app=AppTest.from_string("""
import streamlit as st
from core.dashboard_cloud_archive_ui import render
render(st,lambda *a: True)
""").run(timeout=30)
    assert not app.exception
    assert not (tmp_path/"private.sqlite3").exists()
    app.text_input[0].set_value("wrong")
    app.button[1].click().run(timeout=30)
    assert not app.exception and not (tmp_path/"private.sqlite3").exists()
    app.text_input[0].set_value(TOKEN)
    app.button[1].click().run(timeout=30)
    assert not app.exception
    assert (tmp_path/"private.sqlite3").exists()
    assert "_cloud_archive_access_input" not in app.session_state
    app.button(key="cloud_archive_logout").click().run(timeout=30)
    assert not app.exception
    assert not any(b.label=="管理者ログアウト" for b in app.button)
    state={"_cloud_archive_open":{"id":"private"},"dashboard_event_snapshot":{"races":[{"secret":True}]},"research_loaded":{"private":True},"prediction_result": object(),"dashboard_action":"保存した予想を開く","_cloud_archive_authorized":HASH}
    ui.forget_private(state)
    assert state=={"dashboard_action":"保存した予想を開く","_cloud_archive_authorized":HASH}


def test_cloud_ui_route_is_opt_in_and_must_be_authorized(monkeypatch):
    from core import dashboard_cloud_archive_ui as ui
    from streamlit.testing.v1 import AppTest
    monkeypatch.delenv("KEIBA_ARCHIVE_LOCAL_SQLITE",raising=False)
    monkeypatch.delenv("KEIBA_ARCHIVE_POSTGRES_DSN",raising=False)
    monkeypatch.delenv("KEIBA_ARCHIVE_ADMIN_SHA256",raising=False)
    app=AppTest.from_string("""
import streamlit as st
from core.dashboard_cloud_archive_ui import render
render(st,lambda *a: True)
""").run(timeout=30)
    assert not app.exception
    assert not app.button
    assert any("接続設定が未完了" in x.value for x in app.info)


def test_ui_refresh_only_selected_race_and_requires_owner():
    from core.dashboard_cloud_archive_ui import save_refresh
    from types import SimpleNamespace
    class Fake:
        cfg=cloud.Config("postgres","secret",HASH)
        def __init__(self):
            self.calls=[]
        def save_race(self,*args):
            self.calls.append(args)
            return 2,True
    store=Fake()
    state={"_cloud_archive_open":{"id":"saved","revisions":{"r1":1,"r2":3}}}
    notices=[]
    st=SimpleNamespace(session_state=state,caption=notices.append,warning=notices.append)
    event={"races":[{"race_id":"r1","value":1},{"race_id":"r2","value":2}]}
    assert not save_refresh(st,store,"r1",event)
    assert store.calls==[]
    state["_cloud_archive_authorized"]=HASH
    assert save_refresh(st,store,"r1",event)
    assert store.calls==[("saved",event["races"][0],1)]
    assert state["_cloud_archive_open"]["revisions"]=={"r1":2,"r2":3}


def test_supabase_tls_uses_actual_provider_ca_and_does_not_downgrade():
    import ssl
    opts=cloud.postgres_tls_options({"host":"aws-1-ap-northeast-1.pooler.supabase.com"})
    assert opts["sslmode"]=="verify-full"
    cert=Path(opts["sslrootcert"])
    assert cert.is_file()
    der=ssl.PEM_cert_to_DER_cert(cert.read_text())
    assert hashlib.sha256(der).hexdigest()=="807025ad50d4ed219d2c9c7d299c004f824eb00cf7f65afef607d07b72e6cafa"
    assert cloud.postgres_tls_options({"host":"db.example.com"})=={"sslmode":"verify-full","sslrootcert":"system"}
    assert cloud.postgres_tls_options({"host":"db.example.com","sslrootcert":"/private/ca.crt"})["sslrootcert"]=="/private/ca.crt"
    assert cloud.postgres_tls_options({"host":"pooler.supabase.com.evil.invalid"})["sslrootcert"]=="system"
    assert "secret" not in cloud.safe_connection_issue(ValueError("SSL certificate verify failed: secret password"))
    assert cloud.safe_connection_issue(ValueError("SSL certificate verify failed: secret password"))=="SSL証明書の照合に失敗"


def test_remembered_device_token_is_opaque_expiring_revocable_and_bound_to_admin(tmp_path,monkeypatch):
    import sqlite3
    cfg=cloud.Config("sqlite",str(tmp_path/"device.sqlite3"),HASH)
    store=cloud.Store(cfg)
    import time
    before=int(time.time())
    token,digest,expiry=store.issue_device_token()
    assert before+30*86400<=expiry<=int(time.time())+30*86400
    assert len(token)==43 and len(digest)==64 and token not in digest and token!=TOKEN
    assert not cloud.key_matches(token,HASH)
    with sqlite3.connect(cfg.location) as conn:
        assert conn.execute("SELECT digest,expires_at FROM device_logins").fetchall()==[(digest,expiry)]
    assert store.restore_device_token(token)==(digest,expiry)
    assert store.restore_device_token(digest) is None
    assert store.restore_device_token("A"*43) is None
    assert store.list_archives(remember_digest=digest)==[]
    rotated=cloud.Store(cloud.Config("sqlite",cfg.location,cloud.sha(b"rotated-secret")))
    assert rotated.restore_device_token(token) is None
    assert cloud.authorized({"_cloud_archive_authorized":HASH,"_cloud_archive_device_expires":expiry},cfg)
    monkeypatch.setattr(cloud.time,"time",lambda:expiry+1)
    assert store.restore_device_token(token) is None
    assert not cloud.authorized({"_cloud_archive_authorized":HASH,"_cloud_archive_device_expires":expiry},cfg)
    with pytest.raises(cloud.DeviceLoginExpired):
        store.list_archives(remember_digest=digest)
    monkeypatch.undo()
    token2,digest2,_=store.issue_device_token()
    store.revoke_device(digest2)
    assert store.restore_device_token(token2) is None
    with pytest.raises(cloud.DeviceLoginExpired):
        store.list_archives(remember_digest=digest2)


def test_browser_bridge_ignores_stale_commands(monkeypatch):
    from core import dashboard_device_login as device
    from types import SimpleNamespace
    import streamlit.components.v1 as components
    state={}
    device.queue(state,"read")
    old=state["_cloud_archive_device_command"].copy()
    device.queue(state,"clear")
    current=state["_cloud_archive_device_command"].copy()
    reply=dict(old,ok=True,token="A"*43)
    monkeypatch.setattr(components,"declare_component",lambda *a,**k:lambda **kw:reply)
    st=SimpleNamespace(session_state=state)
    assert device.bridge(st) is None and state["_cloud_archive_device_command"]==current
    reply.clear();reply.update(current,ok=True)
    assert device.bridge(st)==reply
    assert "_cloud_archive_device_command" not in state


def test_revoked_remembered_device_cannot_read_register_or_save(tmp_path):
    store=cloud.Store(cfg(tmp_path))
    raw=keiba_bytes(_saved_event('nar'))
    aid,_=store.register('private.keiba',raw)
    token,digest,_=store.issue_device_token()
    assert store.open(aid,remember_digest=digest)[1]==raw
    race=deepcopy(load_keiba(raw)['races'][0])
    race['prediction_result']['debug_info']['device_reference_test']={'weight':450}
    assert store.save_race(aid,race,0,remember_digest=digest)==(1,True)
    store.revoke_browser_token(token)
    for action in (lambda:store.list_archives(remember_digest=digest),
                   lambda:store.open(aid,remember_digest=digest),
                   lambda:store.register('private.keiba',raw,remember_digest=digest),
                   lambda:store.save_race(aid,race,1,remember_digest=digest)):
        with pytest.raises(cloud.DeviceLoginExpired):action()
    assert store.restore_device_token(token) is None

@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_full_update_mark_receipt_survives_saved_file_and_cloud_roundtrip(tmp_path, mode):
    from core.dashboard_mark_refresh import KEY, receipt, status
    from core.prediction_snapshot import restore_prediction_result, update_material_reference
    event = _saved_event(mode)
    original = event["races"][0]
    rid, date = original["race_id"], original["date"]
    view = [dict(no=str(h["horse_no"]), name=h["horse_name"], mode=mode,
                 race_context={"race_date": date}, explorer_facts={"runs":[]}) for h in original["horses"]]
    result = restore_prediction_result(original)
    assert not status(view, rid, date, original)[0]
    result._dashboard_mark_refresh = receipt(view,rid,date)
    updated = update_material_reference(event,rid,result)
    race = load_keiba(keiba_bytes(updated))["races"][0]
    assert race["display_evidence_v1"][KEY] == receipt(view,rid,date)
    assert cloud._frozen(race) == cloud._frozen(original)
    store=cloud.Store(cfg(tmp_path))
    aid,_=store.register("original.keiba",keiba_bytes(event))
    assert store.save_race(aid,race,0)==(1,True)
    saved=load_keiba(cloud.Store(cfg(tmp_path)).open(aid)[1])["races"][0]
    assert status(view,rid,date,saved)[0]
    assert status(view,rid,date,saved)[1].startswith("印判定済み（参考）")
    assert cloud._frozen(saved)==cloud._frozen(original)

@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_mark_checkpoint_before_iframe_ack_rerun_and_legacy_updater(tmp_path, mode):
    from core.dashboard_mark_refresh import KEY, receipt, status, stage, pending_cloud_races
    from core.prediction_snapshot import restore_prediction_result
    from core.past_clock_evidence import restore_observations
    from copy import deepcopy
    event = _saved_event(mode)
    original = event["races"][0]
    rid, date = original["race_id"], original["date"]
    view = [dict(no=str(h["horse_no"]), name=h["horse_name"], mode=mode,
                 race_context={"race_date": date}, explorer_facts={"runs":[]}) for h in original["horses"]]
    result = restore_prediction_result(original)
    result._dashboard_mark_refresh = receipt(view, rid, date)
    # Simulate a component acknowledgement causing a rerun before the
    # legacy updater is reached. The session event is already durable.
    store=cloud.Store(cfg(tmp_path))
    aid,_=store.register("original.keiba",keiba_bytes(event))
    state={"dashboard_event_snapshot":event, "_cloud_archive_open":{"id":aid}}
    assert stage(state,result,rid)
    assert state["dashboard_event_snapshot"] is not event
    assert KEY not in original["display_evidence_v1"]
    revised=state["dashboard_event_snapshot"]["races"][0]
    assert cloud._frozen(revised)==cloud._frozen(original)
    assert status(view,rid,date,revised)[0]
    # Fresh render with button=False. The warm provider may return its input
    # unchanged; the reference receipt must still be available.
    fresh_result=restore_prediction_result(revised)
    assert getattr(fresh_result,"_dashboard_mark_refresh",None) is None
    assert status(view,rid,date,state["dashboard_event_snapshot"]["races"][0])[0]
    assert pending_cloud_races(state)==[rid]
    assert pending_cloud_races(state)==[]
    assert store.save_race(aid,revised,0)==(1,True)
    saved=load_keiba(cloud.Store(cfg(tmp_path)).open(aid)[1])["races"][0]
    assert status(view,rid,date,saved)[0]
    assert state["dashboard_event_snapshot"]["races"][0]["display_evidence_v1"][KEY] == receipt(view,rid,date)
    wrong=deepcopy(view);wrong[0]["name"]="別馬"
    result._dashboard_mark_refresh=receipt(wrong,rid,date)
    assert not stage(state,result,rid)
    state["_cloud_archive_mark_pending"]={"id":"other-archive","races":[rid]}
    assert pending_cloud_races(state)==[]


def test_mark_stage_precedes_component_and_controller_uses_staged_event():
    # Prevent recurrence of the asynchronous component acknowledgement race.
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    app=(root/"app.py").read_text()
    render=app[app.index("def render_game_prediction"):app.index("def render_full_field_commentary")]
    assert render.index("new_observations(observations") < render.index("stage_mark_refresh(st.session_state")
    assert render.index("stage_mark_refresh(st.session_state") < render.index("result._practice_submission = render_component")
    controller=(root/"core/dashboard_application.py").read_text()
    assert "staged = st.session_state.dashboard_event_snapshot" in controller
    assert "update_user_selection(staged, race_id, after_selection)" in controller


def test_explicit_login_button_remembers_30_days_and_restores_other_session(monkeypatch,tmp_path):
    from streamlit.testing.v1 import AppTest
    from core import dashboard_cloud_archive_ui as ui
    import streamlit.components.v1 as components
    monkeypatch.setenv("KEIBA_ARCHIVE_LOCAL_SQLITE",str(tmp_path/"private.sqlite3"))
    monkeypatch.setenv("KEIBA_ARCHIVE_LOCAL_TEST","1")
    monkeypatch.setenv("KEIBA_ARCHIVE_ADMIN_SHA256",HASH)
    browser={}
    # Model the actual component acknowledgment for one browser profile.
    # No key/hash is ever passed to the browser.
    def component(**kwargs):
        op=kwargs.get("op")
        if not op:return None
        answer=dict(id=kwargs["id"],op=op,ok=True)
        if op=="read":answer["token"]=browser.get("token")
        elif op=="write":
            token=kwargs["token"]
            assert len(token)==43 and token not in (TOKEN,HASH)
            answer["replaced"]=browser.get("token")
            browser["token"]=token
        elif op=="clear":answer["token"]=browser.pop("token",None)
        return answer
    monkeypatch.setattr(components,"declare_component",lambda *a,**k:component)
    script="""import streamlit as st
from core.dashboard_cloud_archive_ui import render
render(st,lambda *a: True)
"""
    app=AppTest.from_string(script).run(timeout=30)
    assert not app.exception and not browser
    assert [b.label for b in app.button]==["ログイン（この端末で30日間維持）","今回だけログイン"]
    assert not app.checkbox
    app.text_input[0].set_value(TOKEN)
    app.button[0].click().run(timeout=30)
    assert not app.exception and browser.get("token")
    store=cloud.Store(cloud.Config("sqlite",str(tmp_path/"private.sqlite3"),HASH))
    tok=browser["token"]
    digest,expiry=store.restore_device_token(tok)
    assert app.session_state["_cloud_archive_device_digest"]==digest
    assert any("ログイン維持期限" in c.value for c in app.caption)
    assert "_cloud_archive_access_input" not in app.session_state
    # New session in the same browser: no key prompt and no renewed expiry.
    fresh=AppTest.from_string(script).run(timeout=30)
    assert not fresh.exception and not fresh.text_input
    assert fresh.session_state["_cloud_archive_device_expires"]==expiry
    assert store.restore_device_token(tok)==(digest,expiry)
    fresh.button(key="cloud_archive_logout").click().run(timeout=30)
    assert not browser and store.restore_device_token(tok) is None
    assert fresh.text_input and not fresh.exception
    # Temporary choice does not write any remembered token.
    fresh.text_input[0].set_value(TOKEN)
    fresh.button[1].click().run(timeout=30)
    assert not fresh.exception and not browser
    assert "_cloud_archive_device_digest" not in fresh.session_state


def test_existing_seven_day_token_keeps_original_expiry(tmp_path,monkeypatch):
    import sqlite3,time
    store=cloud.Store(cfg(tmp_path))
    token,digest,_=store.issue_device_token()
    old_expiry=int(time.time())+7*86400
    with sqlite3.connect(store.cfg.location) as conn:
        conn.execute("UPDATE device_logins SET expires_at=? WHERE digest=?",(old_expiry,digest))
    assert store.restore_device_token(token)==(digest,old_expiry)
    monkeypatch.setattr(cloud.time,"time",lambda:old_expiry+1)
    assert store.restore_device_token(token) is None
