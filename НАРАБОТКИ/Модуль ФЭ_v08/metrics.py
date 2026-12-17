"""Предварительные правила v08. Единица учёта — один документ в выбранном наборе."""
import re
from collections import defaultdict, Counter

CRITERIA=['Патентная активность','Динамика патентования','Разнообразие применений','Наличие реализованных устройств','Доступность условий применимости']
ROLES=['Основной','Проверить','Аналог','Нежелательный','Упоминание','Исключить']
LABELS={'аналог':'Аналог','нежелательное':'Нежелательный'}
NEG=re.compile(r'нежелательн|паразитн|вредн|недостатк|устранени[ея] эффекта|подавлени[ея] эффекта',re.I)
OLD=re.compile(r'\b(?:известн\w*|прототип\w*|аналог(?:а|ом|ов|и)?)\b',re.I)
MAIN=re.compile(r'в основе (?:работы|действия)|на основе эффекта|предлагаемый способ|принцип действия|в предлагаем\w+|в заявляем\w+|согласно изобретению|в настоящем изобретении|основан\w* на|отличающ\w+ся тем',re.I)
ACTION=re.compile(r'на основе|достигается|создает|создаёт|использу|возника|приводит|обусловл|основа|обеспечива|за сч[её]т|благодаря|под действием|вызыва|преобразу|посредством',re.I)
BUILT=re.compile(r'\b(?:изготовлен|собран|испытан)\w*\s+(?:опытн\w+\s+|рабоч\w+\s+)?(?:образ[ец]\w*|макет\w*|устройств\w*|установк\w*)|(?:образец|макет|устройство|установка)\s+(?:был[ао]?\s+)?(?:изготовлен|испытан|собран)\w*',re.I)
TESTED=re.compile(r'(?:результат\w* испытан\w*|проведены испытания|испытания .{0,35}показали|экспериментально установлено)',re.I)
DENY=re.compile(r'\b(?:не|нет|задача|может|возможно|планируется|будет|следует|предполагается|необходимо|могут)\b',re.I)
TEMP=re.compile(r'(?<![\d.,])([+−-]?\d{1,4}(?:[.,]\d+)?)\s*(?:°\s*[СC])?\s*(?:до|…|\.{2,3}|–|—|-)\s*([+−-]?\d{1,4}(?:[.,]\d+)?)\s*°\s*[СC]\b',re.I)
def role(sentence,raw,field):
    if raw in LABELS:return LABELS[raw]
    if NEG.search(sentence):return 'Нежелательный'
    if OLD.search(sentence):return 'Аналог'
    if re.search(r'альтернативой|в литературе|ранее|в работе авторов',sentence,re.I):return 'Проверить'
    if (MAIN.search(sentence) or field=='claims') and ACTION.search(sentence):return 'Основной'
    return 'Проверить'

UNITS={'temp':'°C','pressure':'Па','voltage':'В','frequency':'Гц','humidity':'%'}
FACTORS={'па':1,'кпа':1000,'мпа':1e6,'бар':100000,'в':1,'мв':.001,'кв':1000,'гц':1,'кгц':1000,'мгц':1e6,'ггц':1e9,'%':1}
RULES={'pressure':('давлен',r'МПа|кПа|Па|бар'),'voltage':('напряжен',r'кВ|мВ|В'),'frequency':('частот',r'ГГц|МГц|кГц|Гц'),'humidity':('влажност','%')}
def quantities(s):
    out={}
    for part in re.split(r'[;\n]|,\s*(?=[а-яА-Я])',s):
        if not re.search(r'рабоч|работ[аеуы]|эксплуатац|питани',part,re.I):continue
        if re.search('хранен|изготовлен|транспортир',part,re.I):continue
        for key,(stem,u) in RULES.items():
            n=r'(?<![\d.,])([+−-]?\d+(?:[.,]\d+)?)\s*'
            m=re.search(stem+r'\w*.{0,32}?'+n+'('+u+r')?\s*(?:до|…|\.{2,3}|–|—|-)\s*'+n+'('+u+r')(?!\w)',part,re.I)
            if not m:continue
            a,b,c,d=m.groups()
            if key=='voltage' and 'МВ' in (b,d):continue
            lo,hi=[float(x.replace(',','.').replace('−','-'))*FACTORS[y.lower()] for x,y in [(a,b or d),(c,d)]]
            if lo<hi and (key=='voltage' or lo>=0) and (key!='humidity' or hi<=100):out.setdefault(key,[]).append([lo,hi])
    return out

