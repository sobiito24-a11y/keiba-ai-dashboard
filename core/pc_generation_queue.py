"""Private, narrowly scoped generation requests. No arbitrary commands or payloads."""
from datetime import datetime, timedelta, timezone, date
import secrets
import time

JST=timezone(timedelta(hours=9))
TTL=1800
MODES={'all','jra','nar'}
FIELDS=('id','day','mode','status','created_at','started_at','finished_at','filename','race_count','sha256','result_kind')
TABLE='keiba_pc_generation.jobs'
SQLITE_DDL="""CREATE TABLE jobs(id TEXT PRIMARY KEY, day TEXT NOT NULL, mode TEXT NOT NULL,
status TEXT NOT NULL, created_at BIGINT NOT NULL, started_at BIGINT, finished_at BIGINT,
filename TEXT, race_count INTEGER, sha256 TEXT, result_kind TEXT);
CREATE UNIQUE INDEX one_active ON jobs ((1)) WHERE status IN ('queued','running');"""

class QueueError(ValueError): pass

def today(): return datetime.now(JST).date()

def normalize(day,mode, *, current=None):
    if isinstance(day,str): day=date.fromisoformat(day)
    current=current or today()
    if not isinstance(day,date) or day not in (current,current+timedelta(days=1)): raise QueueError('依頼可能なのは今日・明日の開催のみです。')
    if mode not in MODES: raise QueueError('開催区分が不正です。')
    return day.isoformat(),mode

class Queue:
    def __init__(self,cur,*,postgres=True):
        self.c=cur; self.pg=postgres; self.table=TABLE if postgres else 'jobs'
    def execute(self,q,p=()): self.c.execute(q.replace('?', '%s') if self.pg else q,p)
    def _row(self,row): return dict(zip(FIELDS,row)) if row else None
    def _read(self,condition,p=(),suffix=''):
        self.execute(f"SELECT {','.join(FIELDS)} FROM {self.table} WHERE {condition} {suffix}",p)
        return self._row(self.c.fetchone())
    def expire(self,now):
        self.execute(f"UPDATE {self.table} SET status='expired',finished_at=? WHERE status='queued' AND created_at<?",(now,now-TTL))
    def enqueue(self,day,mode,*,now=None,current=None):
        day,mode=normalize(day,mode,current=current); now=int(time.time()) if now is None else now
        self.expire(now)
        previous=self._read("day=? AND mode=? AND status='copied'",(day,mode),"ORDER BY created_at DESC LIMIT 1")
        if previous:return previous,False
        job=secrets.token_hex(16)
        self.execute(f"INSERT INTO {self.table}(id,day,mode,status,created_at) VALUES(?,?,?,'queued',?) ON CONFLICT DO NOTHING",(job,day,mode,now))
        created=self.c.rowcount==1
        row=self._read('id=?',(job,)) if created else self._read("status IN ('queued','running')",suffix='ORDER BY created_at LIMIT 1')
        if row is None: raise QueueError('状態が変わりました。再読み込みしてください。')
        return row,created
    def recent(self):
        self.execute(f"SELECT {','.join(FIELDS)} FROM {self.table} ORDER BY created_at DESC LIMIT 10")
        return [self._row(r) for r in self.c.fetchall()]
    def claim(self,*,now=None):
        now=int(time.time()) if now is None else now
        self.expire(now)
        lock=' FOR UPDATE SKIP LOCKED' if self.pg else ''
        self.execute(f"UPDATE {self.table} SET status='running',started_at=? WHERE id=(SELECT id FROM {self.table} WHERE status='queued' AND created_at>=? ORDER BY created_at LIMIT 1{lock}) AND status='queued' RETURNING {','.join(FIELDS)}",(now,now-TTL))
        return self._row(self.c.fetchone())
    def finish(self,job,*,ok,filename=None,race_count=None,sha256=None,result_kind=None,now=None):
        import re
        now=int(time.time()) if now is None else now
        current=self._read("id=? AND status='running'",(job,))
        if not current: raise QueueError('処理中の依頼が存在しません。')
        if ok:
            expected=current['day'].replace('-','')+'_'+current['mode']
            if (not isinstance(filename,str) or not re.fullmatch(re.escape(expected)+r'(?:_[0-9a-f]{12})?\.keiba',filename) or not isinstance(race_count,int) or not 1<=race_count<=200 or not isinstance(sha256,str) or not re.fullmatch('[0-9a-f]{64}',sha256) or result_kind not in {'generated','existing'}): raise QueueError('生成結果の整合性エラー')
        else: filename=race_count=sha256=result_kind=None
        self.execute(f"UPDATE {self.table} SET status=?,finished_at=?,filename=?,race_count=?,sha256=?,result_kind=? WHERE id=? AND status='running'",('copied' if ok else 'failed',now,filename,race_count,sha256,result_kind,job))
        if self.c.rowcount!=1: raise QueueError('処理状態の競合')
