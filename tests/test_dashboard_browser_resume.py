from core.dashboard_browser_resume import encode_archive, decode_archive, race_navigation_state, MAX_BYTES

def test_browser_archive_roundtrip_and_limits():
    original=b"PK test archive"
    entry=encode_archive("20261205_all.keiba",original,"signature")
    assert decode_archive(dict(entry,kind="restore"))==("20261205_all.keiba",original)
    assert decode_archive(dict(entry,kind="saved")) is None
    assert decode_archive(dict(entry,kind="restore",name="bad.html")) is None
    assert decode_archive(dict(entry,kind="restore",data="%%%")) is None
    assert decode_archive(dict(entry,kind="restore",data="")) is None
    assert encode_archive("large.keiba",b"x"*(MAX_BYTES+1),"sig") is None

def test_browser_race_resume_requires_exact_archive_match():
    races=[dict(race_id="202606050111",date="2026-12-05",race_mode="jra",venue="中山")]
    assert race_navigation_state(races,"other")=={}
    assert race_navigation_state(races,"")=={}
    assert race_navigation_state(races,"202606050111")=={
        "dashboard_date":"2026-12-05","dashboard_race_mode_2026-12-05":"jra",
        "dashboard_venue_2026-12-05_jra":"中山","dashboard_selected_race_id":"202606050111"}

def test_updated_archive_encodes_latest_event(monkeypatch):
    from core import prediction_snapshot
    from core.dashboard_browser_resume import updated_archive
    event = {"races":[{"race_id":"202606050111","display_evidence_v1":{"observations":[{"finish_time":"1:23.4"}]}}]}
    monkeypatch.setattr(prediction_snapshot,"keiba_bytes",lambda e: repr(e).encode())
    monkeypatch.setattr(prediction_snapshot,"keiba_file_name",lambda e:"updated.keiba")
    entry=updated_archive(event)
    assert decode_archive(dict(entry,kind="restore"))==("updated.keiba",repr(event).encode())
    assert updated_archive(event)["signature"]==entry["signature"]


def test_updated_resume_does_not_overwrite_research_or_cleared_storage(monkeypatch):
    from core import dashboard_application as app
    from core import dashboard_browser_resume as resume
    state={"dashboard_loaded_signature":"original","research_loaded":{"reports":{"race":{}}}}
    monkeypatch.setattr(app.st,"session_state",state)
    monkeypatch.setattr(resume,"updated_archive",lambda e: {"signature":"updated","data":"x","name":"updated.keiba"})
    assert not app._queue_updated_resume({})
    assert "dashboard_resume_pending" not in state
    state["research_loaded"]={"reports":{}}
    state["dashboard_resume_disabled"]=True
    assert not app._queue_updated_resume({})
    state.pop("dashboard_resume_disabled")
    assert app._queue_updated_resume({})
    assert state["dashboard_resume_pending"]["signature"]=="updated"


def test_saved_open_requires_explicit_upload_or_device_click(monkeypatch):
    from types import SimpleNamespace
    from core import dashboard_application as app
    from core import dashboard_browser_resume as resume
    class State(dict):
        __getattr__ = dict.__getitem__
        __setattr__ = dict.__setitem__
    state = State(dashboard_loaded_signature="", dashboard_event_snapshot=None)
    file = SimpleNamespace(name="20261208_all.keiba",getvalue=lambda:b"PK uploaded")
    ui = {"upload":file,"clicked":False,"message":None}
    calls=[]
    bridge=[]
    monkeypatch.setattr(app.st,"session_state",state)
    monkeypatch.setattr(app.st,"subheader",lambda *a,**k:None)
    monkeypatch.setattr(app.st,"caption",lambda *a,**k:None)
    monkeypatch.setattr(app.st,"warning",lambda *a,**k:None)
    monkeypatch.setattr(app.st,"file_uploader",lambda *a,**k:ui["upload"])
    monkeypatch.setattr(app.st,"button",lambda *a,**k:ui["clicked"])
    def load(name,data,*,from_browser=False):
        calls.append((name,data,from_browser))
        return "loaded"
    monkeypatch.setattr(app,"_load_saved_payload",load)
    def browser(**kwargs):
        bridge.append(kwargs)
        return ui["message"]
    monkeypatch.setattr(resume,"browser_resume",browser)
    app._render_saved_prediction_open()
    assert not calls and bridge[-1]=={"save":None,"manual_restore":True}
    ui["clicked"]=True
    app._render_saved_prediction_open()
    assert calls==[(file.name,b"PK uploaded",False)]
    ui["clicked"]=False
    app._render_saved_prediction_open()
    assert len(calls)==1
    ui["upload"]=None
    entry=resume.encode_archive("device.keiba",b"PK device","saved")
    ui["message"]=dict(entry,kind="restore",id="legacy")
    app._render_saved_prediction_open()
    assert len(calls)==1
    ui["message"]=dict(entry,kind="restore",id="explicit",manual=True)
    app._render_saved_prediction_open()
    assert calls[-1]==("device.keiba",b"PK device",True)
    app._render_saved_prediction_open()
    assert len(calls)==2


def test_browser_component_restore_only_emits_from_click():
    from pathlib import Path
    html=(Path(__file__).resolve().parents[1]/"core/dashboard_resume_component/index.html").read_text()
    assert html.count('emit("restore"')==1
    assert 'openButton.onclick=()=>{if(busy||args.manual_restore!==true||!valid(entry))return;emit("restore"' in html
    assert 'manual:true' in html
    assert 'args.restore&&!restored' not in html


