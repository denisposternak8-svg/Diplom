import json, tempfile, time, unittest, threading
from urllib.request import urlopen,Request
from unittest.mock import patch
from pathlib import Path
import server,bridge22 as b

TEXT='При увеличении частоты тока в проводнике возникает скин-эффект.'
SOURCE={'field':'описание','sentences':{'1':TEXT},'paragraphs':{'1':[1]}}
CAT=json.loads((b.HERE/'rag22/catalog.json').read_text('utf8'))
ONE=(SOURCE,{'FE00001':CAT['cards']['FE00001']},{'FE00001':'1'})
ITEM={'pick':1,'sentences':[1],'quote':'скин-эффект'}
def response(items,reason='stop'):
    return {'done':True,'done_reason':reason,'message':{'content':json.dumps({'findings':items})}}

class RagTests(unittest.TestCase):
    def test_links(self):
        self.assertEqual(len(CAT['cards']),1496)
        self.assertEqual(len(CAT['links']),1199)
        self.assertEqual(set(CAT['links'].values()),set(server.CARDMAP))
        self.assertNotIn('record_key',json.dumps(CAT))
    def test_retry_and_duplicates(self):
        result=dict(text=TEXT,field='description',backend='ollama',model='sample')
        with patch.object(b,'models',return_value=['sample']),patch.object(b,'prepare',return_value=ONE),patch.object(b,'call',side_effect=[response([],'length'),response([ITEM,ITEM,dict(ITEM,pick=7)])]):
            b.run(result,server.CARDMAP,lambda x:None)
        self.assertEqual([x['request']['options']['num_predict'] for x in result['attempts']],[1800,3000])
        self.assertEqual([x['proposed_id'] for x in result['results']],['FE00001',None])
        self.assertIn(result['results'][0]['witnesses'][0]['quote'],TEXT)
    def test_unsupported(self):
        s=dict(SOURCE,sentences={'1':'Конструкция содержит корпус и крышку из металла.'})
        r=dict(text=s['sentences']['1'],field='description',backend='lmstudio',model='test')
        choice=dict(finish_reason='stop',message=response([ITEM])['message'])
        with patch.object(b,'models',return_value=['test']),patch.object(b,'prepare',return_value=(s,*ONE[1:])),patch.object(b,'call',return_value={'choices':[choice]}):
            b.run(r,server.CARDMAP,lambda x:None)
        self.assertIsNone(r['results'][0]['proposed_id'])
        self.assertEqual(len(r['attempts']),1)
    def test_preview_http(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(server,'RAG_DIR',Path(tmp)),patch.object(b,'prepare',return_value=ONE),patch.object(b,'call',side_effect=AssertionError),server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler) as http:
            threading.Thread(target=http.serve_forever,daemon=True).start()
            url=f'http://127.0.0.1:{http.server_port}'
            try:
                payload=json.dumps(dict(text=TEXT,field='description',backend='preview')).encode()
                req=Request(url+'/api/v22',data=payload,headers={'Content-Type':'application/json'})
                with urlopen(req) as f:job=json.load(f)['job']
                for _ in range(100):
                    with urlopen(url+'/api/job?id='+job) as f:row=json.load(f)
                    if row['status'] in ['done','error']:break
                    time.sleep(.02)
                self.assertEqual(row['status'],'done')
                with urlopen(url+'/api/v22/latest') as f:self.assertEqual(json.load(f)['text'],TEXT)
                self.assertTrue((Path(tmp)/(job+'.json')).exists())
            finally:http.shutdown()
