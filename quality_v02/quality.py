import json,re,csv,sys,collections,functools
from pathlib import Path
import pymorphy3
base=Path(__file__).parent
src=base.parent/'check_bonsai25_v01/data'
def lines(name):return [json.loads(x) for x in (src/(name+'.jsonl')).read_text('utf-8-sig').splitlines()]
m=pymorphy3.MorphAnalyzer()
@functools.lru_cache(None)
def lemma(w):return m.parse(w)[0].normal_form
def tokens(s):return {lemma(w) for w in re.findall('[а-яёa-z]{3,}',s.lower().replace('ё','е')) if w not in ('или','для','при','это','как','что','без','его','под')}
def clean(s):return re.sub(r'\W','',s.lower().replace('ё','е'))
def write(name,items):
 (base/(name+'.jsonl')).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in items),'utf8')
def build():
 table=dict(zip('oт дo нa дp Пa Hа oб Bт Hанокристаллический иx пo нe cм Cм Hернста Oм Hе тo жe Tл'.split(),'от до на др Па На об Вт Нанокристаллический их по не см См Нернста Ом Не то же Тл'.split()))
 tr=lines('train');chat=lines('train_chat');flags=lines('review')
 assert len(tr)==len(chat)==1050
 marked={(r['idfe'],r['field']):set(r['review']) for r in flags}
 def fix(t,k,s):return re.sub(r'\w+',lambda a:table.get(a[0],a[0]) if a[0] in marked.get((t,k),set()) else a[0],s)
 report=[];changed=set();pending=set();low=set()
 for r,c in zip(tr,chat):
  t=r['idfe'];before=r['text'];a=c['messages']
  assert a[1]['content'].endswith(before) and json.loads(a[2]['content'])==r['gold']
  r['text']=fix(t,'text',before);a[1]['content']=a[1]['content'][:-len(before)]+r['text']
  for k,v in {'text':before,**r['gold']}.items():
   new=fix(t,k,v)
   if k!='text':r['gold'][k]=new
   if new!=v:changed.add(t)
   words=tokens(new);common=words&tokens(r['text'])
   rest=sorted(marked.get((t,k),set())&set(re.findall(r'\w+',new)))
   if rest:pending.add(t)
   if k in ('input_params','object','output_params') and (not common or not v.strip()):low.add(t)
   report.append([t,k,v,new,' '.join(rest),len(common),len(words),' '.join(sorted(words-common)),r['text']])
  a[2]['content']=json.dumps(r['gold'],ensure_ascii=False)
 sets=[tr,lines('validation'),lines('test')]
 for field in ('text','idfe'):
  groups=[{clean(x[field]) for x in rows} for rows in sets]
  assert not any(a&b for i,a in enumerate(groups) for b in groups[i+1:]),field
 write('train',tr);write('train_chat',chat)
 with (base/'audit.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f,delimiter=';');w.writerow(['IDFE','Поле','До','После','Проверить OCR','Общие слова','Всего слов','Вне описания','Описание']);w.writerows(report)
 stats=dict(splits=list(map(len,sets)),flags=len(flags),marked=len(set(t for t,k in marked)),corrected=len(changed),unresolved=len(pending),weak_overlap=len(low),train_unique=len({clean(x['text']) for x in tr}))
 (base/'summary.json').write_text(json.dumps(stats,indent=2),'utf8');print(stats)
def compare(dirs):
 gold={str(x['idfe']):x for x in lines('test')}
 rows=[];stats=[]
 for arg in dirs:
  d=Path(arg);by={}
  for p in d.rglob('*.json'):
   r=json.loads(p.read_text('utf-8-sig'))
   if isinstance(r,dict) and 'idfe' in r and 'gold' in r:
    k=str(r['idfe'])
    if k not in gold or k in by or r['gold']!=gold[k]['gold'] or r.get('text')!=gold[k]['text']:raise ValueError('Несопоставимый пример '+k)
    by[k]=r
  if set(by)!=set(gold):raise ValueError('Требуются те же 50 примеров. Найдено '+str(len(by)))
  sums=collections.defaultdict(float)
  for t,r in by.items():
   for k,v in r['gold'].items():
    ans=(r.get('prediction') or {}).get(k,'') or ''
    a,b=tokens(v),tokens(ans)
    score=2*len(a&b)/(len(a)+len(b)) if a or b else float(v==ans and 'prediction' in r)
    sums[k]+=score
    notes=[]
    if not r.get('prediction'):notes.append('нет ответа')
    if set(re.findall(r'\d+(?:[.,]\d+)?',ans))-set(re.findall(r'\d+(?:[.,]\d+)?',v+' '+r['text'])):notes.append('проверить числа')
    for x,y in [('увелич','уменьш'),('повыш','пониж'),('нагрев','охлажд')]:
     if any(i in v.lower() and j in ans.lower() for i,j in [(x,y),(y,x)]):notes.append('проверить направление')
    rows.append([d.name,t,k,v,ans,round(score,4),', '.join(notes),r['text']])
  stats.append(dict(run=d.name,valid=sum(bool(r.get('prediction')) for r in by.values()),seconds=sum(r['seconds'] for r in by.values()),**{k:round(v/50,4) for k,v in sums.items()}))
 with open('comparison.csv','w',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f,delimiter=';');w.writerow(['Прогон','IDFE','Поле','Эталон','Ответ','F1','Сигнал','Текст']);w.writerows(rows)
 Path('comparison.json').write_text(json.dumps(stats,indent=2),'utf8');print(stats)
if __name__=='__main__':compare(sys.argv[1:]) if sys.argv[1:] else build()
