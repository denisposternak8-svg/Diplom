"""Single-machine patent review. Bind only to loopback."""
import sys,os,time,json,re,threading,uuid,hashlib,copy,math
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlparse,parse_qs
from metrics import supporting,CRITERIA,ROLES,annotate,classes,ranking
HERE=Path(__file__).resolve().parent
BASE=HERE.parent
OLD=BASE/'Демо модуля ФЭ_v06'
sys.path.insert(0,str(OLD))
import bridge22
from thesaurus import get_thesaurus

DATA=Path(os.environ.get('FE_V08_DATA',BASE.parent/'БД/Модуль ФЭ_v08'))
def read(path):return json.loads(path.read_text('utf-8-sig'))
def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.'+uuid.uuid4().hex+'.tmp')
    with tmp.open('w',encoding='utf8') as f:
        json.dump(data,f,ensure_ascii=False,allow_nan=False)
        f.flush();os.fsync(f.fileno())
    for i in range(5):
        try:os.replace(tmp,path);return
        except PermissionError:time.sleep(.12*(i+1))
    raise PermissionError('Файл занят. Копия сохранена в '+str(tmp))
catalog=read(OLD/'rag22/catalog.json')
cards=catalog['cards']
details=read(HERE/'details.json')
legacy={c['IDFE']:c for c in read(BASE/'Локальный ИИ/Тест Bonsai 2/cards.json')}
samples={r['patent_id']:r['title'] for r in read(BASE/'Контрольный тест ФЭ/Кандидаты_50_v01/Реестр кандидатов.json')}
archive={'a'+r['patent_id']:dict(r,backend='archive',state='done',batch='v22 · Qwen',date='Архив v22',year=None,classes=[]) for r in read(HERE/'archive.json')}
guard=threading.RLock()
queue={}
active=None
stop=threading.Event()
def load():
    global queue
    queue={}
    for path in sorted(DATA.glob('runs/*.json')):
        r=read(path)
        if r['state'] in ('waiting','running'):
            r.update(state='stopped',stage='Обработка прервана, доступен повтор')
            save(path,r)
        queue[path.stem]=r
def persist(id):save(DATA/'runs'/(id+'.json'),queue[id])
def raw(id):
    if id in archive:return archive[id]
    if id not in queue:raise ValueError('Запуск не найден')
    return queue[id]
def summary(id,r):
    return dict(id=id,pid=r['patent_id'],title=r.get('title',''),model=r.get('model',''),backend=r['backend'],field=r['field'],
                year=r.get('year'),classes=r.get('classes',[]),date=r['date'],seconds=r.get('seconds'),stage=r.get('stage',''),
                error=r.get('error'),state=r['state'],batch=r['batch'],items=r.get('items',[]),started=r.get('started'))
def summarize(id,r):
    x=summary(id,r)
    if r['state']=='done' and r['backend']!='preview':
        if 'items' not in r:r['items']=annotate(r,cards)
        reviews=read(DATA/'reviews'/(id+'.json')) if (DATA/'reviews'/(id+'.json')).exists() else {}
        x['items']=[dict(w,role=reviews.get(w['ref'],{}).get('role',w['auto']),reviewed=w['ref'] in reviews,
                         facts_verified=reviews.get(w['ref'],{}).get('facts_verified',False)) for w in r['items']]
        for w in x['items']:
            extra=reviews.get(w['ref'],{}).get('extra',[])
            w['extra_facts']=[f['facts'] for f in extra]
            w['additional']=[f['text'] for f in extra]
    return x
def overview(scope,verified,target,**options):
    with guard:
        rows=[summarize(k,r) for k,r in (archive.items() if scope=='archive' else reversed(list(queue.items())))]
        return dict(rows=rows,stats=ranking(rows,verified,target,**options),active=active,stop=stop.is_set(),path=str(DATA))