def test_ordinary_dashboard_navigation_never_exports_or_forces_rerun(monkeypatch):
    from core import dashboard_application as app
    from core import dashboard_history_batch as batch
    class State(dict):
        __getattr__ = dict.__getitem__
        __setattr__ = dict.__setitem__
    event={"races":[{"race_id":"race1"},{"race_id":"race2"}]}
    state=State(dashboard_event_snapshot=event)
    monkeypatch.setattr(app.st,"session_state",state)
    monkeypatch.setattr(app.st,"query_params",{"ka_resume":"1"})
    for name in ("markdown","title","caption","divider"):
        monkeypatch.setattr(app.st,name,lambda *a,**k:None)
    monkeypatch.setattr(app.st,"radio",lambda *a,**k:"保存した予想を開く")
    monkeypatch.setattr(app,"_render_saved_prediction_open",lambda:None)
    def forbidden(*a,**k):
        raise AssertionError("navigation must not export or force rerun")
    monkeypatch.setattr(app,"_queue_updated_resume",forbidden)
    monkeypatch.setattr(app.st,"rerun",forbidden)
    def render(event,callback):
        state.dashboard_event_snapshot=event
        return False
    monkeypatch.setattr(app,"_render_event",render)
    app.render_dashboard(None)
    assert not state.get("dashboard_device_dirty")
    def changed(event,callback):
        state.dashboard_event_snapshot=dict(event,changed=True)
        return True
    monkeypatch.setattr(app,"_render_event",changed)
    app.render_dashboard(None)
    assert state.dashboard_device_dirty is True


def test_ordinary_view_does_not_capture_or_write_url():
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    app=(root/"app.py").read_text()
    dashboard=(root/"core/dashboard_application.py").read_text()
    assert "or first_capture" not in app
    assert "capture_key" not in app
    assert 'st.query_params["ka_race"]=current' not in dashboard
    assert 'if _queue_updated_resume(st.session_state.dashboard_event_snapshot)' not in dashboard


def test_lineup_html_cache_respects_data_practice_and_refresh(monkeypatch):
    from core import game_race_ui as ui
    calls=[]
    monkeypatch.setattr(ui,"document",lambda *a,**k: calls.append((a,k)) or str(len(calls)))
    session={}
    view=[{"no":"1","name":"馬一"}]
    def render(v=view,practice=None,refresh=False):
        return ui.cached_lineup_document(session,v,"race",None,None,None,practice,refresh=refresh)
    assert render()=="1"
    assert render([dict(view[0])])=="1"
    assert render(practice={"record":None})=="2"
    assert render(practice={"record":None},refresh=True)=="3"
    assert render([{"no":"1","name":"馬一","stable":"A"}])=="4"
    assert len(calls)==4


def test_lineup_release_replaces_cached_html_and_component_once(monkeypatch):
    from core import game_race_ui as ui, race_explorer_ui as explorer
    session = {}
    calls = []
    monkeypatch.setattr(ui, "document", lambda *a, **kw: calls.append(1) or explorer.COMPARISON_UI_RELEASE)

    def render():
        return (ui.lineup_mount(session, "same-race"),
                ui.cached_lineup_document(session, [], "same-race", None, None, None, None))

    before = render()
    assert render() == before
    monkeypatch.setattr(explorer, "COMPARISON_UI_RELEASE", "new-release")
    after = render()
    assert before[0] != after[0] and after[1] == "new-release"
    assert render() == after and len(calls) == 2


def test_horizontal_race_picker_selection_and_restore():
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_string("""
import streamlit as st
from core.dashboard_application import _render_race_navigation
st.session_state.setdefault('dashboard_selected_race_id','race9')
races=[dict(race_id='race'+str(i),race_number=str(i)+'R',date='2026-12-20',race_mode='nar',venue='水沢') for i in (9,1,12,2)]
if st.button('restore'):
    st.session_state.dashboard_selected_race_id='race12'
r=_render_race_navigation(races)
st.write(r['race_id'])
""")
    app.run(timeout=30)
    assert not app.exception
    picker=app.radio[-1]
    assert picker.options==['1R','2R','9R','12R']
    assert picker.value=='race9'
    picker.set_value('race2').run(timeout=30)
    assert not app.exception
    assert app.session_state['dashboard_selected_race_id']=='race2'
    app.button[0].click().run(timeout=30)
    assert not app.exception
    assert app.radio[-1].value=='race12'
    assert app.session_state['dashboard_selected_race_id']=='race12'


def test_native_race_banner_does_not_duplicate_comparison_or_cache(monkeypatch):
    from bs4 import BeautifulSoup
    from core import game_race_ui as ui
    from tests.test_race_explorer_ui import field
    _,_,info,view=field('nar',3)
    session={}
    def doc(external):
        return BeautifulSoup(ui.cached_lineup_document(session,view,info['race_id'],None,None,None,None,
                            external_banner=external),'html.parser')
    embedded=doc(False)
    assert embedded.select_one('.compact-race-banner')
    native=doc(True)
    assert not native.select('.compact-race-banner')
    assert len(native.select('[data-compact-pane="compact-basic"] tbody tr'))==3
    assert doc(False).select_one('.compact-race-banner')
    from pathlib import Path
    app=(Path(__file__).resolve().parents[1]/'app.py').read_text()
    part=app[app.index('def render_game_prediction('):app.index('def render_full_field_commentary(')]
    assert part.index('banner_slot.markdown') < part.index('quick, detail_update = _render_race_update_actions(rid)') < part.index('comparison_area = st.container()')
    assert 'external_banner=True' in part
    assert 'render_game_prediction(result, show_header=True)' not in app
