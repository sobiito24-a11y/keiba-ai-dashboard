"""Private archive UI. Public users never list, open, or update stored files."""
from __future__ import annotations

import time
import os
from datetime import datetime, timedelta, timezone

from .dashboard_cloud_archive import (ArchiveError, ArchiveConflict, DeviceLoginExpired, Store,
    authorized, config, key_matches, safe_connection_issue, DEVICE_LOGIN_DAYS)
from . import dashboard_device_login as device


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
        preserve.update(("_cloud_archive_authorized","_cloud_archive_device_digest",
                         "_cloud_archive_device_expires","_cloud_archive_device_checked",
                         "_cloud_archive_device_command","_cloud_archive_issue_device"))
    for key in list(state.keys()):
        if key not in preserve:
            state.pop(key, None)


def _login(st,cfg):
    state=st.session_state
    def submit(remember=False):
        key=state.pop("_cloud_archive_access_input","")
        if time.monotonic()<state.get("_cloud_archive_blocked_until",0):
            state["_cloud_archive_login_error"]="少し待ってから再度お試しください。"
            return
        if key_matches(key,cfg.admin_hash):
            state["_cloud_archive_authorized"]=cfg.admin_hash
            state["_cloud_archive_device_checked"]=True
            state.pop("_cloud_archive_device_command",None)
            if remember:
                state["_cloud_archive_issue_device"]=True
            else:
                device.queue(state,"clear")
            state.pop("_cloud_archive_login_error",None)
            state.pop("_cloud_archive_failed",None)
        else:
            failures=state.get("_cloud_archive_failed",0)+1
            state["_cloud_archive_failed"]=failures
            if failures>=5:
                state["_cloud_archive_blocked_until"]=time.monotonic()+30
                state["_cloud_archive_failed"]=0
            state["_cloud_archive_login_error"]="管理者キーが一致しません。"
    if (state.get("_cloud_archive_device_command") or {}).get("op")=="read":
        st.caption("この端末の保存済みログインを確認中です。")
    # Opt in with an explicit action instead of an easy-to-miss checkbox.
    # Enter must not silently persist a credential on a shared computer.
    with st.form("cloud_archive_admin",enter_to_submit=False):
        st.text_input("管理者キー",type="password",key="_cloud_archive_access_input")
        st.caption("自分だけが使う端末ならログインを維持できます。共有端末は「今回だけログイン」を選んでください。")
        st.form_submit_button(f"ログイン（この端末で{DEVICE_LOGIN_DAYS}日間維持）",type="primary",
                              use_container_width=True,on_click=submit,args=(True,))
        st.form_submit_button("今回だけログイン",use_container_width=True,on_click=submit,args=(False,))
    if state.get("_cloud_archive_login_error"):
        st.error(state["_cloud_archive_login_error"])


def _logout_request(state):
    digest=state.get("_cloud_archive_device_digest")
    forget_private(state,keep_auth=False)
    state["_cloud_archive_device_checked"]=True
    if digest:state["_cloud_archive_revoke_digest"]=digest
    device.queue(state,"clear")