def prepare(doc,backend,model,batch):
    field=doc.get('field','description')
    if field not in bridge22.FIELDS:raise ValueError('Неизвестный раздел')
    year=doc.get('year')
    if doc.get('sample'):
        pid=doc['sample']
        if pid not in samples:raise ValueError('Неизвестный патент')
        p=read(BASE/'Комплект для ПК руководителя_v01/data/patents'/(pid+'.json'))
        if p['patent_id']!=pid:raise ValueError('Неверный номер документа')
        text=p.get(field,'')
        dates=re.findall(r'\b\d{4}-\d\d-\d\d\b',p.get('publications') or '')
        year=max(dates)[:4] if dates else None
        title=samples[pid];codes=p.get('classifications') or ''
    else:
        text=doc.get('text') or doc.get(field,'')
        pid=str(doc.get('patent_id') or '').strip().upper()
        title=str(doc.get('title',''))[:300];codes=str(doc.get('classifications') or doc.get('ipc') or '')
    if not isinstance(text,str) or not 20<=len(text.strip())<=200000:raise ValueError(f'{pid} · требуется от 20 до 200 000 символов в выбранном разделе')
    if not pid:pid='TXT-'+hashlib.sha256(text.encode()).hexdigest()[:12].upper()
    pid=re.sub(r'\s+','',pid)
    if len(pid)>100:raise ValueError('Слишком длинный номер документа')
    if year and (not str(year).isdigit() or not 1800<=int(year)<=int(time.strftime('%Y'))):raise ValueError('Уточните год публикации '+pid)
    return dict(patent_id=pid,text=text,field=field,year=int(year) if year else None,classes=classes(codes),title=title,
                backend=backend,model=model,batch=batch,state='waiting',date=time.strftime('%d.%m.%Y %H:%M'),results=[],pipeline='v08-rag22')
def worker(ids):
    global active
    try:
        for id in ids:
            with guard:
                r=queue[id]
                if stop.is_set():
                    r.update(state='stopped',stage='Снято с очереди');persist(id);continue
                r.update(state='running',started=time.time(),stage='Подготовка')
            t=time.monotonic()
            work=r.copy()
            try:
                bridge22.run(work,legacy,lambda stage:r.update(stage=stage))
                work['items']=annotate(work,cards)
                work.update(state='done',stage='Готово')
            except Exception as e:work.update(state='error',error=str(e),stage='Ошибка')
            with guard:
                work['seconds']=round(time.monotonic()-t,2)
                queue[id]=work
                try:persist(id)
                except OSError as err:work.update(state='error',error=str(err));stop.set()
    finally:
        with guard:
            for id in ids:
                if queue[id]['state'] in ('waiting','running'):queue[id]['state']='stopped'
            active=None
def enqueue(b):
    global active
    backend=b['backend'];model=b.get('model','') if backend!='preview' else ''
    if backend not in [*bridge22.BACKENDS,'preview'] or (backend!='preview' and not model):raise ValueError('Выберите модель или поиск E5')
    docs=b['docs']
    if not 1<=len(docs)<=100:raise ValueError('За один запуск можно обработать от 1 до 100 документов')
    batch=time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:5]
    jobs=[prepare(d,backend,model,batch) for d in docs]
    if len({r['patent_id'] for r in jobs})<len(jobs):raise ValueError('Номера документов в очереди повторяются')
    with guard:
        if active:raise ValueError('Уже идёт обработка')
        ids=[f'{time.time_ns()}-{i:03d}' for i in range(len(jobs))]
        for id,row in zip(ids,jobs):save(DATA/'runs'/(id+'.json'),row)
        queue.update(zip(ids,jobs));active=batch;stop.clear()
        threading.Thread(target=worker,args=(ids,),daemon=True).start()
    return dict(batch=batch,ids=ids)
def resume(batch):
    global active
    with guard:
        if active:raise ValueError('Уже идёт обработка')
        ids=[k for k,r in queue.items() if r['batch']==batch and r['state'] in ('stopped','error')]
        if not ids:raise ValueError('Очередь уже завершена')
        for k in ids:
            r=queue[k]
            for field in ('error','started','seconds','items'):r.pop(field,None)
            r.update(state='waiting',stage='',results=[])
            persist(k)
        active=batch;stop.clear()
        threading.Thread(target=worker,args=(ids,),daemon=True).start()
        return dict(batch=batch,ids=ids)
def review(b):
    with guard:
        id=b['id'];r=raw(id)
        item=next((x for x in summarize(id,r)['items'] if x['ref']==b['ref']),None)
        if not item or b['role'] not in ROLES:raise ValueError('Проверьте цитату и роль')
        path=DATA/'reviews'/(id+'.json')
        rev=read(path) if path.exists() else {}
        if b.get('reset'):rev.pop(b['ref'],None)
        else:
            extra=[]
            if b['role']=='Основной':
                options=supporting(r['text'])
                for i in set(b.get('additional',[])):
                    if type(i)!=int or not 0<=i<len(options):raise ValueError('Нет такого свидетельства')
                    extra.append(options[i])
            rev[b['ref']]=dict(extra=extra,role=b['role'],facts_verified=bool(item['facts'] and b.get('facts_verified') and b['role']=='Основной'),date=time.strftime('%Y-%m-%d %H:%M'))
        save(path,rev)
    return dict(ok=True)
