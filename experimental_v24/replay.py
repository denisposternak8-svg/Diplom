"""Offline diagnostic only. Never pass gold labels to retrieval."""
import sys,json,collections
from pathlib import Path
import run24 as run
depot=run.ROOT.parent/'Bonsai_27B'
sys.path.insert(0,str(depot))
import retrieval24 as fe
def replay(archive):
    cards=run.read(depot/'data/catalog.json')['effects']
    plan=run.read(depot/'data/v20.json')
    gold=run.answers(cards,plan)
    index=fe.Index(run.public_cards(cards))
    out=[]
    for row in plan:
        pid=row['patent']
        d=run.read(archive/(pid+'.json'))
        payload,chosen,cov=index.prepare(row['full_text'])
        # v22 sentence numbers may not represent neighbours. Separate them explicitly.
        chunk=d['chunks'][0]
        ss=json.loads(chunk['request']['messages'][-1]['content'])['sentences']
        items=json.loads(chunk.get('retry',chunk)['raw']['message']['content'])['findings']
        inp={'sentences':{str(int(k)*2):v for k,v in ss.items()}}
        items=[dict(i,role='неясно',effect='',sentences=[2*int(v) for v in i['sentences']]) for i in items]
        accepted,rejected=index.review(items,inp,d['candidate_ids'],{})
        ids={x['id'] for x in accepted}
        out.append(dict(patent=pid,gold=sorted(gold[pid]),retrieved=sorted(set(chosen)&set(gold[pid])),matched=sorted(ids&set(gold[pid])),accepted=sorted(ids),rejected=rejected))
    print({k:sum(len(r[k]) for r in out) for k in ['gold','retrieved','matched','accepted']})
    return out
if __name__=='__main__':
    Path(sys.argv[2]).write_text(json.dumps(replay(Path(sys.argv[1])),ensure_ascii=False),'utf8')
