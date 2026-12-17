"""Read-only crosswalk and JSON exchange. Never infer SQLite keys by FE numbering."""
import sqlite3,json,re,collections,sys,urllib.request
from pathlib import Path
base=Path(__file__).resolve().parents[1]
src=base/'Единая база/Единый справочник ФЭ_v05.sqlite'
catalog=json.loads((base.parent/'НАРАБОТКИ/Демо модуля ФЭ_v06/rag22/catalog.json').read_text('utf8'))
def norm(t):return ' '.join(t.lower().replace('ё','е').split())
db=sqlite3.connect(src.resolve().as_uri()+'?mode=ro',uri=True)
index=collections.defaultdict(list)
for key,name in db.execute('select effect_id,name from effects'):index[norm(name)].append(key)
db.close()
def card(k):
 c=catalog['cards'][k];ids=index[norm(c['name'])]
 return dict(code=k,idfe=catalog['links'].get(k),name=c['name'],sqlite_candidates=ids,match='name_only' if ids else 'unmapped',confirmed=False)
records={k:card(k) for k in catalog['cards']}
payload=dict(schema='FE-exchange-08',catalog=records,source=src.name)
if '--verified' in sys.argv:
 data=json.load(urllib.request.urlopen('http://127.0.0.1:8098/api/overview?scope=own&verified=1',timeout=30))
 payload['stats']=data['stats']
 payload['witnesses']=[]
 seen=set()
 for r in data['rows']:
  if r['state']!='done' or r['backend']=='preview' or r['pid'] in seen:continue
  seen.add(r['pid'])
  for w in r['items']:
   if w['reviewed'] and w['role']=='Основной':
    payload['witnesses'].append(dict(patent=r['pid'],field=r['field'],code=w['key'],sentence=w['sentence'],facts=w['facts'] if w['facts_verified'] else {},additional=w['additional']))
out=base/'Единая база'/('Обмен_Климов_проверенные_v08.json' if '--verified' in sys.argv else 'Обмен_Климов_кандидаты_v08.json')
out.write_text(json.dumps(payload,ensure_ascii=False,indent=2),'utf8')
print(len(records),sum(bool(x['sqlite_candidates']) for x in records.values()))
