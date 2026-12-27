"""PC-side worker for private owner requests. Run only on the owner's PC.
Default builds only from locally collected HTML. Optional existing collector is
opt-in on the PC only after its user confirms provider authorization. No URLs,
commands, credentials or paths are accepted from the queue.
"""
from __future__ import annotations
import argparse, os, re, sys, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from core.pc_generation_queue import Queue,normalize
from tools.keiba_drive_sync import safe_copy,digest


def generate(job,source,drive,*,collect=False,mobile_root=None,builder=None,collector=None):
    day,mode=normalize(job['day'],job['mode']); compact=day.replace('-','')
    if not re.fullmatch('[a-f0-9]{32}',job['id']): raise ValueError('bad request ID')
    date_root=source/compact
    target=date_root/f'{compact}_{mode}.keiba'; stage=date_root/'.pc_generation'/job['id']/target.name
    kind='existing'
    if not target.exists():
        from tools.morning_pipeline import pipeline_paths,selected_modes,run_collector
        from tools.build_keiba_from_collected import build_keiba_from_collected
        if collect:
            if mobile_root is None: raise ValueError('existing PC collector root must be configured locally')
            paths=pipeline_paths(source,compact,mode); paths.html_root.mkdir(parents=True,exist_ok=True);paths.logs_root.mkdir(parents=True,exist_ok=True)
            responses=[]
            for m in selected_modes(mode):
                responses.append((collector or run_collector)(mobile_root=mobile_root,mode=m,race_date=compact,paths=paths,overwrite=False,headless=False,no_pause_on_login=False))
            if responses and all(r.no_races for r in responses): raise ValueError('no races in requested mode')
        html=date_root/'html'
        if not html.is_dir(): raise ValueError('locally saved HTML not found')
        stage.parent.mkdir(parents=True,exist_ok=False)
        report=(builder or build_keiba_from_collected)(html,race_date=compact,mode=mode,output_path=stage,overwrite=False,logs_dir=date_root/'logs')
        result=report.batch_report
        if result.errors or result.skipped_race_count or result.predicted_race_count<=0: raise ValueError('incomplete prediction; inspect local diagnostics')
        from tools.keiba_drive_sync import validate
        validate(stage,compact,mode)
        if target.exists(): raise ValueError('another local generation created a file; no overwrite')
        if os.name=='nt': os.rename(stage,target)
        else: os.link(stage,target);stage.unlink()
        kind='generated'
    status,copied,n=safe_copy(target,drive,compact,mode)
    return {'filename':copied.name,'race_count':n,'sha256':digest(copied),'result_kind':kind}


def connect(dsn):
    import psycopg
    from psycopg.conninfo import conninfo_to_dict
    # Use the existing app's SSL certificate verification policy.
    from core.dashboard_cloud_archive import postgres_tls_options
    conn=psycopg.connect(dsn,connect_timeout=10,**postgres_tls_options(conninfo_to_dict(dsn)))
    try:
        with conn.cursor() as c:
            c.execute("SELECT current_user, has_schema_privilege(current_user,'keiba_owner_archive_v1','USAGE')")
            role, archive_access=c.fetchone()
        if role!='keiba_pc_worker' or archive_access:
            raise ValueError('worker role must be restricted and have no archive access')
        conn.commit()
        return conn
    except Exception:
        conn.close()
        raise


def main(argv=None):
    p=argparse.ArgumentParser(description='Owner PC worker. Never accept remote commands; only date/mode jobs.')
    p.add_argument('--source',type=Path,default=Path.home()/'Documents'/'Codex'/'Keiba_AI_Data'/'morning')
    p.add_argument('--drive-folder',type=Path,required=True)
    p.add_argument('--existing-authorized-workflow',action='store_true',help='Opt in only after confirming the existing collector is permitted by the data provider.')
    p.add_argument('--mobile-root',type=Path)
    p.add_argument('--once',action='store_true'); a=p.parse_args(argv)
    dsn=os.getenv('KEIBA_PC_WORKER_DSN','')
    if not dsn:p.error('Configure the restricted worker DSN privately on this PC. Never use the archive/admin DSN.')
    if a.existing_authorized_workflow and a.mobile_root is None:p.error('Set the actual local Mobile checkout explicitly.')
    root,drive=a.source.expanduser().resolve(),a.drive_folder.expanduser().resolve()
    if not root.is_dir() or not drive.is_dir() or root==drive or root in drive.parents or drive in root.parents:p.error('Specify separate existing local data and private Drive folders.')
    print('PC worker ready. Drive folder copies do not establish cloud upload. Ctrl+C to stop.')
    while True:
        try:
            with connect(dsn) as conn:
                with conn.cursor() as c: job=Queue(c).claim()
        except Exception:
            print('Queue connection failed; waiting (no collection performed).',flush=True)
            if a.once:return 1
            time.sleep(30); continue
        if job:
            try:
                out=generate(job,root,drive,collect=a.existing_authorized_workflow,mobile_root=a.mobile_root)
                ok=True
                print('Completed private Drive folder copy:',out['filename'],out['race_count'],flush=True)
            except (Exception,SystemExit):
                ok=False;out={};print('Generation failed; check local pipeline diagnostics. No automatic retry.',flush=True)
            try:
                with connect(dsn) as conn:
                    with conn.cursor() as c: Queue(c).finish(job['id'],ok=ok,**out)
            except Exception:
                print('Status write failed: stop and inspect before restarting; do not retry generation.',flush=True);return 1
            if not ok and a.once:return 1
        if a.once:return 0
        time.sleep(20)

if __name__=='__main__': raise SystemExit(main())
