"""Copy finished, validated .keiba archives to a private, existing Drive sync folder.
No browser access, credentials, network calls, source deletes or overwrites.
"""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, os, re, shutil, sys, tempfile, time, zipfile
from pathlib import Path

PATTERN = re.compile(r'^(\d{8})_(all|nar|jra)\.keiba$', re.I)
MAX = 250_000_000
MAX_MEMBER = 200_000_000

class InvalidArchive(ValueError): pass

def fingerprint(path):
    s=path.stat(); return (s.st_size,s.st_mtime_ns)

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()

def validate(path, day, mode):
    if not path.is_file() or path.is_symlink() or path.stat().st_size > MAX: raise InvalidArchive('invalid file or size')
    with zipfile.ZipFile(path) as z:
        if sorted(z.namelist()) != ['manifest.json','snapshot.json']: raise InvalidArchive('unexpected archive members')
        if any(i.file_size>MAX_MEMBER for i in z.infolist()): raise InvalidArchive('member too large')
        manifest=json.loads(z.read('manifest.json')); raw=z.read('snapshot.json'); snap=json.loads(raw)
    if any(x.get('format')!='keiba-prediction-snapshot' or x.get('schema_version')!=1 for x in (manifest,snap)): raise InvalidArchive('format/schema mismatch')
    if manifest.get('snapshot_sha256')!=hashlib.sha256(raw).hexdigest(): raise InvalidArchive('snapshot checksum mismatch')
    races=snap.get('races'); scope=snap.get('scope') or {}
    if not isinstance(races,list) or not races or manifest.get('race_count')!=len(races) or scope.get('race_count')!=len(races): raise InvalidArchive('empty or count mismatch')
    expected=dt.datetime.strptime(day,'%Y%m%d').date().isoformat()
    if scope.get('dates')!=[expected]: raise InvalidArchive('date mismatch')
    if len({str(r.get('race_id')) for r in races})!=len(races) or any(not r.get('race_id') or not r.get('horses') or r.get('date')!=expected for r in races): raise InvalidArchive('race identity mismatch')
    modes={r.get('race_mode') for r in races}
    if not modes or not modes <= {'nar','jra'} or set(scope.get('race_modes') or [])!=modes or mode!='all' and modes!={mode}: raise InvalidArchive('race mode mismatch')
    return len(races)

def safe_copy(source, destination, day, mode):
    before=fingerprint(source); count=validate(source,day,mode); sha=digest(source)
    if before!=fingerprint(source): raise InvalidArchive('source changed during validation')
    target=destination/source.name
    if target.exists():
        if target.is_file() and not target.is_symlink() and digest(target)==sha: return 'unchanged',target,count
        target=destination/f'{source.stem}_{sha[:12]}.keiba'
        if target.exists():
            if target.is_file() and not target.is_symlink() and digest(target)==sha: return 'unchanged',target,count
            raise InvalidArchive('existing destination conflict; not overwritten')
    # Stage and validate a temporary copy before publishing. Never overwrite a different file.
    fd,tempname=tempfile.mkstemp(prefix='.keiba-copy-',suffix='.tmp',dir=destination); os.close(fd); temp=Path(tempname)
    try:
        shutil.copyfile(source,temp)
        if before!=fingerprint(source) or digest(temp)!=sha: raise InvalidArchive('source changed during copy')
        validate(temp,day,mode)
        if target.exists(): raise InvalidArchive('destination appeared during copy')
        if os.name=='nt': os.rename(temp,target)  # Windows rename will fail if target exists.
        else: os.link(temp,target); temp.unlink()  # no replacement on POSIX either
        if digest(target)!=sha: raise InvalidArchive('destination readback mismatch')
        return 'copied',target,count
    finally:
        if temp.exists(): temp.unlink()

class Monitor:
    def __init__(self,source,destination): self.source=source; self.destination=destination; self.seen={}; self.done={}
    def scan(self,day):
        folder=self.source/day
        if not folder.is_dir() or folder.is_symlink(): return []
        results=[]
        for p in sorted(folder.iterdir()):
            match=PATTERN.fullmatch(p.name)
            if not match or match[1]!=day or p.is_symlink() or not p.is_file(): continue
            try:
                fp=fingerprint(p)
                # Stable across two scans; structural and cryptographic validation on copy.
                if self.seen.get(p)!=fp: self.seen[p]=fp; continue
                if self.done.get(p)==fp: continue
                outcome,target,n=safe_copy(p,self.destination,day,match[2].lower())
                self.done[p]=fp; results.append((outcome,target.name,n))
            except (OSError,ValueError,KeyError,TypeError,AttributeError,zipfile.BadZipFile) as e:
                results.append(('waiting',p.name,str(e)))
        return results

def main():
    parser=argparse.ArgumentParser(description='Validate and copy completed .keiba into an existing private Google Drive sync folder.')
    parser.add_argument('--source',type=Path,default=Path.home()/'Documents'/'Codex'/'Keiba_AI_Data'/'morning')
    parser.add_argument('--drive-folder',type=Path)
    parser.add_argument('--date',help='YYYYMMDD; omit to follow the current local date')
    parser.add_argument('--interval',type=int,default=15)
    parser.add_argument('--once',action='store_true')
    args=parser.parse_args(); source=args.source.expanduser().resolve()
    if args.date: dt.datetime.strptime(args.date,'%Y%m%d')
    if not source.is_dir(): parser.error(f'source folder not found: {source}')
    if args.drive_folder is None:
        print('Choose a PRIVATE existing folder inside Google Drive for desktop (My Drive). No raw HTML will be synced.')
        try:
            import tkinter as tk
            from tkinter import filedialog
            root=tk.Tk(); root.withdraw(); chosen=filedialog.askdirectory(title='Select private Google Drive destination',mustexist=True); root.destroy()
        except Exception:
            chosen=input('Private Google Drive folder: ').strip().strip('"')
        if not chosen: return 1
        destination=Path(chosen).expanduser().resolve()
    else: destination=args.drive_folder.expanduser().resolve()
    if not destination.is_dir(): parser.error('Existing Drive folder required; will not create an unverified folder.')
    if destination==source or source in destination.parents or destination in source.parents: parser.error('Source and destination must be separate.')
    print(f'Source: {source}\nDestination: {destination}\nOnly completed .keiba files; keep drive sync app running. Local copy is NOT verification of cloud upload.')
    interval=max(5,args.interval); watcher=Monitor(source,destination)
    try:
        while True:
            day=args.date or dt.date.today().strftime('%Y%m%d')
            for row in watcher.scan(day): print(dt.datetime.now().isoformat(timespec='seconds'),*row,flush=True)
            time.sleep(interval)
            if args.once:
                for row in watcher.scan(day): print(*row,flush=True)
                break
    except KeyboardInterrupt: return 0
    return 0
if __name__=='__main__': raise SystemExit(main())
