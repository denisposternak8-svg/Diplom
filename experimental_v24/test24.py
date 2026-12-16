"""Offline regression checks on synthetic examples. No LM Studio or patent runs."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run24 as runner
sys.path.insert(0,str(runner.ROOT.parent/"Bonsai_27B"))
import retrieval24 as fe
import benchmark
import transport

class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cards = [dict(id="T"+str(i),name="Эффект примера "+str(i),
                          search_name="Эффект примера "+str(i),input="давление",
                          output="изменение температуры",object="кристалл") for i in range(40)]
        cls.idx = fe.Index(cls.cards)
        cls.text = "В предлагаемом устройстве наблюдается эффект примера 17. " + "Второе предложение."
        cls.payload,cls.ids,cls.cov = cls.idx.prepare(cls.text)
        cls.valid = dict(pick=cls.ids.index("T17")+1,effect="",sentences=[1],
                         quote="эффект примера 17",role="основной")

    def test_limit(self):
        self.assertTrue(8<=len(self.ids)<=32)
        self.assertEqual(self.ids[0],"T17")
        self.assertEqual(self.idx.prepare(self.text)[1],self.ids)

    def test_independent(self):
        ok,bad = self.idx.review([None,dict(self.valid,pick=99),self.valid,self.valid,
                                  dict(self.valid,quote="ложная цитата")],
                                 self.payload,self.ids,self.cov["zones"])
        self.assertEqual((len(ok),len(bad)),(1,4))
        self.assertEqual(ok[0]["role"],"основной")

    def test_long_and_repair(self):
        q = "Эффект примера 17 "+("имеет отличительные признаки "*12)
        item = dict(self.valid,quote=q,pick=99,effect="Эффект примера 17")
        res = self.idx.verify(item,dict(sentences={"1":q}),self.ids,{})
        self.assertEqual(res["id"],"T17")
        self.assertGreater(len(res["quote"]),280)

    def test_analogue(self):
        q="Известен прототип. Эффект примера 17."
        r=self.idx.verify(dict(self.valid,quote=q,sentences=[1,2]),
                          dict(sentences={"1":"Известен прототип.","2":"Эффект примера 17."}),self.ids,{})
        self.assertEqual(r["role"],"аналог")

    def test_mock_retry_and_report(self):
        def answer(reason):
            return {"choices":[{"finish_reason":reason,"message":{"content":json.dumps(
                {"findings":[self.valid,dict(self.valid,pick=1000)]})}}]}
        r=dict(attempts=[],seconds=1)
        with patch.object(transport,"send",side_effect=[answer("length"),answer("stop")]):
            runner.process(self.idx,self.text,"fake","native","offline",r)
        self.assertEqual(len(r["attempts"]),2)
        self.assertEqual(r["accepted_ids"],["T17"])
        with tempfile.TemporaryDirectory(dir=runner.ROOT.parent.parent) as tmp:
            stats=runner.report(Path(tmp),{"test":r},{"test":["T17"],"other":["T18"]},
                                {},benchmark.save)
            self.assertEqual(stats["recall_pct"],50)
            self.assertEqual(stats["all_requests"],2)

if __name__=="__main__":
    unittest.main()
