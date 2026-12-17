"""Run from training checkout only. Requires pymorphy3 and Russian dictionaries."""
from pathlib import Path
import json,re,hashlib,shutil,pymorphy3
root=Path(__file__).resolve().parent
src=root.parent/'data'
out=root/'data'
out.mkdir(exist_ok=True)
def read(p): return [json.loads(x) for x in p.read_text('utf-8-sig').splitlines()]
def write(name,items): (out/name).write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in items),'utf8',newline='\n')
m=pymorphy3.MorphAnalyzer()
trans=str.maketrans('ABCEHKMOPTXYaceopxy','АВСЕНКМОРТХУасеорху')
def replace(match):
    w=match[0]
    if len(w)<3 or not re.search('[а-яёА-ЯЁ]',w) or not re.search('[a-zA-Z]',w):return w
    fixed=w.translate(trans)
    return fixed if re.fullmatch('[А-Яа-яЁё]+',fixed) and m.word_is_known(fixed) else w
def fix(t):
    t=re.sub('[а-яёА-ЯЁa-zA-Z]+',replace,t)
    t=t.replace('Плотностьэлектрического','Плотность электрического').replace('нормальногодавления','нормального давления')
    return re.sub(r'[ \t\u00a0]+',' ',t).strip()
train=read(src/'train.jsonl')
chat=read(src/'train_chat.jsonl')
assert len(train)==len(chat)==1050
edits=[];flags=[]
for row,c in zip(train,chat):
    ms=c['messages']
    assert ms[1]['content'].endswith(row['text']) and json.loads(ms[2]['content'])==row['gold']
    for obj,k in [(row,'text')]+[(row['gold'],k) for k in row['gold']]:
        old=obj[k]; new=fix(old)
        assert new and re.findall(r'\d+',old)==re.findall(r'\d+',new)
        if old!=new: edits.append(dict(idfe=row['idfe'],field=k,before=old,after=new))
        obj[k]=new
        words=[w for w in re.findall('[а-яёА-ЯЁa-zA-Z]+',new) if re.search('[а-яёА-ЯЁ]',w) and re.search('[a-zA-Z]',w)]
        if words:flags.append(dict(idfe=row['idfe'],field=k,review=words))
    ms[1]['content']='Описание физического эффекта:\n'+row['text']
    ms[2]['content']=json.dumps(row['gold'],ensure_ascii=False)
allrows=train+read(src/'validation.jsonl')+read(src/'test.jsonl')
assert len(allrows)==1198==len(set(x['idfe'] for x in allrows))
assert len(set(' '.join(fix(x['text']).lower().split()) for x in allrows))==1198
write('train.jsonl',train);write('train_chat.jsonl',chat)
write('changes.jsonl',edits);write('review.jsonl',flags)
for n in ('validation.jsonl','validation_chat.jsonl','test.jsonl'):shutil.copyfile(src/n,out/n)
report=dict(train=len(train),validation=98,test=50,changed_rows=len(set(x['idfe'] for x in edits)),changed_fields=len(edits),review_rows=len(set(x['idfe'] for x in flags)),sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.glob('*.jsonl')})
(out/'audit.json').write_text(json.dumps(report,indent=2),'utf8')
print(str(report)[:142])
