import csv, hashlib, html, io, json, os, sqlite3, tempfile, threading, time
from collections import Counter
from pathlib import Path
from datetime import datetime
from backend.scanner.scan import scan_path, validate_root, validate_exclusions, is_link_or_junction

DB_PATH = Path(os.environ.get('DISKNOVA_DB', Path.home()/'.disknova'/'disknova.sqlite3'))
JOBS={}; JOB_LOCK=threading.Lock()

def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db=sqlite3.connect(DB_PATH, timeout=15); db.row_factory=sqlite3.Row
    db.execute('CREATE TABLE IF NOT EXISTS scans(id INTEGER PRIMARY KEY, root TEXT, created REAL, files INTEGER, folders INTEGER, bytes INTEGER, errors INTEGER, result TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS drive_samples(id INTEGER PRIMARY KEY, volume_key TEXT NOT NULL, volume TEXT NOT NULL, created REAL NOT NULL, total INTEGER NOT NULL, used INTEGER NOT NULL, free INTEGER NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS operations(id INTEGER PRIMARY KEY, created REAL NOT NULL, action TEXT NOT NULL, path TEXT NOT NULL, bytes INTEGER NOT NULL)')
    db.commit(); return db

def _save(result):
    with connect() as db: db.execute('INSERT INTO scans(root,created,files,folders,bytes,errors,result) VALUES(?,?,?,?,?,?,?)',(result['root'],time.time(),result['files'],result['folders'],result['bytes'],result['errors'],json.dumps(result)))

def record_drive_samples(drives):
    """Sample local volume capacity at most once per volume per hour."""
    now=time.time()
    with connect() as db:
        for drive in drives:
            key=str(drive.get('device') or drive.get('path') or '')+'|'+str(drive.get('path') or '')
            last=db.execute('SELECT created FROM drive_samples WHERE volume_key=? ORDER BY created DESC LIMIT 1',(key,)).fetchone()
            if last and now-float(last['created'])<3600: continue
            db.execute('INSERT INTO drive_samples(volume_key,volume,created,total,used,free) VALUES(?,?,?,?,?,?)',
                       (key,str(drive.get('path') or ''),now,int(drive.get('total') or 0),int(drive.get('used') or 0),int(drive.get('free') or 0)))

def drive_history(limit=1000):
    with connect() as db:
        return [dict(r) for r in db.execute('SELECT volume_key,volume,created,total,used,free FROM drive_samples ORDER BY created DESC LIMIT ?', (max(1,min(int(limit),5000)),))]

def start_scan(root, excluded_paths=None):
    base=validate_root(root); excluded=validate_exclusions(base, excluded_paths); jid=os.urandom(12).hex(); ev=threading.Event()
    item={'id':jid,'status':'queued','progress':{'visited':0,'files':0,'folders':0,'bytes':0},'result':None,'error':None,'event':ev}
    with JOB_LOCK: JOBS[jid]=item
    def update(p): item['progress']=p
    def run():
        item['status']='running'
        try:
            r=scan_path(str(base),update,ev,excluded_paths=excluded); r['job_id']=jid; item['result']=r; item['status']='cancelled' if r['cancelled'] else 'completed'
            if not r['cancelled']: _save(r)
        except Exception as e: item['error']=str(e); item['status']='failed'
    threading.Thread(target=run,daemon=True).start(); return jid

def job(jid):
    with JOB_LOCK: j=JOBS.get(jid)
    if not j: return None
    return {k:j[k] for k in ('id','status','progress','result','error')}
def cancel(jid):
    with JOB_LOCK: j=JOBS.get(jid)
    if not j: return False
    j['event'].set(); return True

