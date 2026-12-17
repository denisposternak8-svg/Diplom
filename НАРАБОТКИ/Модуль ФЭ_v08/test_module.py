import tempfile,unittest,threading
from unittest.mock import patch
from pathlib import Path
import app
from metrics import ranking,role,facts

def sample(pid='D1',year=2020):
    return dict(pid=pid,year=year,classes=['H01'],backend='ollama',state='done',items=[dict(key='FE00001',role='Основной',facts_verified=True,reviewed=True,facts={'built':True,'test':True,'temp':[[-10,40]]})])
class ScoreTests(unittest.TestCase):
    def test_duplicates(self):
        r=sample();r['items']*=3
        v=ranking([r,sample(),dict(sample('D2'),items=[])])
        self.assertEqual(v['total'],2)
        self.assertEqual(v['effects'][0]['scores'][:3],[.5,None,1])
        self.assertIsNone(v['effects'][0]['full'])
    def test_full(self):
        first=dict(sample('D2',2019),items=[],classes=['H02'])
        out=ranking([first,sample()],target=-10)['effects'][0]
        self.assertEqual(out['scores'],[.5,1,.5,1,1])
        self.assertAlmostEqual(out['full'],.8)
        self.assertEqual(ranking([sample()],target=41)['effects'][0]['scores'][4],0)
    def test_missing(self):
        a=sample();a['items'][0]['facts_verified']=False
        b=dict(sample('D2',None),classes=[],items=[])
        self.assertEqual(ranking([a,b],target=10)['effects'][0]['scores'],[.5,None,None,None,None])
        self.assertEqual(ranking([])['effects'],[])
    def test_exclude(self):
        self.assertFalse(ranking([dict(sample(),backend='preview'),dict(sample(),state='error')])['total'])
        self.assertFalse(ranking([dict(sample(),items=[]),sample()])['effects'])
        a=sample();a['items'][0]['reviewed']=False
        self.assertFalse(ranking([a],True)['effects'])
        for label in app.ROLES[1:]:
            a['items'][0]['role']=label
            self.assertFalse(ranking([a])['effects'])
    def test_context(self):
        self.assertEqual(role('В прототипе используется эффект.','неясно','description'),'Аналог')
        self.assertEqual(role('За счёт паразитного эффекта','неясно','description'),'Нежелательный')
        self.assertEqual(role('Способ основан на эффекте.','неясно','description'),'Основной')
        self.assertEqual(facts('Рабочая температура от −20 до +40 °С.'),{'temp':[[-20,40]]})
        self.assertFalse(facts('Может быть изготовлен образец.'))
        self.assertFalse(facts('Нагрев от 10 до 45 °C.'))
        self.assertTrue(facts('Изготовлен опытный образец, проведены испытания.')['built'])
class RunTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        for k,v in [('DATA',Path(tmp.name)),('queue',{}),('stop',threading.Event())]:
            p=patch.object(app,k,v);p.start();self.addCleanup(p.stop)
    def test_inputs(self):
        self.assertEqual(len(app.cards),1496)
        self.assertEqual(set(app.details),set(app.cards))
        for pid in app.samples:
            d=app.prepare(dict(sample=pid),'preview','','x')
            self.assertEqual(pid,d['patent_id'])
        self.assertEqual(app.prepare(dict(sample='RU2191942C2'),'preview','','x')['year'],2002)
        self.assertEqual(app.classes('H01L, H01F, G02B'),['G02','H01'])
        with self.assertRaises(ValueError):app.enqueue(dict(backend='preview',docs=[dict(sample='RU2191942C2')]*2))
    def test_review(self):
        x=app.overview('archive',False,None)
        self.assertEqual(x['stats']['total'],69)
        self.assertEqual(sum(len(r['items']) for r in x['rows']),300)
        r=next(r for r in x['rows'] if r['items']);w=r['items'][0]
        b=dict(id=r['id'],ref=w['ref'],role='Основной')
        app.review(b)
        self.assertTrue(app.overview('archive',True,None)['stats']['effects'])
        app.review(dict(b,reset=True))
        self.assertFalse(app.overview('archive',True,None)['stats']['effects'])
    def test_queue(self):
        ids=['1','2','3']
        for k in ids:app.queue[k]=app.prepare(dict(patent_id=k,text='Текст патента для проверки.'),'preview','','x')
        def fake(r,*args):
            if r['patent_id']=='1':raise ValueError('test')
            if r['patent_id']=='2':app.stop.set()
        with patch.object(app.bridge22,'run',fake):app.worker(ids)
        app.load()
        self.assertEqual([app.queue[i]['state'] for i in ids],['error','done','stopped'])
        self.assertFalse(app.overview('own',False,None)['stats']['total'])

class LinkTests(unittest.TestCase):
    def test_external_sentence(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(app,'DATA',Path(tmp)):
            id='aRU2451941C1'
            r=app.raw(id)
            x=app.summarize(id,r)['items'][0]
            args=dict(id=id,ref=x['ref'],role='Основной',additional=[0])
            self.assertTrue(app.supporting(r['text'])[0]['facts']['built'])
            app.review(args)
            self.assertEqual(app.overview('archive',True,None)['stats']['effects'][0]['scores'][3],.5)
            with self.assertRaises(ValueError):app.review(dict(args,additional=[10000]))
            app.review(dict(args,role='Аналог'))
            self.assertFalse(app.overview('archive',True,None)['stats']['effects'])