class Handler(BaseHTTPRequestHandler):
    def send(self,value,code=200,mime='application/json'):
        data=value if isinstance(value,bytes) else json.dumps(value,ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type',mime+'; charset=utf-8');self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data)
    def do_GET(self):
        try:
            u=urlparse(self.path);q=dict((k,v[0]) for k,v in parse_qs(u.query).items())
            files={'/':('index.html','text/html'),'/style.css':('style.css','text/css'),'/app.js':('app.js','text/javascript')}
            if u.path in files:
                name,mime=files[u.path];return self.send((HERE/name).read_bytes(),mime=mime)
            if u.path=='/api/health':return self.send(dict(version='v08',active=active))
            if u.path=='/api/init':
                return self.send(dict(cards={k:[v['name'],catalog['links'].get(k),v['catalog_status'],' '.join(v['aliases'])] for k,v in cards.items()},samples=samples,criteria=CRITERIA,roles=ROLES))
            if u.path in ('/api/overview','/api/xlsx','/api/docx'):
                t=float(q['target']) if 'target' in q else None
                param=q.get('param','temp')
                if t is not None and (not math.isfinite(t) or (param=='temp' and t< -273.15) or (param=='humidity' and not 0<=t<=100) or (param in ('pressure','frequency') and t<0)):raise ValueError('Проверьте значение К5')
                info=overview(q.get('scope'),q.get('verified')=='1',t,param=param,weights=list(map(float,q.get('weights','1,1,1,1,1').split(','))))
                if u.path=='/api/overview':return self.send(info)
                import subprocess
                fallback=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
                exe=os.environ.get('FE_EXPORT_PYTHON',str(fallback) if fallback.exists() else sys.executable)
                for x in info['stats']['effects']:x['name']=cards[x['key']]['name']
                info['scope']=q.get('scope','own')
                run=subprocess.run([exe,'-B',str(HERE/'export08.py'),u.path[5:]],input=json.dumps(info,ensure_ascii=False).encode(),capture_output=True,timeout=60)
                if run.returncode:raise ValueError('Ошибка экспорта. Проверьте python-docx и openpyxl. '+run.stderr.decode(errors='replace')[-250:])
                return self.send(run.stdout,mime='application/octet-stream')
            if u.path=='/api/run':
                with guard:
                    r=raw(q['id'])
                    return self.send({**r,**summarize(q['id'],r),'support':supporting(r['text'])})
            if u.path=='/api/card':return self.send({**cards[q['id']],**details[q['id']]})
            if u.path=='/api/models':return self.send(bridge22.models(q['backend']))
            if u.path=='/api/terms':
                th=get_thesaurus()
                return self.send([th.describe(m['id']) for m in th.match(q['q'][:200],15)])
            return self.send({'error':'Не найдено'},404)
        except Exception as e:self.send({'error':str(e)},400)
    def do_POST(self):
        try:
            port=self.server.server_port
            if self.headers.get('Origin') not in (None,f'http://127.0.0.1:{port}',f'http://localhost:{port}'):raise ValueError('Недопустимый источник')
            n=int(self.headers.get('Content-Length',0))
            if not 0<n<=25000000 or self.headers.get_content_type()!='application/json':raise ValueError('Нужен JSON до 25 МБ')
            b=json.loads(self.rfile.read(n))
            if self.path=='/api/resume':return self.send(resume(b['batch']))
            if self.path=='/api/start':return self.send(enqueue(b))
            if self.path=='/api/review':return self.send(review(b))
            if self.path=='/api/stop':
                with guard:
                    if active and active==b.get('batch'):stop.set()
                return self.send(dict(ok=True))
            self.send({'error':'Не найдено'},404)
        except Exception as e:self.send({'error':str(e)},400)
if __name__=='__main__':
    load()
    print('http://127.0.0.1:8098/',flush=True)
    ThreadingHTTPServer(('127.0.0.1',8098),Handler).serve_forever()