def files(root, q=None, ext=None, min_size=None, max_size=None, after=None, before=None, kind=None, location=None, limit=1000, offset=0, sort='path', descending=False, created_after=None, created_before=None):
    base=validate_root(root); out=[]; stack=[base]; limit=max(1,min(int(limit),5000)); offset=max(0,int(offset))
    location_base=Path(location).expanduser().resolve(strict=False) if location else None
    if location_base and not location_base.is_relative_to(base): raise ValueError('Search location must be inside the selected root')
    truncated=False
    while stack and len(out)<100000:
        cur=stack.pop()
        try:
            with os.scandir(cur) as it:
                for e in it:
                    try:
                        if len(out)>=100000: truncated=True; break
                        if is_link_or_junction(e): continue
                        if e.is_dir(follow_symlinks=False): stack.append(Path(e.path)); continue
                        if not e.is_file(follow_symlinks=False): continue
                        s=e.stat(follow_symlinks=False); p=Path(e.path); ex=p.suffix.lower(); name=e.name; created=getattr(s,'st_birthtime',None)
                        if q and q.casefold() not in name.casefold(): continue
                        if ext and ex != (ext.lower() if ext.startswith('.') else '.'+ext.lower()): continue
                        if min_size is not None and s.st_size<min_size or max_size is not None and s.st_size>max_size: continue
                        if after is not None and s.st_mtime<after or before is not None and s.st_mtime>before: continue
                        if created_after is not None or created_before is not None:
                            if created is None or (created_after is not None and created<created_after) or (created_before is not None and created>created_before): continue
                        if kind and ((kind=='image' and ex not in {'.jpg','.jpeg','.png','.gif','.bmp','.webp','.tiff'}) or (kind=='video' and ex not in {'.mp4','.mkv','.mov','.avi','.webm'}) or (kind=='audio' and ex not in {'.mp3','.wav','.flac','.ogg','.m4a'}) or (kind=='document' and ex not in {'.pdf','.doc','.docx','.txt','.odt','.xls','.xlsx','.ppt','.pptx'})): continue
                        if location_base and not p.is_relative_to(location_base): continue
                        out.append({'path':str(p),'name':name,'size':s.st_size,'modified':s.st_mtime,'created':created,'extension':ex or '(sans extension)'})
                    except OSError: pass
        except OSError: pass
    key={'path':lambda x:x['path'].casefold(),'name':lambda x:x['name'].casefold(),'size':lambda x:x['size'],'modified':lambda x:x['modified']}.get(sort,lambda x:x['path'].casefold())
    out.sort(key=key,reverse=descending); return {'items':out[offset:offset+limit],'count':len(out),'offset':offset,'limit':limit,'truncated':truncated}

def directory_entries(path, q=None, ext=None, sort='name', descending=False, limit=1000, offset=0):
    base=validate_root(path); items=[]
    try:
        with os.scandir(base) as entries:
            for entry in entries:
                try:
                    if is_link_or_junction(entry): continue
                    if q and q.casefold() not in entry.name.casefold(): continue
                    if ext and Path(entry.name).suffix.casefold() != (ext.casefold() if ext.startswith('.') else '.'+ext.casefold()): continue
                    st=entry.stat(follow_symlinks=False); is_dir=entry.is_dir(follow_symlinks=False)
                    items.append({'path':entry.path,'name':entry.name,'kind':'directory' if is_dir else 'file','size':_tree_size(Path(entry.path)) if is_dir else st.st_size,'modified':st.st_mtime,'extension':Path(entry.name).suffix.lower()})
                except OSError: continue
    except OSError: pass
    key={'path':lambda x:x['path'].casefold(),'name':lambda x:(x['kind']!='directory',x['name'].casefold()),'size':lambda x:x['size'],'modified':lambda x:x['modified']}.get(sort,lambda x:(x['kind']!='directory',x['name'].casefold()))
    items.sort(key=key,reverse=descending)
    limit=max(1,min(int(limit),5000)); offset=max(0,int(offset))
    return {'path':str(base),'parent':str(base.parent) if base.parent!=base else None,'items':items[offset:offset+limit],'count':len(items),'offset':offset,'limit':limit}

def extension_totals(root):
    base=validate_root(root); counts=Counter(); file_counts=Counter(); stack=[base]; total_files=0; errors=0
    while stack:
        current=stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        if is_link_or_junction(entry): continue
                        if entry.is_dir(follow_symlinks=False): stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            size=entry.stat(follow_symlinks=False).st_size; ext=Path(entry.name).suffix.lower() or '(sans extension)'
                            counts[ext]+=size; file_counts[ext]+=1; total_files+=1
                    except OSError: errors+=1
        except OSError: errors+=1
    items=[{'extension':ext,'files':file_counts[ext],'bytes':size} for ext,size in counts.most_common()]
    return {'items':items,'total_files':total_files,'errors':errors,'truncated':False,'root':str(base)}

