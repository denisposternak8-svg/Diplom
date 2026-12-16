"""Opt-in v24. Reuses the unchanged r06 LM Studio client and data."""
import argparse
import hashlib
import html
import json
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROFILES = {"bonsai":"Bonsai_27B", "qwen":"Qwen_35B"}

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def answers(cards,plan):
    mapping = {}
    for card in cards:
        for s in card["sources"]:
            if s["source"].startswith("Эксперт/"):
                k = s["record_key"].partition(":")[0],str(s["number"])
                if k in mapping and mapping[k]!=card["id"]:
                    raise ValueError(f"Неоднозначная разметка {k}")
                mapping[k] = card["id"]
    return {row["patent"]:sorted(set(x.get("unified_id") or mapping[row["patent"],str(x["number"])]
           for x in row["expert"])) for row in plan}

def public_cards(raw):
    keys = "id name search_name search_description search_features search_aliases input output object".split()
    return [{k:r[k] for k in keys} for r in raw]

def process(index,text,model,mode,api,r):
    import retrieval24 as fe
    import transport
    start = time.monotonic()
    payload,chosen,cov = index.prepare(text)
    r.update(candidate_ids=chosen,coverage=cov,search_seconds=round(time.monotonic()-start,4))
    request = dict(model=model,temperature=0,seed=42,chat_template_kwargs={"enable_thinking":False},
        messages=[dict(role="system",content=fe.PROMPT),dict(role="user",content=json.dumps(payload,ensure_ascii=False))],
        response_format={"type":"json_schema","json_schema":{"name":"findings","schema":fe.schema(len(chosen))}})
    for limit in (3072,4608):
        attempt = {"request":dict(request,max_tokens=limit)}
        r["attempts"].append(attempt)
        started = time.monotonic()
        try:
            raw = transport.send(api,attempt["request"],mode)
            attempt["raw"] = raw
        finally:
            attempt["seconds"] = round(time.monotonic()-started,4)
        transport.guard(raw)
        c = raw["choices"][0]
        if c["finish_reason"]=="length" and limit==3072:
            continue
        if c["finish_reason"]!="stop":
            raise ValueError("Неполный ответ: "+str(c["finish_reason"]))
        data = json.loads(c["message"]["content"])
        if not isinstance(data,dict) or not isinstance(data.get("findings"),list):
            raise ValueError("Нет массива findings")
        started = time.monotonic()
        accepted,rejected = index.review(data["findings"],payload,chosen,cov["zones"])
        r.update(accepted=accepted,rejected=rejected,accepted_ids=sorted({x["id"] for x in accepted}),
                 primary_ids=sorted({x["id"] for x in accepted if x["role"]=="основной"}),
                 review_seconds=round(time.monotonic()-started,4))
        break

