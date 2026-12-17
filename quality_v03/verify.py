"""Offline v03 validation. Standard library only."""
import json,re,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def check(ok,why):
 if not ok:raise ValueError(why)
def verify(folder=ROOT/'data'):
 audit=json.loads((folder/'audit.json').read_text('utf8'))
 def fetch(n):
  f=folder/(n+'.jsonl')
  check(hashlib.sha256(f.read_bytes()).hexdigest()==audit['sha256'][f.name],f.name)
  return [json.loads(s) for s in f.read_text('utf8').splitlines()]
 texts=set();ids=set();rows={}
 for n,size in [('train',1049),('validation',98),('test',50)]:
  records=fetch(n);rows[n]=records
  check(len(records)==size==audit[n],n)
  for r in records:
   k=r['idfe'];t=re.sub(r'\W','',r['text'].casefold().replace('ё','е'))
   check(k not in ids and t and t not in texts,'duplicate '+k)
   ids.add(k);texts.add(t)
   check(set(r['gold'])=={'name','input_params','object','output_params'},k)
   check(all(isinstance(x,str) and x.strip() for x in r['gold'].values()),k+' empty')
   if n=='train':
    check('-Н ' not in str(r) and '- Н ' not in str(r),'ocr '+k)
    for w in re.findall('[a-zA-Zа-яёА-ЯЁ]+',str(r)):
     check(not (re.search('[a-zA-Z]',w) and re.search('[а-яёА-ЯЁ]',w)),k+' mixed '+w)
  if n=='test':continue
  chats=fetch(n+'_chat')
  check(len(chats)==size,n+' chat')
  for r,a in zip(records,chats):
   msg=a['messages']
   check([x['role'] for x in msg]==['system','user','assistant'],n)
   check(msg[0]['content'] and msg[1]['content']=='Описание физического эффекта:\n'+r['text'] and json.loads(msg[2]['content'])==r['gold'],'chat '+r['idfe'])
 check('599' not in ids and '598' in ids,'merge')
 return rows
if __name__=='__main__':print('OK', {k:len(v) for k,v in verify().items()})
