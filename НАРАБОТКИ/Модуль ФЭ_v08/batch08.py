"""Streaming batch runner. Results are isolated from the interactive queue."""
import argparse,hashlib,time,json,os,sys,contextlib
from pathlib import Path
import app
from select_sample import records
def stream(p):
 if p.suffix.lower()=='.csv':yield from records(p);return
 with p.open(encoding='utf-8-sig') as f:
  for line in f:
   if line.strip():yield json.loads(line)
def digest(obj):return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
@contextlib.contextmanager
def lock(path):
 with path.open('a+b') as f:
  f.seek(0)
  if os.name=='nt':
   import msvcrt
   msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
  else:
   import fcntl
   fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
  yield
def run(path,out,backend,model,limit,check=False):
 if not 1<=limit<=200000:raise ValueError('Допустимо от 1 до 200000')
 if backend not in ('preview',*app.bridge22.BACKENDS) or (backend!='preview' and not model):raise ValueError('Укажите модель')
 out.mkdir(parents=True,exist_ok=True)
 with lock(out/'batch.lock'):
  signature=digest([backend,model,app.catalog,[(p.name,hashlib.sha256(p.read_bytes()).hexdigest()) for p in [Path(__file__),app.HERE/'metrics.py',app.OLD/'bridge22.py',app.OLD/'rag22/architecture22.py']]])
  stats=dict(total=0,done=0,skipped=0,errors=0,duplicates=0,checked=0);ids=set()
  for doc in stream(path):
   pid=str(doc.get('patent_id','')).upper().strip() or digest(doc)
   if pid in ids:stats['duplicates']+=1;continue
   ids.add(pid)
   if len(ids)>=limit:break
  stats['total']=len(ids);t=time.monotonic();failures=0
  for doc in stream(path):
   if not ids or (out/'STOP').exists():break
   pid=str(doc.get('patent_id','')).upper().strip() or digest(doc)
   if pid not in ids:continue
   ids.remove(pid);key=digest([signature,doc]);dest=out/key[:2]/(key+'.json')
   cached=dest.exists() and not check
   if cached:stats['skipped']+=1
   else:
    start=time.monotonic()
    try:
     r=app.prepare(doc,backend,model,'stream-'+signature[:12])
     if check:stats['checked']+=1
     else:
      app.bridge22.run(r,app.legacy,lambda _:None)
      r.update(state='done',items=app.annotate(r,app.cards),seconds=round(time.monotonic()-start,3))
      app.save(dest,r);stats['done']+=1;failures=0
    except Exception as e:
     stats['errors']+=1;failures+=1
     with (out/'errors.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(dict(pid=pid,error=str(e)),ensure_ascii=False)+'\n')
   n=stats['done']+stats['errors']+stats['checked']
   stats.update(remaining=len(ids),elapsed_s=round(time.monotonic()-t,2),eta_s=round((time.monotonic()-t)*len(ids)/n) if n else None)
   if len(ids)%100==0 or (not check and not cached):app.save(out/'progress.json',stats);print(stats,flush=True)
   if failures>=3 and not check:break
  stats.update(remaining=len(ids),finished=not ids and not stats['errors'],check_only=check)
  app.save(out/'progress.json',stats);return stats
if __name__=='__main__':
 p=argparse.ArgumentParser()
 p.add_argument('path',type=Path);p.add_argument('out',type=Path);p.add_argument('--backend',default='preview');p.add_argument('--model',default='');p.add_argument('--limit',type=int,default=10000);p.add_argument('--check',action='store_true')
 a=p.parse_args();result=run(a.path,a.out,a.backend,a.model,a.limit,a.check);print(result);sys.exit(0 if result['finished'] else 2)

