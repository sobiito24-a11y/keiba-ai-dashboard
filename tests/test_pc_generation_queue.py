from datetime import date
import sqlite3
from pathlib import Path
import hashlib,json,zipfile,threading
from types import SimpleNamespace
import pytest
from core.pc_generation_queue import Queue,QueueError,SQLITE_DDL,normalize,today
from tools import pc_generation_worker as worker
from tools.keiba_drive_sync import digest


def setup(p):
    with sqlite3.connect(p) as db: db.executescript(SQLITE_DDL)
def q(db): return Queue(db.cursor(),postgres=False)

def test_queue_dedup_claim_result(tmp_path):
    p=tmp_path/'db';setup(p)
    with sqlite3.connect(p) as db:
        a,new=q(db).enqueue(today(),'nar',now=1000);assert new
        b,new=q(db).enqueue(today(),'all',now=1000);assert not new and a==b
        c=q(db).claim(now=1001);assert c['status']=='running';assert q(db).claim(now=1002) is None
        with pytest.raises(QueueError):q(db).finish(a['id'],ok=True,filename='../wrong',race_count=2,sha256='a'*64,result_kind='generated')
        q(db).finish(a['id'],ok=True,filename=today().strftime('%Y%m%d')+'_nar.keiba',race_count=2,sha256='a'*64,result_kind='generated',now=1003)
        b,new=q(db).enqueue(today(),'nar',now=1004);assert not new and b['status']=='copied'

def test_expired_stale_and_retry(tmp_path):
    p=tmp_path/'db';setup(p)
    with sqlite3.connect(p) as db:
        first,_=q(db).enqueue(today(),'nar',now=1);assert q(db).claim(now=1802) is None
        assert q(db).recent()[0]['status']=='expired';second,new=q(db).enqueue(today(),'nar',now=1803);assert new
        q(db).claim(now=1804);q(db).finish(second['id'],ok=False,now=1805);third,new=q(db).enqueue(today(),'nar',now=1806);assert new

def test_reject_dates_and_commands():
    with pytest.raises(QueueError): normalize('2000-01-01','nar')
    with pytest.raises(QueueError): normalize(today(),'nar; cmd')

def make_archive(p,mode):
    day=today().isoformat();m='nar' if mode=='all' else mode
    s={'format':'keiba-prediction-snapshot','schema_version':1,'scope':{'dates':[day],'race_modes':[m],'race_count':1},'races':[{'race_id':'123','date':day,'race_mode':m,'horses':[{'horse_no':1}]}]}; b=json.dumps(s).encode(); manifest={'format':s['format'],'schema_version':1,'race_count':1,'snapshot_sha256':hashlib.sha256(b).hexdigest()}
    with zipfile.ZipFile(p,'w') as z: z.writestr('manifest.json',json.dumps(manifest));z.writestr('snapshot.json',b)

def test_worker_build_and_copy_without_network(tmp_path):
    root=tmp_path/'data'; drive=tmp_path/'drive';drive.mkdir();day=today().strftime('%Y%m%d');(root/day/'html').mkdir(parents=True)
    calls=[]
    def builder(inp,**kw):
        calls.append(kw);make_archive(kw['output_path'],kw['mode']);return SimpleNamespace(batch_report=SimpleNamespace(errors=(),skipped_race_count=0,predicted_race_count=1))
    job={'id':'a'*32,'day':today().isoformat(),'mode':'nar'}
    out=worker.generate(job,root,drive,builder=builder,collector=lambda **kw:pytest.fail('unexpected collector'))
    assert out['result_kind']=='generated';assert out['race_count']==1;assert digest(drive/out['filename'])==digest(root/day/out['filename'])
    assert worker.generate(job,root,drive,builder=builder)['result_kind']=='existing';assert len(calls)==1

def test_partial_never_copies(tmp_path):
    root=tmp_path/'data';drive=tmp_path/'drive';drive.mkdir();day=today().strftime('%Y%m%d');(root/day/'html').mkdir(parents=True)
    def bad(inp,**kw):
        make_archive(kw['output_path'],kw['mode']);return SimpleNamespace(batch_report=SimpleNamespace(errors=(),skipped_race_count=1,predicted_race_count=1))
    with pytest.raises(ValueError):worker.generate({'id':'b'*32,'day':today().isoformat(),'mode':'nar'},root,drive,builder=bad)
    assert not list(drive.iterdir());assert not (root/day/f'{day}_nar.keiba').exists()

def test_owner_only_real_streamlit_button(monkeypatch,tmp_path):
    from streamlit.testing.v1 import AppTest
    from core.dashboard_cloud_archive import Store,config
    from core import pc_generation_ui
    admin='a'*64; path=tmp_path/'test.sqlite3';setup(path)
    monkeypatch.setenv('KEIBA_ARCHIVE_LOCAL_SQLITE',str(path)); monkeypatch.setenv('KEIBA_ARCHIVE_LOCAL_TEST','1');monkeypatch.setenv('KEIBA_ARCHIVE_ADMIN_SHA256',admin);monkeypatch.setenv('KEIBA_PC_GENERATION_ENABLED','1')
    source='''\nimport streamlit as st\nfrom core.dashboard_cloud_archive import Store,config\nfrom core.pc_generation_ui import render\nrender(st,Store(config()),{})\n'''
    guest=AppTest.from_string(source).run();assert not guest.exception;assert len(guest.button)==0
    owner=AppTest.from_string(source);owner.session_state['_cloud_archive_authorized']=admin;owner.run();assert not owner.exception
    assert any(b.label=='PCに.keiba生成を依頼' for b in owner.button)
    next(b for b in owner.button if b.label=='PCに.keiba生成を依頼').click().run();assert not owner.exception
    with sqlite3.connect(path) as db: assert len(q(db).recent())==1
    monkeypatch.setenv('KEIBA_PC_GENERATION_ENABLED','0');owner.run();assert len(owner.button)==0