def duplicates(root):
    """Compare every regular file below root, hashing only files sharing a size."""
    base=validate_root(root); by_size={}; stack=[base]
    while stack:
        d=stack.pop()
        try:
            with os.scandir(d) as entries:
                for e in entries:
                    try:
                        if is_link_or_junction(e): continue
                        if e.is_dir(follow_symlinks=False): stack.append(Path(e.path))
                        elif e.is_file(follow_symlinks=False):
                            st=e.stat(follow_symlinks=False)
                            if st.st_size: by_size.setdefault(st.st_size,[]).append({'path':e.path,'name':e.name,'size':st.st_size,'modified':st.st_mtime,'extension':Path(e.name).suffix.lower()})
                    except OSError: pass
        except OSError: pass
    groups={}
    for size, candidates in by_size.items():
        if len(candidates)<2: continue
        for f in candidates:
            try:
                h=hashlib.sha256()
                with open(f['path'],'rb') as stream:
                    for chunk in iter(lambda:stream.read(1024*1024),b''): h.update(chunk)
                groups.setdefault((size,h.hexdigest()),[]).append(f)
            except OSError: continue
    return [{'sha256':k[1],'size':k[0],'files':v,'wasted_bytes':k[0]*(len(v)-1)} for k,v in groups.items() if len(v)>1]

PROTECTED_NAMES={'windows','system32','syswow64','program files','program files (x86)','programdata','$recycle.bin','system volume information','etc','bin','sbin','usr','var','proc','sys','dev','boot','root','lib','lib64'}
TEMP_NAMES={'temp','tmp','cache','caches','logs','log','crash dumps','thumbnails'}
EXT_SAFE={'.tmp','.temp','.cache','.log','.old','.bak'}
def protected(path):
    p=Path(path).resolve(strict=False)
    if p == Path(p.anchor): return True
    if any(part.casefold() in PROTECTED_NAMES for part in p.parts): return True
    home=Path.home().resolve()
    # Never allow deleting user profile roots or application/system roots.
    if p in {home,Path('/'),Path('/tmp'),Path('/var/tmp')} : return True
    return False

def cleanup_candidates(root):
    base=validate_root(root); candidates=[]; stack=[base]
    while stack:
        d=stack.pop()
        try:
            for e in os.scandir(d):
                try:
                    if is_link_or_junction(e): continue
                    p=Path(e.path).resolve(strict=True)
                    if protected(p): continue
                    if e.is_dir(follow_symlinks=False):
                        if e.name.casefold() in TEMP_NAMES: candidates.append({'path':str(p),'size':_tree_size(p),'reason':'temporary/cache/log directory'})
                        else: stack.append(p)
                    elif e.is_file(follow_symlinks=False) and (Path(e.name).suffix.lower() in EXT_SAFE or e.name.startswith('~$')):
                        candidates.append({'path':str(p),'size':e.stat(follow_symlinks=False).st_size,'reason':'temporary/cache/log file'})
                except OSError: continue
        except OSError: continue
    # Don't double-list files inside a candidate directory
    dirs=[Path(x['path']) for x in candidates if Path(x['path']).is_dir()]
    return [x for x in candidates if not any(Path(x['path'])!=d and d in Path(x['path']).parents for d in dirs)]
def _tree_size(p):
    total=0; stack=[p]
    while stack:
        d=stack.pop()
        try:
            for e in os.scandir(d):
                try:
                    if is_link_or_junction(e): continue
                    if e.is_dir(follow_symlinks=False): stack.append(Path(e.path))
                    elif e.is_file(follow_symlinks=False): total+=e.stat(follow_symlinks=False).st_size
                except OSError: pass
        except OSError: pass
    return total

