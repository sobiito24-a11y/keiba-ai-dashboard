"""Device-local last archive; never use a shared server cache."""
from pathlib import Path
import base64
import binascii

MAX_BYTES = 20 * 1024 * 1024

def encode_archive(name, payload, signature):
    if len(payload) > MAX_BYTES:
        return None
    return dict(name=name, data=base64.b64encode(payload).decode("ascii"), signature=signature)

def decode_archive(message):
    if not isinstance(message, dict) or message.get("kind") != "restore":
        return None
    name, data = message.get("name"), message.get("data")
    if not isinstance(name,str) or not name.lower().endswith((".keiba",".zip")) or len(name)>255:
        return None
    if not isinstance(data,str) or len(data)>4*((MAX_BYTES+2)//3):
        return None
    try:
        raw=base64.b64decode(data,validate=True)
    except (ValueError,binascii.Error):
        return None
    return (name,raw) if 0<len(raw)<=MAX_BYTES else None

def browser_resume(*, save=None, manual_restore=False):
    from streamlit.components.v1 import declare_component
    import streamlit as st
    generation = st.session_state.get("dashboard_resume_generation", 0)
    component=declare_component("keiba_browser_resume",path=str(Path(__file__).with_name("dashboard_resume_component")))
    return component(save=save,restore=False,manual_restore=manual_restore,key=f"dashboard_browser_resume_v4_{generation}",default=None)

def race_navigation_state(races, race_id):
    """A URL may select only a race present in the validated archive."""
    for r in races:
        if race_id and str(r.get("race_id") or "")==race_id:
            day=str(r.get("date") or "日付不明")
            mode=str(r.get("race_mode") or "")
            venue=str(r.get("venue") or "会場不明")
            return {"dashboard_date":day, f"dashboard_race_mode_{day}":mode,
                    f"dashboard_venue_{day}_{mode}":venue,"dashboard_selected_race_id":race_id}
    return {}

def updated_archive(event):
    """Serialize only an explicitly updated event; not on ordinary reruns."""
    from .prediction_snapshot import keiba_bytes, keiba_file_name
    import hashlib
    payload = keiba_bytes(event)
    name = keiba_file_name(event)
    signature = f"{name}:{len(payload)}:{hashlib.sha256(payload).hexdigest()}"
    return encode_archive(name, payload, signature)
