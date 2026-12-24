"""Private archive UI. Public users never list, open, or update stored files."""
from __future__ import annotations

import time
import os

from .dashboard_cloud_archive import (ArchiveError, ArchiveConflict, Store,
    authorized, config, key_matches, safe_connection_issue)


def forget_private(state, *, keep_auth=True):
    """Discard private event, reference caches, and research attachments on exit."""
    if not state.get("_cloud_archive_open"):
        if not keep_auth:
            for key in list(state.keys()):
                if key.startswith("_cloud_archive_"):
                    state.pop(key,None)
        return
    preserve={"dashboard_action"}
    if keep_auth:
        preserve.add("_cloud_archive_authorized")
    for key in list(state.keys()):
        if key not in preserve:
            state.pop(key, None)


def _login(st,cfg):
    state=st.session_state
    def submit():
        key=state.pop("_cloud_archive_access_input","")
        if time.monotonic()<state.get("_cloud_archive_blocked_until",0):
            state["_cloud_archive_login_error"]="少し待ってから再度お試しください。"
            return
        if key_matches(key,cfg.admin_hash):
            state["_cloud_archive_authorized"]=cfg.admin_hash
            state.pop("_cloud_archive_login_error",None)
            state.pop("_cloud_archive_failed",None)
        else:
            failures=state.get("_cloud_archive_failed",0)+1
            state["_cloud_archive_failed"]=failures
            if failures>=5:
                state["_cloud_archive_blocked_until"]=time.monotonic()+30
                state["_cloud_archive_failed"]=0
            state["_cloud_archive_login_error"]="管理者キーが一致しません。"
    with st.form("cloud_archive_admin"):
        st.text_input("管理者キー",type="password",key="_cloud_archive_access_input")
        st.form_submit_button("管理者ログイン",on_click=submit)
    if state.get("_cloud_archive_login_error"):
        st.error(state["_cloud_archive_login_error"])


def render(st, load_payload):
    """Return a store only to a verified owner session, never to guests."""
    state=st.session_state
    st.subheader("クラウド保管")
    # Streamlit's top-level Secrets can be initialized lazily. Read only
    # the two keys belonging to this feature; never enumerate or display
    # unrelated deployment secrets or credentials.
    env=dict(os.environ)
    if not env.get("KEIBA_ARCHIVE_POSTGRES_DSN") or not env.get("KEIBA_ARCHIVE_ADMIN_SHA256"):
        for name in ("KEIBA_ARCHIVE_POSTGRES_DSN","KEIBA_ARCHIVE_ADMIN_SHA256"):
            if not env.get(name):
                try:
                    value=st.secrets.get(name)
                    if isinstance(value,str) and value:
                        env[name]=value
                except Exception:
                    pass
    try:
        cfg=config(env)
    except ArchiveError:
        forget_private(state,keep_auth=False)
        st.info("クラウド保管の接続設定が未完了です。通常の.keiba読み込みは引き続き使えます。")
        return None
    if cfg is None:
        forget_private(state,keep_auth=False)
        st.info("クラウド保管の接続設定が未完了です。通常の.keiba読み込みは引き続き使えます。")
        return None
    if not authorized(state,cfg):
        if state.get("_cloud_archive_open"):
            forget_private(state,keep_auth=False)
        _login(st,cfg)
        return None
    st.button("管理者ログアウト",key="cloud_archive_logout",
              on_click=lambda:forget_private(state,keep_auth=False))
    store=Store(cfg)
    active=state.get("_cloud_archive_open") or {}
    try:
        archives=store.list_archives()
    except Exception as exc:
        st.warning("保管先に接続できません。読み込み済みデータは消去しません。診断："+safe_connection_issue(exc))
        return store if active else None

    with st.expander("新規.keiba登録",expanded=not archives):
        st.caption("原本を保管します。利用者への公開は行いません。")
        upload=st.file_uploader("登録する.keiba",key="cloud_archive_file",accept_multiple_files=False)
        if st.button("登録して開く",disabled=upload is None,key="cloud_archive_register",use_container_width=True) and upload is not None:
            try:
                aid,created=store.register(upload.name,upload.getvalue())
                archives=store.list_archives()
                state["cloud_archive_picker"]=aid
                state["_cloud_archive_force_reload"]=True
                st.success("登録しました。" if created else "登録済みのファイルを開きます。")
            except ArchiveError as exc:
                st.error(str(exc))
            except Exception:
                st.error("登録できませんでした。原本を保持してください。")

    if not archives:
        st.info("保管データがありません。上の登録から.keibaを一度登録してください。")
        return None
    by_id={r["id"]:r for r in archives}
    def label(aid):
        r=by_id[aid]
        date=r["first_day"] if r["first_day"]==r["last_day"] else r["first_day"]+"〜"+r["last_day"]
        return f'{date} ｜ {r["race_count"]}R ｜ {r["filename"]}'
    ids=list(by_id)
    if state.get("cloud_archive_picker") not in by_id:
        state["cloud_archive_picker"]=ids[0]
    aid=st.selectbox("保管した開催データ",ids,index=None,format_func=label,key="cloud_archive_picker")
    reload_clicked=st.button("保管データを開き直す",key="cloud_archive_reload",use_container_width=True)
    force_reload=state.pop("_cloud_archive_force_reload",False)
    if aid and (active.get("id")!=aid or force_reload or reload_clicked):
        try:
            name,raw,revisions=store.open(aid)
            if not load_payload(name,raw):
                state.pop("_cloud_archive_open",None)
                return None
            active={"id":aid,"revisions":revisions}
            state["_cloud_archive_open"]=active
            st.success("クラウド保管データを開きました。")
        except Exception:
            st.warning("保管データを開けませんでした。保管先と元ファイルは変更していません。")
    if active:
        st.caption("選択したレースの簡易・一括更新で取得した情報を保管します。元の予想ファイルは変更しません。")
    return store if active else None


def save_refresh(st,store,race_id,event):
    """Save only the race actually refreshed, not the other races or navigation."""
    state=st.session_state
    active=state.get("_cloud_archive_open") or {}
    if not active.get("id") or not authorized(state,store.cfg) or not race_id:
        return False
    race=next((r for r in (event or {}).get("races",[]) if str(r.get("race_id"))==str(race_id)),None)
    if not race:
        return False
    revisions=dict(active.get("revisions") or {})
    try:
        revision,changed=store.save_race(active["id"],race,revisions.get(str(race_id),0))
        revisions[str(race_id)]=revision
        state["_cloud_archive_open"]=dict(active,revisions=revisions)
        if changed:
            st.caption("クラウド保管：更新内容を保存しました。")
        return changed
    except ArchiveConflict as exc:
        st.warning(str(exc))
    except ArchiveError as exc:
        st.warning(str(exc))
    except Exception:
        st.warning("クラウド保管に失敗しました。画面上のデータは保持しています。必要なら.keibaで保存してください。")
    return False