def facts(s):
    result={}
    if DENY.search(s):return result
    result.update(quantities(s))
    if TESTED.search(s):result['test']=True
    if BUILT.search(s):result['built']=True
    if re.search(r'рабоч\w* температур|температур\w* (?:эксплуатац|использован|работ)|(?:работа|эксплуатац)\w*.{0,40}температур',s,re.I):
        for m in TEMP.finditer(s):
            lo,hi=(float(x.replace(',','.').replace('−','-')) for x in m.groups())
            if -273.15<=lo<hi:result.setdefault('temp',[]).append([lo,hi])
    return result

def supporting(text):
    found=[]
    for part in re.split(r'(?<=[.!?])\s+|\n+',text):
        sentence=part.strip()
        if 10<=len(sentence)<=2000:
            f=facts(sentence)
            if f:found.append(dict(text=sentence,facts=f))
    return found

def annotate(row,catalog):
    items=[]
    for i,f in enumerate(row['results']):
        key=f.get('proposed_id')
        if not key or key not in catalog:continue
        for j,w in enumerate(f['witnesses']):
            s=f['evidence'].get(str(w['sentence']),'')
            if not s or s not in row['text'] or not w['quote'] or w['quote'] not in s:continue
            label=role(s,w['role'],row['field'])
            if label=='Основной' and catalog[key]['catalog_status']!='основной FEText':label='Проверить'
            items.append(dict(ref=f'{i}.{j}',key=key,auto=label,sentence=s,quote=w['quote'],raw=w['role'],
                              evidence_type=w['type'],recovered=w['recovered'],facts=facts(s)))
    return items

def classes(text):
    return sorted(set(re.findall(r'\b([A-H]\d\d)(?=[A-Z]|\b)',text.upper())))

def ranking(rows,verified=False,target=None,param="temp",weights=(1,1,1,1,1)):
    if len(weights)!=5 or any(not 0<x<=100 for x in weights):raise ValueError("Укажите пять весов от 0 (не включая) до 100")
    weights=[x/sum(weights) for x in weights]
    # rows newest first, one successful model run per normalized publication ID.
    corpus={}
    for r in rows:
        if r['state']=='done' and r['backend']!='preview':corpus.setdefault(r['pid'],r)
    by_effect=defaultdict(dict)
    for pid,r in corpus.items():
        for w in r['items']:
            if w['role']!='Основной' or (verified and not w['reviewed']):continue
            by_effect[w['key']].setdefault(pid,[]).append(w)
    years=Counter(r['year'] for r in corpus.values() if r['year'])
    groups=set(c for r in corpus.values() for c in r['classes'])
    N=len(corpus)
    out=[]
    for key,docs in by_effect.items():
        n=len(docs)
        k1=n/N
        trend=Counter(corpus[p]['year'] for p in docs)
        series=[[y,trend[y],years[y]] for y in sorted(years)]
        k2=None
        if len(years)>=2 and sum(years.values())==N:
            a,b=series[0],series[-1]
            k2=(1+b[1]/b[2]-a[1]/a[2])/2
        codes=sorted(set(c for p in docs for c in corpus[p]['classes']))
        k3=len(codes)/len(groups) if groups and all(r['classes'] for r in corpus.values()) else None
        # Evidence only after explicit verification of the sentence for this effect.
        evidence=[w['facts'] for ws in docs.values() for w in ws if w.get('facts_verified')]
        evidence.extend(f for ws in docs.values() for w in ws for f in w.get('extra_facts',[]))
        built=any(f.get('built') for f in evidence)
        tested=any(f.get('test') and f.get('built') for f in evidence)
        k4=1 if tested else .5 if built else None
        ranges=[t for f in evidence for t in f.get(param,[])]
        k5=float(any(lo<=target<=hi for lo,hi in ranges)) if target is not None and ranges else None
        values=[k1,k2,k3,k4,k5]
        known=[(w,x) for w,x in zip(weights,values) if x is not None]
        share=sum(w for w,x in known);score=sum(w*x for w,x in known)/share
        out.append(dict(key=key,count=n,docs=list(docs),series=series,codes=codes,ranges=ranges,
                        confirmed=sum(any(w['reviewed'] for w in ws) for ws in docs.values()),
                        scores=values,mask=' '.join('К'+str(i+1) for i,x in enumerate(values) if x is not None),
                        coverage=len(known),share=share,partial=score,full=score if len(known)==5 else None))
    out.sort(key=lambda x:(-x['coverage'],x['mask'],-x['partial'],x['key']))
    return dict(weights=weights,unit=UNITS[param],param=param,target=target,verified=verified,total=N,classes=len(groups),dated=sum(years.values()),classified=sum(bool(r['classes']) for r in corpus.values()),effects=out)