def cleanup_delete(paths, confirmed=False):
    if not confirmed: raise ValueError('Explicit confirmation is required')
    validated=[]; seen=set()
    for raw in paths:
        raw_path=Path(raw).expanduser()
        if raw_path.is_symlink() or any(parent.is_symlink() for parent in raw_path.parents): raise ValueError('Symbolic links cannot be cleaned')
        p=raw_path.resolve(strict=True)
        if protected(p): raise ValueError('Protected path')
        if not (p.is_file() or p.is_dir()): raise ValueError('Only files and directories can be trashed')
        # Require allowed name/location and disallow arbitrary paths.
        allowed=(p.is_dir() and p.name.casefold() in TEMP_NAMES) or (p.is_file() and (p.suffix.lower() in EXT_SAFE or p.name.startswith('~$')))
        if not allowed: raise ValueError('Path is not an approved cleanup candidate')
        if p in seen: raise ValueError('Duplicate cleanup path selected more than once')
        seen.add(p); validated.append(p)
    try: from send2trash import send2trash
    except ImportError: raise RuntimeError('send2trash is required')
    deleted=[]
    for p in validated:
        size=_tree_size(p) if p.is_dir() else p.stat().st_size
        send2trash(str(p)); deleted.append(str(p))
        with connect() as db: db.execute('INSERT INTO operations(created,action,path,bytes) VALUES(?,?,?,?)',(time.time(),'cleanup',str(p),size))
    return {'trashed':deleted,'count':len(deleted),'reversible_via_recycle_bin':True}

def history(limit=100):
    with connect() as db: return [dict(r) for r in db.execute('SELECT id,root,created,files,folders,bytes,errors FROM scans ORDER BY id DESC LIMIT ?', (max(1,min(limit,1000)),))]
def operation_history(limit=100):
    with connect() as db: return [dict(r) for r in db.execute('SELECT id,created,action,path,bytes FROM operations ORDER BY id DESC LIMIT ?', (max(1,min(int(limit),1000)),))]
def latest_scan(root):
    base=validate_root(root)
    with connect() as db:
        row=db.execute('SELECT created,result FROM scans WHERE root=? ORDER BY id DESC LIMIT 1',(str(base),)).fetchone()
    if not row: return None
    data=json.loads(row['result'] or '{}'); data['stored_at']=row['created']; return data
def recommendations(root=None):
    with connect() as db:
        if root:
            rows=[dict(r) for r in db.execute('SELECT root,created,files,folders,bytes,result FROM scans WHERE root=? ORDER BY id DESC LIMIT 10',(str(validate_root(root)),))]
        else:
            rows=[dict(r) for r in db.execute('SELECT root,created,files,folders,bytes,result FROM scans ORDER BY id DESC LIMIT 10')]
    if not rows: return {'recommendations':[],'note':'Aucune donnée de scan enregistrée : analysez un dossier pour obtenir des constats.'}
    rec=[]; now=time.time()
    try: data=json.loads(rows[0]['result'] or '{}')
    except (TypeError,json.JSONDecodeError): data={}
    for f in data.get('top_files',[]):
        size=int(f.get('size') or 0); age_days=max(0,(now-float(f.get('modified') or now))/86400)
        if size>=1_000_000_000 and age_days>=180:
            rec.append({'type':'review_old_large_file','path':f.get('path'),'size':size,'age_days':round(age_days),'message':f"Fichier volumineux et ancien détecté ({size} octets, environ {round(age_days)} jours). Examinez-le avant toute action."})
        elif size>=5_000_000_000:
            rec.append({'type':'review_large_file','path':f.get('path'),'size':size,'message':f"Fichier volumineux détecté ({size} octets). Vérifiez s’il est toujours nécessaire."})
    for d in data.get('top_folders',[]):
        size=int(d.get('size') or 0)
        if size>=10_000_000_000:
            rec.append({'type':'review_large_folder','path':d.get('path'),'size':size,'message':f"Ce dossier représente {size} octets dans l’analyse; vérifiez son contenu et sa nécessité."})
    return {'recommendations':rec[:10],'based_on_scan':{'root':rows[0]['root'],'created':rows[0]['created'],'files':rows[0]['files'],'bytes':rows[0]['bytes']},'note':'Recommandations générées uniquement depuis le dernier scan local; elles suggèrent une vérification et ne suppriment rien.'}
