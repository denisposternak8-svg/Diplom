import re
def norm(s):
    return ' '.join(re.findall(r'[а-яa-z0-9]+',s.casefold().replace('ё','е')))
def stem(w):
    return re.sub(r'(ого|ему|ому|ыми|ими|ия|ие|ий|ый|ая|ое|ов|ам|ах|ом|ем|а|у|ы|и|е)$','',w) if len(w)>4 else w
def dictionary(names):
    terms=set()
    for name in names:
        for phrase in re.split(r'[();]|\s+или\s+',name):
            key=tuple(map(stem,norm(phrase).split()))
            if 1<=len(key)<=10 and (len(key)>1 or len(key[0])>=6):
                terms.add(key)
    return terms
def select(paras,terms,budget):
    sentences=[]; ranked=[]
    for p,para in enumerate(paras):
        for j,s in enumerate(re.split(r'(?<=[.!?])\s+(?=[А-ЯЁA-Z0-9])',para.strip())):
            if not s:continue
            words=tuple(map(stem,norm(s).split()))
            hits={words[k:k+n] for k in range(len(words)) for n in range(1,min(10,len(words)-k)+1) if words[k:k+n] in terms}
            specific=max([min(5,len(h))*2 for h in hits] or [0])
            named=bool(re.search(r'\b(?:эффект(?:а|ом|е|у)?|закон(?:а|у|ом)?)\s+[А-ЯЁ][а-яё]|[А-Яа-яЁё]+[-‑]эффект',s))
            cause=bool(re.search(r'под действием|при воздействии|вследствие|приводит к|обусловлен',s,re.I))
            change=bool(re.search(r'возника|изменя|уменьш|увелич|преобраз|переход',s,re.I))
            ranked.append((12*named+specific+4*cause+2*change+min(2,len(hits)),len(sentences)))
            sentences.append((p,j,s))
    chosen=set(); used=0
    for score,i in sorted(ranked,key=lambda pair:(-pair[0],pair[1])):
        if i in chosen:continue
        for k in (i,i+1,i-1):
            if k!=i and i not in chosen:break
            if 0<=k<len(sentences) and sentences[k][0]==sentences[i][0] and k not in chosen and used+len(sentences[k][2])<=budget:
                chosen.add(k);used+=len(sentences[k][2])
    groups={}; out={};last=None
    for k in sorted(chosen):
        p,j,s=sentences[k]
        if last!=(p,j-1): key=f'{p+1}.{j+1}'
        out[str(len(out)+1)]=s;groups.setdefault(key,[]).append(len(out));last=(p,j)
    return dict(paragraphs=groups,sentences=out)
