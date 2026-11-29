import hashlib, time
from fastapi.testclient import TestClient
from backend.main import app
from backend.scanner import service
from backend.api import routes
from backend.scanner.scan import scan_path

client=TestClient(app)
def test_filter_and_stats(tmp_path):
    (tmp_path/'a.txt').write_text('abc'); (tmp_path/'b.bin').write_bytes(b'12345')
    assert service.files(str(tmp_path),ext='.txt')['count']==1
    assert service.files(str(tmp_path),min_size=4)['count']==1
    assert service.files(str(tmp_path),q='A')['count']==1
    totals=service.extension_totals(str(tmp_path))
    assert totals['total_files']==2 and not totals['truncated']
    child=tmp_path/'sub';child.mkdir();(child/'nested.txt').write_text('nested')
    listing=service.directory_entries(str(tmp_path))
    assert {x['name'] for x in listing['items']}=={'a.txt','b.bin','sub'}
    assert [x['name'] for x in service.directory_entries(str(tmp_path),ext='txt')['items']]==['a.txt']
    try: service.files(str(tmp_path),location=str(tmp_path.parent)); assert False
    except ValueError: pass

def test_duplicates_chunked(tmp_path):
    data=b'x'*2000000
    (tmp_path/'a.dat').write_bytes(data); (tmp_path/'b.dat').write_bytes(data)
    d=service.duplicates(str(tmp_path)); assert len(d)==1 and d[0]['sha256']==hashlib.sha256(data).hexdigest()

def test_cleanup_requires_confirmation_and_protects(tmp_path,monkeypatch):
    (tmp_path/'x.tmp').write_text('temporary')
    monkeypatch.setattr(service,'DB_PATH',tmp_path/'db.sqlite')
    try: service.cleanup_delete([str(tmp_path/'x.tmp')],False); assert False
    except ValueError: pass
    try: service.cleanup_delete(['/etc/passwd'],True); assert False
    except ValueError: pass
    c=service.cleanup_candidates(str(tmp_path)); assert any(x['path'].endswith('x.tmp') for x in c)

def test_cleanup_delete_logs_successful_trash(tmp_path,monkeypatch):
    import send2trash
    target=tmp_path/'x.tmp'; target.write_bytes(b'temporary')
    monkeypatch.setattr(service,'DB_PATH',tmp_path/'db.sqlite')
    moved=[]; monkeypatch.setattr(send2trash,'send2trash',lambda p:moved.append(p))
    result=service.cleanup_delete([str(target)],True)
    assert result['count']==1 and moved==[str(target)]
    record=service.operation_history(1)[0]
    assert record['action']=='cleanup' and record['bytes']==len(b'temporary')

def test_cleanup_simulation_is_dry_run(tmp_path):
    target=tmp_path/'x.tmp'; target.write_text('temporary data')
    result=service.simulate_cleanup([str(target)])
    assert result['simulation'] and result['files_changed'] is False
    assert result['estimated_bytes']==len('temporary data') and target.exists()
    try: service.simulate_cleanup([str(tmp_path/'ordinary.txt')]); assert False
    except FileNotFoundError: pass

def test_duplicate_delete_revalidates_duplicates(tmp_path):
    target=tmp_path/'ordinary.txt'; target.write_text('not a duplicate')
    try: service.delete_duplicates(str(tmp_path),[str(target)],True); assert False
    except ValueError: pass

def test_duplicate_delete_requires_confirmed_verified_file(tmp_path,monkeypatch):
    import send2trash
    monkeypatch.setattr(service,'DB_PATH',tmp_path/'db.sqlite')
    a=tmp_path/'a.txt'; b=tmp_path/'b.txt'; a.write_text('same'); b.write_text('same')
    moved=[]; monkeypatch.setattr(send2trash,'send2trash',lambda p:moved.append(p))
    try: service.delete_duplicates(str(tmp_path),[str(a)],False); assert False
    except ValueError: pass
    try: service.delete_duplicates(str(tmp_path),[str(a),str(b)],True); assert False
    except ValueError: pass
    try: service.delete_duplicates(str(tmp_path),[str(a),str(a)],True); assert False
    except ValueError: pass
    result=service.delete_duplicates(str(tmp_path),[str(a)],True)
    assert result['count']==1 and result['reversible_via_recycle_bin'] and moved==[str(a)]
    assert service.operation_history(1)[0]['action']=='duplicate'