def _device_session(st,store):
    """One read/issue/clear acknowledgement per browser session operation."""
    state=st.session_state
    cfg=store.cfg
    if state.get("_cloud_archive_authorized") and not authorized(state,cfg):
        _logout_request(state)
    digest=state.pop("_cloud_archive_revoke_digest",None)
    if digest:
        try:
            store.revoke_device(digest)
        except Exception:
            state["_cloud_archive_device_notice"]=("warning","管理者ログアウトしましたが、サーバ側の端末解除は確認できませんでした。")
    if state.pop("_cloud_archive_issue_device",False) and authorized(state,cfg):
        try:
            token,digest,expiry=store.issue_device_token()
            state["_cloud_archive_device_digest"]=digest
            state["_cloud_archive_device_expires"]=expiry
            device.queue(state,"write",token)
        except Exception:
            state["_cloud_archive_device_notice"]=("warning","端末ログイン維持を作成できませんでした。現在のログインは有効です。")
    if not authorized(state,cfg) and not state.get("_cloud_archive_device_checked"):
        state["_cloud_archive_device_checked"]=True
        device.queue(state,"read")
    message=device.bridge(st)
    if message:
        op,ok=message.get("op"),message.get("ok") is True
        if op=="read" and not authorized(state,cfg) and ok and message.get("token"):
            try:
                remembered=store.restore_device_token(message["token"])
                if remembered:
                    digest,expiry=remembered
                    state["_cloud_archive_authorized"]=cfg.admin_hash
                    state["_cloud_archive_device_digest"]=digest
                    state["_cloud_archive_device_expires"]=expiry
                else:
                    device.queue(state,"clear")
            except Exception:
                state["_cloud_archive_device_notice"]=("warning","保存済みログインを確認できませんでした。再読込するか、管理者キーでログインしてください。")
        elif op=="read" and not ok:
            state["_cloud_archive_device_notice"]=("warning","このブラウザでは保存済みログインを読み取れません。今回だけログインできます。")
        elif op=="write":
            if ok:
                try:
                    if message.get("replaced"):store.revoke_browser_token(message["replaced"])
                except Exception:
                    pass
                state["_cloud_archive_device_notice"]=("success",f"この端末のログインを{DEVICE_LOGIN_DAYS}日間維持します。")
            else:
                digest=state.pop("_cloud_archive_device_digest",None)
                state.pop("_cloud_archive_device_expires",None)
                try:
                    if digest:store.revoke_device(digest)
                except Exception:
                    pass
                state["_cloud_archive_device_notice"]=("warning","この端末ではログイン維持を保存できませんでした。現在のログインは有効です。")
        elif op=="clear":
            try:
                if message.get("token"):store.revoke_browser_token(message["token"])
            except Exception:
                state["_cloud_archive_device_notice"]=("warning","端末ログインのサーバ側解除を確認できませんでした。")
            if not ok:
                state["_cloud_archive_device_notice"]=("warning","ブラウザの保存情報を削除できませんでした。共有端末ではブラウザのサイトデータも削除してください。")
    notice=state.pop("_cloud_archive_device_notice",None)
    if notice:
        (st.success if notice[0]=="success" else st.warning)(notice[1])


def _remember_args(state):
    digest=state.get("_cloud_archive_device_digest")
    return {"remember_digest":digest} if digest else {}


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
    store=Store(cfg)
    _device_session(st,store)
    if not authorized(state,cfg):
        if state.get("_cloud_archive_open"):
            forget_private(state,keep_auth=False)
        _login(st,cfg)
        return None
    expiry=state.get("_cloud_archive_device_expires")
    command=state.get("_cloud_archive_device_command") or {}
    if type(expiry) is int and command.get("op")!="write":
        until=datetime.fromtimestamp(expiry,timezone(timedelta(hours=9)))
        st.caption(f"この端末のログイン維持期限：{until:%Y/%m/%d %H:%M}（日本時間）")
    elif command.get("op")=="write":
        st.caption("この端末にログイン維持情報を保存中です。")
    st.button("管理者ログアウト",key="cloud_archive_logout",
              on_click=lambda:_logout_request(state))
    active=state.get("_cloud_archive_open") or {}
    auth_args=_remember_args(state)
    try:
        archives=store.list_archives(**auth_args)
    except DeviceLoginExpired:
        _logout_request(state)
        st.rerun()
        return None
    except Exception as exc:
        st.warning("保管先に接続できません。読み込み済みデータは消去しません。診断："+safe_connection_issue(exc))
        # A restored device token must be verified before exposing private data.
        return store if active and not auth_args else None

    from .pc_generation_ui import render as render_pc_generation
    render_pc_generation(st,store,auth_args)

    with st.expander("新規.keiba登録",expanded=not archives):
        st.caption("原本を保管します。利用者への公開は行いません。")
        upload=st.file_uploader("登録する.keiba",key="cloud_archive_file",accept_multiple_files=False)
        if st.button("登録して開く",disabled=upload is None,key="cloud_archive_register",use_container_width=True) and upload is not None:
            try:
                aid,created=store.register(upload.name,upload.getvalue(),**auth_args)
                archives=store.list_archives(**auth_args)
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
            name,raw,revisions=store.open(aid,**auth_args)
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
        revision,changed=store.save_race(active["id"],race,revisions.get(str(race_id),0),**_remember_args(state))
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