def prediction():
    rows=drive_history(5000); by_volume={}
    for row in rows: by_volume.setdefault(row['volume_key'],[]).append(row)
    predictions=[]
    for volume, samples in by_volume.items():
        samples.sort(key=lambda row:row['created'])
        if len(samples)<3 or samples[-1]['created']-samples[0]['created']<86400: continue
        first,last=samples[0],samples[-1]; days=(last['created']-first['created'])/86400
        rate=(last['used']-first['used'])/days
        if rate>0:
            days_left=max(0,last['free']/rate)
            predictions.append({'volume':last['volume'],'sample_count':len(samples),'observed_days':round(days,2),'consumption_bytes_per_day':round(rate),'estimated_days_to_full':round(days_left,1),'estimated_full_date':datetime.fromtimestamp(last['created']+days_left*86400).isoformat(timespec='seconds')})
    if not predictions:
        return {'available':False,'reason':'Prévision non fiable : au moins 3 instantanés de capacité sur 24 heures avec une consommation positive sont requis. Les instantanés locaux sont espacés d’au moins une heure.'}
    return {'available':True,'volumes':predictions,'note':'Extrapolation linéaire descriptive à partir des instantanés locaux observés; la date n’est pas une garantie.'}
def report(root, fmt):
    if fmt not in {'json','csv','html','pdf'}: raise ValueError('Unsupported report format')
    data=scan_path(root)
    data['duplicates']=duplicates(root)
    data['recommendations']=recommendations(root)['recommendations']
    if fmt=='json': return json.dumps(data,ensure_ascii=False,indent=2), 'application/json'
    if fmt=='csv':
        s=io.StringIO(); w=csv.DictWriter(s,fieldnames=['section','name','size_bytes','path','details']); w.writeheader()
        w.writerow({'section':'statistics','name':'files','size_bytes':data['files'],'path':data['root'],'details':f"folders={data['folders']}; scanned_bytes={data['bytes']}; errors={data['errors']}"})
        for f in data['top_files']: w.writerow({'section':'large_file','name':f['name'],'size_bytes':f['size'],'path':f['path'],'details':f.get('extension','')})
        for group in data['duplicates']:
            for f in group['files']: w.writerow({'section':'duplicate','name':f['name'],'size_bytes':f['size'],'path':f['path'],'details':f"SHA256={group['sha256']}; waste_bytes={group['wasted_bytes']}"})
        for item in data['recommendations']: w.writerow({'section':'recommendation','name':item['type'],'size_bytes':item.get('size',0),'path':item.get('path',''),'details':item['message']})
        return s.getvalue(),'text/csv'
    if fmt=='html':
        rows=''.join(f"<tr><td>{html.escape(f['name'])}</td><td>{f['size']}</td><td>{html.escape(f['path'])}</td></tr>" for f in data['top_files'])
        dup=''.join(f"<li>{html.escape(f['path'])} — SHA-256 {g['sha256']} — {g['wasted_bytes']} bytes recoverable in group</li>" for g in data['duplicates'] for f in g['files'])
        rec=''.join(f"<li>{html.escape(r['message'])}</li>" for r in data['recommendations'])
        return f"<!doctype html><html><head><meta charset='utf-8'><title>DiskNova report</title></head><body><h1>DiskNova storage report</h1><p>Root: {html.escape(data['root'])}</p><p>{data['files']} files; {data['folders']} folders; {data['bytes']} scanned bytes; {data['errors']} access errors</p><h2>Largest files</h2><table><tr><th>Name</th><th>Bytes</th><th>Path</th></tr>{rows}</table><h2>Duplicate files</h2><ul>{dup}</ul><h2>Recommendations</h2><ul>{rec}</ul></body></html>",'text/html'
    if fmt=='pdf':
        try: from reportlab.pdfgen import canvas
        except ImportError: raise RuntimeError('PDF export requires reportlab')
        b=io.BytesIO(); c=canvas.Canvas(b); y=790
        def pdf_text(value): return str(value).encode('cp1252','replace').decode('cp1252')
        for line in ['DiskNova storage report',f"Root: {data['root'][:90]}",f"Files: {data['files']}    Folders: {data['folders']}",f"Scanned size: {data['bytes']} bytes",f"Access errors: {data['errors']}",f"Duplicate groups: {len(data['duplicates'])}",f"Recommendations: {len(data['recommendations'])}",'','Largest files:']:
            c.drawString(48,y,pdf_text(line[:115])); y-=18
        for f in data['top_files'][:25]:
            if y<45: c.showPage(); y=790
            c.drawString(52,y,pdf_text(f"{f['size']} B  {f['name'][:78]}")); y-=15
        if y<80: c.showPage(); y=790
        y-=10; c.drawString(48,y,'Duplicate groups:'); y-=16
        for group in data['duplicates'][:20]:
            for f in group['files']:
                if y<45: c.showPage(); y=790
                c.drawString(52,y,pdf_text(f"{group['size']} B  {f['name'][:60]}  SHA256 {group['sha256'][:20]}")); y-=14
        if y<60: c.showPage(); y=790
        y-=10; c.drawString(48,y,'Recommendations:'); y-=16
        for item in data['recommendations'][:10]:
            if y<45: c.showPage(); y=790
            c.drawString(52,y,pdf_text(item['message'][:105])); y-=14
        c.save(); return b.getvalue(),'application/pdf'
    raise ValueError('Unsupported report format')