def report(folder,records,gold,names,save):
    def pairs(field):
        return {(p,k) for p,r in records.items() for k in r.get(field,[])}
    truth = {(p,k) for p,keys in gold.items() for k in keys}
    found = pairs("accepted_ids")
    hit = len(found & truth)
    ok = [r for r in records.values() if "error" not in r]
    attempts = [a for r in records.values() for a in r["attempts"]]
    def pct(a,b):
        return round(100*a/b,2) if b else None
    stats = dict(version="v24-experimental",processed=len(ok),attempted=len(records),total=len(gold),
        errors=len(records)-len(ok),expert_total=len(truth),candidate_matches=len(truth & pairs("candidate_ids")),
        matched=hit,accepted_total=len(found),additional=len(found-truth),missed=len(truth-found),
        primary_matched=len(pairs("primary_ids") & truth),primary_total=len(pairs("primary_ids")),
        recall_pct=pct(hit,len(truth)),agreement_pct=pct(hit,len(found)),f1_pct=pct(2*hit,len(found)+len(truth)),
        rejected_items=sum(len(r.get("rejected",[])) for r in records.values()),
        all_requests=len(attempts),model_seconds=round(sum(x["seconds"] for x in attempts),3),
        total_seconds=round(sum(r["seconds"] for r in records.values()),3))
    stats["mean_seconds"] = round(stats["total_seconds"]/len(records),3) if records else None
    save(folder/"summary.json",stats)
    esc = html.escape
    def pretty(obj):
        return esc(json.dumps(obj,ensure_ascii=False,indent=2))
    def labels(ids):
        return esc(", ".join(k+" "+names.get(k,"") for k in sorted(ids)) or "—")
    page = ['<!doctype html><meta charset=utf-8><title>v24</title><style>body{font:16px/1.5 system-ui;max-width:1060px;margin:32px auto;padding:0 16px;color:#152e43}h2{border-top:2px solid #168486;padding-top:18px}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#eef4f7;padding:15px}summary{cursor:pointer}blockquote{border-left:3px solid #168486;padding-left:16px}</style>',
            '<h1>v24. Эксперимент без E5</h1>',
            f'<p>Успешно {len(ok)} из {len(gold)}. Ошибок {stats["errors"]}. Совпало {hit} из {len(truth)}. Принято {len(found)}, вне разметки {len(found-truth)}.</p>',
            '<p>Знаменатель полноты включает всю выбранную серию, в том числе ошибки и ещё не обработанные документы. Учитываются все роли. Дополнительные находки требуют проверки. Время подготовки индекса и контрольный запрос исключены.</p>',
            '<pre>'+pretty(stats)+'</pre>']
    for i,(p,keys) in enumerate(gold.items(),1):
        if p not in records:
            continue
        r = records[p]
        ids = set(r.get("accepted_ids",[]))
        page.append(f'<h2>{i}/{len(gold)} {esc(p)} — {r["seconds"]:.2f} с</h2>')
        page.append('<p>'+esc(r.get("error","Обработано"))+'</p>')
        page.append(f'<p>Эксперты — {labels(keys)}<br>Принято — {labels(ids)}<br>Совпало — {labels(ids.intersection(keys))}<br>Пропущено — {labels(set(keys)-ids)}</p>')
        for a in r.get("accepted",[]):
            page.append(f'<b>{labels([a["id"]])}</b> — {esc(a["role"])} ({esc(a["support"])})<blockquote>{esc(a["quote"])}</blockquote>')
        page.append('<details><summary>Отклонённые записи</summary><pre>'+pretty(r.get("rejected",[]))+'</pre></details>')
        page.append('<details><summary>Карточки, запросы, ответы, время и проверка</summary><pre>'+pretty(r)+'</pre></details>')
    tmp = folder/"report.tmp"
    tmp.write_text("".join(page),encoding="utf8")
    tmp.replace(folder/"report.html")
    return stats

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("profile",choices=PROFILES)
    parser.add_argument("--limit",type=int,choices=range(1,70),default=69)
    args = parser.parse_args()
    depot = ROOT.parent / PROFILES[args.profile]
    sys.path.insert(0,str(depot))
    import server,transport,benchmark,retrieval24 as fe
    cards_path, plan_path = depot/"data/catalog.json",depot/"data/v20.json"
    cards = read(cards_path)["effects"]
    plan = read(plan_path)[:args.limit]
    gold = answers(cards,plan)
    if len(plan)!=args.limit or len(gold)!=args.limit or (args.limit==69 and sum(map(len,gold.values()))!=94):
        raise ValueError("Проверьте комплект данных")
    info = server.loaded()
    if (info["config"].get("context_length") or 0)<16384:
        raise RuntimeError("Установите контекст от 16384 в LM Studio")
    model = info["instance"]
    mode = transport.probe(server.API,model)
    sources = [Path(__file__),Path(fe.__file__),fe.TERMS,cards_path,plan_path,
               Path(fe.base.__file__),Path(transport.__file__),Path(server.__file__),Path(benchmark.__file__)]
    conf = dict(model=info,mode=mode,limit=args.limit,hashes={p.name:digest(p) for p in sources})
    runid = hashlib.sha256(json.dumps(conf,sort_keys=True).encode()).hexdigest()[:12]
    folder = ROOT/"results"/f"v24_{args.profile}_{args.limit}_{runid}"
    folder.mkdir(exist_ok=True,parents=True)
    save = benchmark.save
    save(folder/"configuration.json",conf)
    print(folder/"report.html",flush=True)
    index = fe.Index(public_cards(cards))
    names = {k:c["name"] for k,c in index.cards.items()}
    records = {p:read(folder/(p+".json")) for p in gold if (folder/(p+".json")).exists()}
    failures = 0
    try:
        for i,row in enumerate(plan,1):
            p = row["patent"]
            if p in records and "error" not in records[p]:
                continue
            start = time.monotonic()
            result = dict(patent=p,attempts=[])
            try:
                process(index,row["full_text"],model,mode,server.API,result)
                failures = 0
            except Exception as exc:
                result["error"] = str(exc)
                failures += 1
            result["seconds"] = round(time.monotonic()-start,4)
            result["model_seconds"] = round(sum(x["seconds"] for x in result["attempts"]),4)
            result["expert_ids"] = gold[p]
            result["matched_ids"] = sorted(set(gold[p]).intersection(result.get("accepted_ids",[])))
            if p in records:
                result["previous_failures"] = records[p].get("previous_failures",[])+[records[p].get("error")]
            records[p] = result
            save(folder/(p+".json"),result)
            report(folder,records,gold,names,save)
            print(i,len(plan),p,result["seconds"],result.get("error","OK"),flush=True)
            if failures>=3:
                raise RuntimeError("Три ошибки подряд. Проверьте отчёт.")
    finally:
        stats = report(folder,records,gold,names,save)
        archive = folder.with_suffix(".zip")
        with zipfile.ZipFile(archive.with_suffix(".tmp"),"w",zipfile.ZIP_DEFLATED) as z:
            for f in folder.iterdir():
                if f.suffix in (".json",".html"):
                    z.write(f,folder.name+"/"+f.name)
        archive.with_suffix(".tmp").replace(archive)
        print(archive)
    if stats["processed"]!=args.limit:
        raise SystemExit("Неполная серия")
    print("Готово")

if __name__=="__main__":
    main()
