"""Interactive v22. Only local endpoints; no expert patent labels."""
import json, os, time, hashlib
from functools import lru_cache
from pathlib import Path
from urllib.request import build_opener, ProxyHandler, Request, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

HERE=Path(__file__).resolve().parent
BACKENDS={'ollama':'http://127.0.0.1:11434','lmstudio':'http://127.0.0.1:1234','llama':'http://127.0.0.1:8087'}
FIELDS={'description':'описание','claims':'формула','abstract':'реферат'}

class LocalOnly(HTTPRedirectHandler):
    def redirect_request(self,*args): return None

def call(kind,path,payload=None):
    req=Request(BACKENDS[kind]+path,data=None if payload is None else json.dumps(payload,ensure_ascii=False).encode(),headers={'Content-Type':'application/json'})
    try:
        with build_opener(ProxyHandler({}),LocalOnly()).open(req,timeout=1200 if payload else 4) as r:
            return json.load(r)
    except HTTPError as e:
        raise ValueError(f'HTTP {e.code} • '+e.read(500).decode('utf8','replace')) from e
    except (URLError,TimeoutError) as e:
        raise ValueError('Нет ответа от '+BACKENDS[kind]+'. Проверь запуск сервера и модель.') from e

def models(kind):
    if kind=='ollama':
        return [r['name'] for r in call(kind,'/api/tags')['models'] if 'cloud' not in r['name'].lower()]
    return [r['id'] for r in call(kind,'/v1/models')['data']]

@lru_cache(maxsize=1)
def engine():
    path=Path(os.environ.get('FE_E5_DIR',HERE.parent/'Комплект v22 для ПК руководителя/runtime/e5'))
    if not (path/'model.safetensors').is_file():
        raise ValueError('Нет локальной E5. Задай FE_E5_DIR для multilingual-e5-small и перезапусти модуль.')
    with (path/'model.safetensors').open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!='1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477':
            raise ValueError('Веса E5 не соответствуют индексу v22. Проверь FE_E5_DIR.')
    try:
        import torch
        from rag22.retrieval22 import Retriever21
    except ImportError as e:
        raise ValueError('Для v22 нужен Python с зависимостями requirements-v22.txt. '+str(e)) from e
    torch.set_num_threads(2)
    return Retriever21(str(path.resolve()))

def prepare(text,field,legacy):
    from rag22.selection import dictionary,select
    from rag22.unified import augment_source,FILE
    engine22=engine()
    initial=select(text.splitlines(),dictionary(c['name'] for c in legacy.values()),2135)
    source=augment_source(initial,text,engine22.cards)
    source['field']=FIELDS[field]
    source,cards=engine22.prepare(source,text)
    if not source['sentences']:
        raise ValueError('Нет подходящих предложений. Проверь знаки препинания и разбиение текста.')
    links=json.loads(FILE.read_text('utf8'))['links']
    return source,cards,{k:links[k] for k in cards if links.get(k) in legacy}

def run(result,legacy,progress):
    from rag22.architecture22 import request,rag_results,merge
    start=time.monotonic()
    text=result['text']
    result['sha256']=hashlib.sha256(text.encode()).hexdigest()
    kind=result['backend']
    if kind!='preview' and result['model'] not in models(kind):
        raise ValueError('Выбери доступную локальную модель из списка.')
    progress('Поиск по полному разделу и отбор фрагментов E5')
    source,cards,links=prepare(text,result['field'],legacy)
    result.update(source=source,cards=cards,links=links,search_seconds=round(time.monotonic()-start,3),attempts=[])
    if kind=='preview':
        result['preview']=request(source,'preview',cards)
        return
    for limit in (1800,3000):
        progress('Запрос к модели' if limit==1800 else 'Повтор после обрыва ответа')
        req=request(source,result['model'],cards,max_tokens=limit)
        payload=req
        if kind=='ollama':
            payload=dict(model=req['model'],messages=req['messages'],format=req['response_format']['json_schema']['schema'],
                         stream=False,think=False,keep_alive='15m',options=dict(temperature=0,seed=42,num_predict=limit,num_ctx=16384))
        attempt={'request':payload}
        result['attempts'].append(attempt)
        t=time.monotonic()
        try:
            raw=call(kind,'/api/chat' if kind=='ollama' else '/v1/chat/completions',payload)
        finally:
            attempt['seconds']=round(time.monotonic()-t,3)
        attempt['raw']=raw
        if kind=='ollama':
            if not raw.get('done'):raise ValueError('Неполный ответ Ollama')
            reason=raw.get('done_reason')
            msg=raw['message']
        else:
            choice=raw['choices'][0]
            reason=choice['finish_reason']
            msg=choice['message']
        if reason=='stop':break
        if reason!='length' or limit==3000:raise ValueError('Незавершённый ответ модели • '+str(reason))
    progress('Проверка номеров и цитат')
    parsed=json.loads(msg['content'])
    items=parsed.get('findings') if isinstance(parsed,dict) else None
    if not isinstance(items,list) or len(items)>16 or any(not isinstance(i,dict) or not isinstance(i.get('sentences'),list) or not isinstance(i.get('quote'),str) for i in items):
        raise ValueError('Модель нарушила формат findings. Ответ сохранён в протоколе.')
    result['results']=merge(rag_results(items,source,cards))
    result['model_seconds']=round(sum(a['seconds'] for a in result['attempts']),3)
