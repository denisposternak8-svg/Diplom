"""Streaming corpus preparation. Run from v08. Never loads the entire CSV."""
from pathlib import Path
import argparse,csv,hashlib,json,re,heapq
def records(path):
    csv.field_size_limit(32000000)
    with path.open(encoding='utf-8-sig',newline='') as f:
        for x in csv.DictReader(f):
            text=(x.get('description') or '').strip()
            pid=x['patent_id'].strip().upper()
            if pid and 20<=len(text)<=200000:
                dates=re.findall(r'\b\d{4}-\d\d-\d\d\b',x.get('publications',''))
                yield dict(patent_id=pid,title=x.get('title',''),year=max(dates)[:4] if dates else None,classifications=x.get('classifications',''),description=text)
def select(path,out,exclude):
    pool=[];titles=set();ids=set();total=0
    for row in records(path):
        pid=row['patent_id'];title=re.sub(r'\W','',row['title'].lower())
        if pid in exclude or pid in ids or not title or title in titles:continue
        titles.add(title);ids.add(pid);total+=1
        score=-int(hashlib.sha256(('holdout08:'+pid).encode()).hexdigest(),16)
        heapq.heappush(pool,(score,pid,row))
        if len(pool)>100:heapq.heappop(pool)
    assert len(pool)==100
    with out.open('x',encoding='utf8') as f:
        for _,pid,row in sorted(pool,reverse=True):f.write(json.dumps(row,ensure_ascii=False)+'\n')
    print(total,len(pool),out.stat().st_size)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('csv',type=Path);a.add_argument('out',type=Path);a.add_argument('exclude',type=Path)
    opt=a.parse_args();select(opt.csv,opt.out,set(opt.exclude.read_text('utf-8-sig').splitlines()))