def simulate_cleanup(paths):
    """Estimate the exact selected, allow-listed paths; never mutates the filesystem."""
    candidates=[]
    for raw in paths:
        raw_path=Path(raw).expanduser()
        if raw_path.is_symlink() or any(parent.is_symlink() for parent in raw_path.parents): raise ValueError('Symbolic links cannot be cleaned')
        p=raw_path.resolve(strict=True)
        if protected(p): raise ValueError(f'Protected path: {p}')
        allowed=(p.is_dir() and p.name.casefold() in TEMP_NAMES) or (p.is_file() and (p.suffix.lower() in EXT_SAFE or p.name.startswith('~$')))
        if not allowed: raise ValueError(f'Not an approved temporary/cache/log candidate: {p}')
        size=_tree_size(p) if p.is_dir() else p.stat().st_size
        candidates.append({'path':str(p),'size':size,'reason':'candidate selected; dry-run only'})
    return {'simulation':True,'count':len(candidates),'estimated_bytes':sum(c['size'] for c in candidates),'items':candidates,'files_changed':False}


def delete_duplicates(root, paths, confirmed=False):
    if not confirmed: raise ValueError('Explicit confirmation is required')
    base=validate_root(root)
    groups=duplicates(str(base))
    allowed={str(Path(f['path']).resolve()) for group in groups for f in group['files']}
    selected=[]; seen=set()
    for raw in paths:
        raw_path=Path(raw).expanduser()
        if raw_path.is_symlink() or any(parent.is_symlink() for parent in raw_path.parents): raise ValueError('Symbolic links cannot be trashed')
        p=raw_path.resolve(strict=True)
        if not p.is_relative_to(base) or str(p) not in allowed: raise ValueError('Selected path is not a verified duplicate within the scanned root')
        if protected(p): raise ValueError('Protected path')
        if p in seen: raise ValueError('Duplicate file path selected more than once')
        seen.add(p); selected.append(p)
    if not selected: raise ValueError('Select at least one duplicate file')
    selected_set={str(p) for p in selected}
    for group in groups:
        group_paths={str(Path(f['path']).resolve()) for f in group['files']}
        if group_paths and group_paths.issubset(selected_set):
            raise ValueError('At least one verified copy must remain in each duplicate group')
    try: from send2trash import send2trash
    except ImportError: raise RuntimeError('send2trash is required')
    trashed=[]
    for p in selected:
        size=p.stat().st_size
        send2trash(str(p)); trashed.append(str(p))
        with connect() as db: db.execute('INSERT INTO operations(created,action,path,bytes) VALUES(?,?,?,?)',(time.time(),'duplicate',str(p),size))
    return {'trashed':trashed,'count':len(trashed),'reversible_via_recycle_bin':True}


def report_formats():
    return [{'format':name,'label':label} for name,label in [('pdf','PDF'),('csv','CSV'),('json','JSON'),('html','HTML')]]
