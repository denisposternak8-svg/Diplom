"""Local LM Studio transport. Never save reasoning text."""
import json, os, time
from urllib.request import Request, urlopen
from urllib.error import HTTPError

def send(api, payload, mode):
    native = mode == 'native'
    if native:
        schema = payload['response_format']['json_schema']['schema']
        body = dict(model=payload['model'], input=payload['messages'][1]['content'],
                    system_prompt=payload['messages'][0]['content'] +
                    '\nВерни только JSON без Markdown по схеме: '+json.dumps(schema, ensure_ascii=False),
                    reasoning='off', store=False, temperature=0, max_output_tokens=payload['max_tokens'])
        path = '/api/v1/chat'
    else:
        body = dict(payload)
        if mode == 'effort':
            body['reasoning_effort'] = 'none'
        path = '/v1/chat/completions'
    started = time.monotonic()
    req = Request(api+path, data=json.dumps(body,ensure_ascii=False).encode(),
                  headers={'Content-Type':'application/json'})
    try:
        with urlopen(req, timeout=1200) as response:
            data = json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f'{path} HTTP {exc.code}: '+exc.read(500).decode(errors='replace')) from exc
    if native:
        stats = data.get('stats',{})
        blocks = data.get('output',[])
        content = ''.join(x.get('content','') for x in blocks if x['type']=='message')
        used = stats.get('total_output_tokens')
        reasoning = stats.get('reasoning_output_tokens')
        present = any(x['type']=='reasoning' and x.get('content') for x in blocks)
        reason = 'length' if (used or 0)>=body['max_output_tokens'] else 'stop'
        prompt = stats.get('input_tokens')
    else:
        choice = data['choices'][0]
        msg = choice['message']
        content = msg.get('content') or ''
        reason = choice.get('finish_reason')
        stats = data.get('usage',{})
        prompt,used = stats.get('prompt_tokens'),stats.get('completion_tokens')
        reasoning = (stats.get('completion_tokens_details') or {}).get('reasoning_tokens')
        present = bool(msg.get('reasoning_content') or msg.get('reasoning'))
    detected = bool(present or reasoning or '<think>' in content.lower())
    if '<think>' in content.lower():
        content = ''
    diag = dict(mode=mode,finish=reason,input_tokens=prompt,output_tokens=used,
                reasoning_tokens=reasoning,reasoning_detected=detected,limit=payload['max_tokens'],
                seconds=round(time.monotonic()-started,3),content_chars=len(content))
    print('LM Studio:',json.dumps(diag),flush=True)
    return dict(model=payload['model'],endpoint=path,wire_request=body,response_schema=payload["response_format"]["json_schema"]["schema"],diagnostics=diag,
                choices=[dict(finish_reason=reason,message=dict(role='assistant',content=content))],
                usage=dict(prompt_tokens=prompt,completion_tokens=used))

def probe(api,model):
    schema = dict(type='object',properties={'ok':{'type':'boolean'}},required=['ok'],additionalProperties=False)
    req = dict(model=model,messages=[dict(role='system',content='Ответь только JSON.'),
               dict(role='user',content='Верни {"ok":true}')],max_tokens=96,temperature=0,
               chat_template_kwargs={'enable_thinking':False},
               response_format={'type':'json_schema','json_schema':{'name':'check','schema':schema}})
    for mode in ('native','effort','schema'):
        try:
            raw = send(api,req,mode)
            c = raw['choices'][0]
            if (not raw['diagnostics']['reasoning_detected'] and c['finish_reason']=='stop'
                    and json.loads(c['message']['content']).get('ok') is True):
                print('Проба JSON успешна, признаков рассуждений нет. Режим:',mode)
                return mode
        except (RuntimeError,ValueError,KeyError,AttributeError,TypeError,IndexError) as exc:
            print(mode, str(exc)[:400])
    raise RuntimeError('Проба не пройдена. Проверьте режим Thinking в LM Studio и JSON. Основной тест не начат.')

def diagnostics(records):
    rows = [v['raw']['diagnostics'] for r in records for v in [r,r.get('retry',{})]
            if isinstance(v.get('raw'),dict) and 'diagnostics' in v['raw']]
    return dict(measured_requests=len(rows),length_stops=sum(x['finish']=='length' for x in rows),
                reasoning_requests=sum(x['reasoning_detected'] for x in rows),
                output_tokens=sum(x['output_tokens'] or 0 for x in rows),
                missing_token_counts=sum(x['output_tokens'] is None for x in rows))

def guard(raw):
    if isinstance(raw,dict) and raw.get('diagnostics',{}).get('reasoning_detected'):
        raise RuntimeError('Обнаружены рассуждения, проверьте настройки LM Studio')

def check_schema(value,schema):
    kind=schema['type']
    if kind=='object':
        if not isinstance(value,dict) or set(value)!=set(schema['required']):
            raise ValueError('JSON: неверный набор полей')
        for k,v in value.items():
            check_schema(v,schema['properties'][k])
    elif kind=='array':
        if not isinstance(value,list) or not schema.get('minItems',0)<=len(value)<=schema['maxItems']:
            raise ValueError('JSON: неверная длина массива')
        for item in value:
            check_schema(item,schema['items'])
    elif kind=='integer':
        if type(value)!=int or not schema.get('minimum',value)<=value<=schema.get('maximum',value):
            raise ValueError('JSON: неверный номер')
    elif kind=='string':
        if not isinstance(value,str) or len(value)>schema.get('maxLength',len(value)) or value not in schema.get('enum',[value]):
            raise ValueError('JSON: неверное текстовое поле')
