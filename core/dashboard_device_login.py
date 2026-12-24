"""Private same-origin browser bridge. It never receives the management key."""
from pathlib import Path
import secrets


def queue(state, op, token=None):
    command=dict(id=secrets.token_hex(16),op=op)
    if op=="write":command["token"]=token
    state["_cloud_archive_device_command"]=command


def bridge(st):
    """Acknowledge exactly the current command; ignore old component values."""
    from streamlit.components.v1 import declare_component
    state=st.session_state
    component=declare_component("keiba_device_login",path=str(Path(__file__).with_name("dashboard_device_login_component")))
    command=state.get("_cloud_archive_device_command") or {}
    message=component(**command,key="keiba_owner_device_login_v1",default=None)
    if (command and isinstance(message,dict) and message.get("id")==command.get("id")
            and message.get("op")==command.get("op")):
        state.pop("_cloud_archive_device_command",None)
        return message
    return None
