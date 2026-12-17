import unittest,tempfile,json,time
from pathlib import Path
from unittest.mock import patch
import app,batch08,metrics
class Check08(unittest.TestCase):
 def test_ranges(self):
  for s,key,values in [('Рабочее давление от 20 кПа до 2 МПа','pressure',[20000,2000000]),('Рабочая частота 1–3 МГц','frequency',[1e6,3e6]),('Рабочая влажность 10–90 %','humidity',[10,90]),('Напряжение питания 5–12 В','voltage',[5,12])]:
   self.assertEqual(metrics.facts(s)[key],[values])
  self.assertFalse(metrics.facts('Рабочая влажность 10–150 %'))
  self.assertFalse(metrics.facts('Частота 2–5 Гц'))
 def test_score(self):
  w=dict(key='A',role='Основной',facts_verified=True,reviewed=True,facts={'pressure':[[3,5]]})
  a=metrics.ranking([dict(pid='T',items=[w],year=None,classes=[],backend='lmstudio',state='done')],True,6,'pressure',[1,1,1,1,3])['effects'][0]
  self.assertAlmostEqual(a['partial'],.25);self.assertIsNone(a['full'])
 def test_stream(self):
  with tempfile.TemporaryDirectory() as d,patch.object(app.bridge22,'run',return_value=None) as call:
   path=Path(d)/'data.jsonl';out=Path(d)/'out'
   path.write_text(''.join(json.dumps(dict(patent_id=i,description='a'*32))+'\n' for i in [1,2,2,3]),'utf8')
   self.assertEqual(batch08.run(path,out,'preview','',2)['done'],2)
   (out/'STOP').touch();self.assertEqual(batch08.run(path,out,'preview','',3)['remaining'],3)
   (out/'STOP').unlink();self.assertEqual(batch08.run(path,out,'preview','',3)['skipped'],2);self.assertEqual(call.call_count,3)
 def test_resume(self):
  with tempfile.TemporaryDirectory() as d,patch.object(app,'DATA',Path(d)),patch.object(app,'queue',{}),patch.object(app.bridge22,'run',return_value=None) as call:
   for i,state in enumerate(['done','error','stopped']):
    r=app.prepare({'patent_id':str(i),'text':'a'*25},'preview','','b');r['state']=state;app.queue[str(i)]=r
   app.resume('b')
   for _ in range(100):
    if not app.active:break
    time.sleep(.02)
   self.assertEqual(call.call_count,2);self.assertTrue(all(x['state']=='done' for x in app.queue.values()))