def test_cleanup_routes_require_explicit_confirmation(tmp_path):
    target=tmp_path/'x.tmp'; target.write_text('temporary')
    dry=client.post('/api/cleanup/simulate',json={'paths':[str(target)]})
    assert dry.status_code==200 and dry.json()['files_changed'] is False and target.exists()
    denied=client.post('/api/cleanup/delete',json={'paths':[str(target)],'confirmed':False})
    assert denied.status_code==400 and target.exists()
    assert client.get('/api/reports').status_code==200

def test_sqlite_and_reports(tmp_path,monkeypatch):
    monkeypatch.setattr(service,'DB_PATH',tmp_path/'db.sqlite')
    (tmp_path/'café-東京.txt').write_text('Unicode filename')
    service._save(scan_path(str(tmp_path)))
    assert service.history(1)[0]['root']==str(tmp_path.resolve())
    assert service.latest_scan(str(tmp_path))['root']==str(tmp_path.resolve())
    assert 'application/json' in service.report(str(tmp_path),'json')[1]
    assert service.report(str(tmp_path),'csv')[0].startswith('section,name,size_bytes,path,details')
    assert '<html' in service.report(str(tmp_path),'html')[0].lower()
    pdf,mime=service.report(str(tmp_path),'pdf')
    assert mime=='application/pdf' and pdf.startswith(b'%PDF')

def test_drive_samples_and_insufficient_prediction(tmp_path,monkeypatch):
    monkeypatch.setattr(service,'DB_PATH',tmp_path/'db.sqlite')
    drive={'path':'C:','device':'disk0','total':1000,'used':500,'free':500}
    service.record_drive_samples([drive]); service.record_drive_samples([drive])
    assert len(service.drive_history())==1
    prediction=service.prediction()
    assert prediction['available'] is False and '3 instantanés' in prediction['reason']

def test_job_progress_and_cancel(tmp_path,monkeypatch):
    monkeypatch.setattr(service,'DB_PATH',tmp_path/'db.sqlite')
    for i in range(8): (tmp_path/f'{i}.txt').write_text('a')
    jid=service.start_scan(str(tmp_path)); end=time.time()+5
    while service.job(jid)['status'] in ('queued','running') and time.time()<end: time.sleep(.01)
    j=service.job(jid); assert j['status']=='completed'; assert j['result']['files']>=8
    jid=service.start_scan(str(tmp_path)); assert service.cancel(jid)

def test_api(tmp_path):
    r=client.post('/api/scan',json={'path':str(tmp_path)}); assert r.status_code==200 and 'job_id' in r.json()
    jid=r.json()['job_id']; assert client.get('/api/scan/'+jid).status_code==200
    assert client.get('/api/files',params={'path':str(tmp_path)}).status_code==200
    assert client.get('/api/scan/latest',params={'path':str(tmp_path)}).status_code==200
    assert client.get('/api/stats/extensions',params={'path':str(tmp_path)}).json()['total_files']==0
    assert client.get('/api/stats/map',params={'path':str(tmp_path)}).status_code==200
    assert client.get('/api/drives').status_code==200
    assert client.get('/api/duplicates',params={'path':str(tmp_path)}).status_code==200
    assert client.get('/api/reports').status_code==200
    assert client.get('/api/history/operations').status_code==200
    pdf=client.get('/api/reports/pdf',params={'path':str(tmp_path)})
    assert pdf.status_code==200 and pdf.headers['content-type'].startswith('application/pdf')

def test_validation(tmp_path):
    r=client.post('/api/scan',json={'path':str(tmp_path/'missing')}); assert r.status_code==400

def test_local_api_token(monkeypatch):
    monkeypatch.setattr(routes,'API_TOKEN','test-session-token')
    assert client.get('/api/history').status_code==403
    assert client.get('/api/history',headers={'X-DiskNova-Token':'test-session-token'}).status_code==200
    assert client.get('/health').status_code==200
