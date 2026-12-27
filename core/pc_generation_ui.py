"""Private owner UI only; disabled until explicit deployment setup."""
import os
import time
from datetime import timedelta
from .dashboard_cloud_archive import authorized, DeviceLoginExpired
from .pc_generation_queue import Queue,QueueError,today

def enabled(st):
    try: return str(os.environ.get('KEIBA_PC_GENERATION_ENABLED') or st.secrets.get('KEIBA_PC_GENERATION_ENABLED',''))=='1'
    except Exception: return os.environ.get('KEIBA_PC_GENERATION_ENABLED')=='1'

def render(st,store,auth_args):
    if not enabled(st) or not authorized(st.session_state,store.cfg): return
    with st.expander('PCで.keiba生成',expanded=False):
        st.caption('本人のPCに依頼します。PC起動・専用ワーカー・Googleドライブ同期が必要です。')
        with st.form('pc_generation_request',enter_to_submit=False):
            day=st.date_input('開催日',today(),min_value=today(),max_value=today()+timedelta(days=1),key='pc_generation_day')
            mode=st.selectbox('開催区分',['nar','jra','all'],format_func=lambda x:{'nar':'地方','jra':'中央','all':'全会場'}[x],key='pc_generation_mode')
            requested=st.form_submit_button('PCに.keiba生成を依頼',type='primary',use_container_width=True)
        st.button('依頼状況を更新',key='pc_generation_refresh')
        try:
            with store.db() as c:
                store._require_device(c,auth_args.get('remember_digest'))
                q=Queue(c,postgres=store.cfg.backend=='postgres')
                q.expire(int(time.time()))
                if requested:
                    row,created=q.enqueue(day,mode)
                else: row=created=None
                rows=q.recent()
            if requested:
                st.success('依頼を受け付けました。PC側の開始を待ちます。' if created else '既存の依頼があります。二重実行していません。')
            for r in rows:
                state={'queued':'PC待機（30分で期限切れ）','running':'PC処理中','copied':'Drive同期フォルダへコピー済み（クラウド同期は未確認）','failed':'失敗：PCログを確認','expired':'期限切れ：再依頼可'}.get(r['status'],'不明')
                st.write(f"{r['day']} / {r['mode']}　{state}")
                if r['filename']: st.caption(f"{r['filename']}　{r['race_count']}R　{'既存ファイル' if r['result_kind']=='existing' else '新規生成'}")
        except DeviceLoginExpired: st.warning('ログイン期限が切れました。再ログインしてください。')
        except QueueError as e: st.warning(str(e))
        except Exception: st.warning('PC生成用の接続が未設定です。既存のクラウド保管は引き続き利用できます。')
