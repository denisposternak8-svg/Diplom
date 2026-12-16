import argparse,hashlib,json,os,shutil,subprocess,sys,time,zipfile,webbrowser
from pathlib import Path
from urllib.request import Request,urlopen
import benchmark as b
ROOT=Path(__file__).resolve().parent
MODELS=ROOT/'models';RUNTIME=ROOT/'runtime/prism';RESULTS=ROOT/'results'
BNAME='Ternary-Bonsai-2-27B-PQ2_0.gguf'
BURL='https://huggingface.co/prism-ml/Ternary-Bonsai-2-27B-gguf/resolve/6ed5e12bf84b7a63069882c91dd9e9218647d17b/'+BNAME
BHASH='3907dc1658db1f78a9826bf8d5bcb8dc65db0d466388937af57f2294fae62ec1'
BSIZE=7206168928
def run(cmd,**kw):
    print('>',*map(str,cmd),flush=True);return subprocess.check_call(list(map(str,cmd)),cwd=ROOT,**kw)
def get(url,body=None,timeout=5):
    with urlopen(Request(url,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json'}),timeout=timeout) as f:return json.load(f)
def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def download(url,path,size,sha):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists() and path.stat().st_size==size and digest(path)==sha:print('OK',path.name);return
    tmp=path.with_suffix(path.suffix+'.partial')
    need=max(0,size-(tmp.stat().st_size if tmp.exists() else 0))
    if shutil.disk_usage(path.parent).free<need+2*2**30:raise RuntimeError('Not enough disk for '+path.name)
    # curl resumes partial downloads; verify before making a file visible.
    cmd=['curl.exe','--fail','--location','--retry','3','--continue-at','-','--output',str(tmp),url]
    run(cmd)
    if tmp.stat().st_size!=size or digest(tmp)!=sha:raise RuntimeError('Checksum/size mismatch: '+str(tmp))
    tmp.replace(path)
def prepare():
    RESULTS.mkdir(exist_ok=True);MODELS.mkdir(exist_ok=True)
    # Keep verified originals and pinned release assets.
    download(BURL,MODELS/BNAME,BSIZE,BHASH)
    release=json.loads((ROOT/'prism_release.json').read_text(encoding='utf-8-sig'))
    cache=ROOT/'downloads';cache.mkdir(exist_ok=True)
    stamp=RUNTIME/'release_verified.json'
    if not stamp.exists() or not (RUNTIME/'llama-server.exe').is_file():
        RUNTIME.mkdir(parents=True,exist_ok=True)
        for a in release:
            p=cache/a['name'];download(a['browser_download_url'],p,a['size'],a['digest'].split(':')[1])
            with zipfile.ZipFile(p) as z:
                for info in z.infolist():
                    if info.is_dir():continue
                    # Official distribution is flat or contains a wrapper directory.
                    name=Path(info.filename).name
                    if not name:continue
                    with z.open(info) as f,(RUNTIME/name).open('wb') as o:shutil.copyfileobj(f,o)
        if not (RUNTIME/'llama-server.exe').is_file():raise RuntimeError('llama-server.exe missing')
        b.save(stamp,release)
    else:print('OK PrismML runtime')
def bench(backend,api,model,fingerprint,run_prefix,patent=False):
    folder=RESULTS/('r06_'+run_prefix+'_'+hashlib.sha256(fingerprint.encode()).hexdigest()[:10]);folder.mkdir(parents=True,exist_ok=True)
    b.save(folder/'model_identity.json',{'model':model,'fingerprint':fingerprint})
    cmd=[sys.executable,ROOT/('patent232.py' if patent=='filtered' else 'patent231.py' if patent=='direct' else 'patent23.py' if patent else 'benchmark.py'),'--backend',backend,'--api',api,'--model',model,'--run',folder.name]
    if patent:cmd+=['--identity',fingerprint]
    run(cmd)
    summary=json.loads((folder/'summary.json').read_text(encoding='utf8'))
    if summary['errors'] or summary['processed']!=summary['total']:raise RuntimeError('Incomplete run. Inspect '+str(folder/'report.html')+' and rerun after fixing the error.')
def bonsai(patent,ngl):
    p=MODELS/BNAME;exe=RUNTIME/'llama-server.exe'
    if not p.is_file() or not exe.is_file():raise RuntimeError('First run preparation.')
    if p.stat().st_size!=BSIZE or digest(p)!=BHASH:raise RuntimeError('Bonsai checksum mismatch.')
    api='http://127.0.0.1:18087';model='Bonsai-2-27B'
    import socket
    with socket.socket() as s:s.bind(('127.0.0.1',18087))
    log=(RESULTS/'bonsai_server.log').open('a',encoding='utf8')
    proc=subprocess.Popen([str(exe),'-m',str(p),'--host','127.0.0.1','--port','18087','-c','16384' if patent else '4096','-ngl',str(ngl),'-b','256','-ub','128','--parallel','1','--alias',model],cwd=RUNTIME,stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try:
        for _ in range(300):
            if proc.poll() is not None:raise RuntimeError('Bonsai server exited; see results/bonsai_server.log')
            try:
                if any(x['id']==model for x in get(api+'/v1/models')['data']):break
            except Exception:pass
            time.sleep(1)
        else:raise RuntimeError('Bonsai startup timeout')
        print('Bonsai ready, GPU layer limit:',ngl,flush=True)
        bench('llama',api,model,BHASH+'-ngl'+str(ngl),'v232_bonsai27' if patent=='filtered' else 'v231_bonsai27' if patent=='direct' else 'v23_bonsai27' if patent else 'bonsai27_base',patent)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=30)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
        log.close()
def compare():
    from html import escape
    RESULTS.mkdir(exist_ok=True);rows=[]
    for p in sorted(RESULTS.glob('*/summary.json')):
        r=json.loads(p.read_text(encoding='utf8'))
        if not p.parent.name.startswith('smoke_') and 'metrics' in r:rows.append({'run':p.parent.name,**r})
    b.save(RESULTS/'comparison.json',rows)
    h=['<!doctype html><meta charset=utf-8><title>Model comparison</title><style>body{font:16px system-ui;margin:30px}td,th{padding:10px;border:1px solid #bbb}table{border-collapse:collapse}</style><h1>Сравнение без E5</h1><p>F1 слов — приближение, не экспертная физическая проверка. HF до/после отдельно от GGUF.</p><table><tr><th>Прогон</th><th>Обработано</th><th>Ошибки</th><th>с/запись</th>'+''.join('<th>'+x+' F1</th>' for x in b.FIELDS)+'</tr>']
    for r in rows:
        n=escape(r['run']);h.append(f'<tr><td><a href="{n}/report.html">{n}</a></td><td>{r["processed"]}/{r["total"]}</td><td>{r["errors"]}</td><td>{r["mean_seconds"] or 0:.2f}</td>'+''.join(f'<td>{100*(r["metrics"][k]["token_f1"] or 0):.1f}%</td>' for k in b.FIELDS)+'</tr>')
    p=RESULTS/'comparison.html';p.write_text(''.join(h)+'</table>',encoding='utf8');webbrowser.open(p.as_uri())

def pack():
    target=ROOT/('results_Bonsai27B.zip')
    with zipfile.ZipFile(target.with_suffix('.tmp'),'w',zipfile.ZIP_DEFLATED) as z:
        for p in RESULTS.rglob('*'):
            if p.suffix in ('.html','.json'):z.write(p,p.relative_to(ROOT))
    target.with_suffix('.tmp').replace(target)
    print(target)
API = 'http://127.0.0.1:1234'
EXPECTED = 'ternary-bonsai-2.5-27b'
LEGACY = 'prism'

def loaded():
    try:
        models = get(API + '/api/v1/models')['models']
    except Exception as exc:
        raise RuntimeError(f'Проверьте Local Server в LM Studio на {API} и доступ без токена. {exc}') from exc
    active = [(m, inst) for m in models if m.get('type') != 'embedding'
              for inst in m.get('loaded_instances', [])]
    matches = [(m, inst) for m, inst in active
               if m['key'].lower().split('/')[-1].startswith(EXPECTED)]
    if len(matches) != 1:
        raise RuntimeError(f"Загрузите один экземпляр {EXPECTED} в LM Studio. Активны: {[i['id'] for _,i in active]}")
    m, inst = matches[0]
    info = {k:m.get(k) for k in ('key','format','quantization','size_bytes','params_string')}
    info.update(instance=inst['id'], config=inst.get('config') or {}, api=API)
    ctx = info['config'].get('context_length',0)
    print(f"LM Studio: {inst['id']} | {m['key']} | context {ctx}", flush=True)
    return info

def lm_studio(mode):
    jobs = {'50':'benchmark', '23':'patent23', '231':'patent231', '232':'patent232'}
    keys = {'all':['50','23','232'], 'pair':['23','232']}.get(mode,[mode])
    if mode=='smoke':
        keys=['50','23']
    info = loaded()
    if mode == 'check':
        print('Проверено подключение. Для описаний нужно от 4096, для патентов рекомендуем 16384.')
        return
    fingerprint = hashlib.sha256(json.dumps(info,sort_keys=True).encode()).hexdigest()
    import transport
    strategy=transport.probe(API,info['instance'])
    os.environ['DIPLOM_LMS_MODE']=strategy
    fingerprint=hashlib.sha256((strategy+fingerprint).encode()).hexdigest()
    for key in keys:
        if loaded() != info:
            raise RuntimeError('Модель или настройки изменились между этапами.')
        ctx = info['config'].get('context_length') or 0
        if ctx < (4096 if key=='50' else 8192):
            raise RuntimeError('Малый контекст. Для описаний установите 4096, для патентов 16384 в LM Studio.')
        if key!='50' and ctx < 16384:
            print('Контекст меньше 16384. Возможны ошибки на длинных запросах.')
        prefix='smoke_' if mode=='smoke' else ''
        folder = RESULTS / f"{prefix}r06_lms_{EXPECTED.replace('.','_')}_{key}_{fingerprint[:10]}"
        folder.mkdir(exist_ok=True)
        b.save(folder/'model_identity.json', dict(info,strategy=strategy))
        cmd = [sys.executable,'-B',ROOT/(jobs[key]+'.py'),'--backend','llama',
               '--api',API,'--model',info['instance'],'--run',folder.name]
        cmd += ['--context',str(ctx)] if key=='50' else ['--identity',fingerprint]
        print('Отчёт:',folder/'report.html',flush=True)
        expected = 50 if key=='50' else 69
        if mode=='smoke':
            expected=5 if key=='50' else 3
            cmd+=['--limit',str(expected)]
        run(cmd)
        summary = json.loads((folder/'summary.json').read_text(encoding='utf8'))
        if summary['errors'] or summary['processed'] != expected or summary['total'] != expected:
            raise RuntimeError(f"Этап {key} не завершён без ошибок. Проверьте {folder/'report.html'}")
        print('OK',key,expected,flush=True)

def main():
    RESULTS.mkdir(exist_ok=True)
    mode=sys.argv[1]
    backend=(ROOT/'backend.txt').read_text(encoding='utf-8-sig').strip().lower()
    if mode=='smoke' and backend!='lmstudio':
        raise RuntimeError('00_SMOKE requires lmstudio')
    if mode=='check':
        if backend=='lmstudio':lm_studio(mode)
        else:print('Проверка доступна только в режиме lmstudio.')
        return
    if mode!='report' and backend=='lmstudio':
        lm_studio(mode)
    elif mode!='report':
        if backend!=LEGACY:raise ValueError('backend.txt: lmstudio / '+LEGACY)
        m=prepare()
        for key,patent in [('50',False),('23',True),('231','direct'),('232','filtered')]:
            if mode=='all' and key=='231':continue
            if mode=='pair':
                if key not in ('23','232'):continue
            elif mode not in ('all',key):continue
            print('Starting',key,flush=True)
            config=(ROOT/'gpu_layers.txt').read_text(encoding='utf-8-sig').strip()
            levels=[99,32,16,0] if config=='auto' else [int(config)]
            for ngl in levels:
                try:bonsai(patent,ngl);break
                except RuntimeError as err:
                    if not str(err).startswith(('Bonsai server exited','Bonsai startup timeout')) or ngl==levels[-1]:raise
                    print('Startup failed, reducing GPU layers',flush=True)

    if mode=='smoke':
        for f in RESULTS.glob('smoke_*/report.html'):
            webbrowser.open(f.as_uri())
        print('SMOKE OK: 5 + 3. Проверьте два отчёта. Полный тест запускается отдельно.')
        return
    compare()
    import patent23
    patent23.compare_runs()
    print('Finished',flush=True)
if __name__=='__main__':
    try:main()
    finally:
        if sys.argv[1]!='check' and RESULTS.exists() and any(RESULTS.glob('*/summary.json')):pack()
