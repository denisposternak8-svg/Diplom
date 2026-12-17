'use strict';
const by=id=>document.getElementById(id);
const esc=v=>String(v??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
const tag=(s,c='')=>`<span class="badge ${c}">${esc(s)}</span>`;
const fmt=v=>v==null?'—':Number(v).toLocaleString('ru-RU',{maximumFractionDigits:3});
const pages={
 analysis:['Анализ патентов','Выберите документы и способ обработки.','M4 3h11l4 4v7M4 3v18h8M8 8h5M8 12h3M21 21l-3-3M19 16a3 3 0 1 1-6 0 3 3 0 1 1 6 0'],
 history:['История','Откройте запись, чтобы проверить цитаты и роль эффекта.','M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v5l4 2'],
 catalog:['Справочник','1 496 карточек · поиск по названиям, синонимам и номерам.','M3 4h7v7H3zM14 4h7v7h-7zM3 15h7v6H3zM14 15h7v6h-7z'],
 rating:['Рейтинг эффектов','Предварительная оценка практической реализуемости по пяти критериям.','M3 3v18h18M8 17v-6M13 17V5M18 17V9'],
 terms:['Тезаурус','Термины физических величин и их связи.','M9 3h6v5H9zM3 16h6v5H3zM15 16h6v5h-6zM12 8v4M6 16v-4h12v4'],
 method:['Методика оценки','Рабочая версия для обсуждения.','M5 3h14v18H5zM9 8h6M9 12h6M9 16h3']};
const names={description:'Описание',claims:'Формула',abstract:'Реферат'};
let data,state,source='own',page='analysis',kind='sample',files=[],chosen=new Set(),timer,version=0,modelNo=0,modelContext='',currentRun='',stack=[],termVersion=0,dialogSeq=0;
function toast(msg){if(by('detail').open){by('error').textContent=msg;by('detail').scrollTop=0;return}by('toast').textContent=msg;by('toast').hidden=false;clearTimeout(timer);timer=setTimeout(()=>by('toast').hidden=true,7000)}
window.addEventListener('unhandledrejection',e=>toast(e.reason.message));
async function api(url,body){
 const res=await fetch('/api/'+url,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
 const val=await res.json();if(!res.ok)throw Error(val.error);return val;
}
function go(k){
 page=k;if(k==='analysis'&&source==='archive'){scope('own');return}
 for(const name in pages)by(name).hidden=name!==k;
 by('heading').textContent=pages[k][0];by('subtitle').textContent=pages[k][1];
 document.querySelectorAll('nav button').forEach(el=>el.classList.toggle('on',el.dataset.page===k));
 show();window.scrollTo(0,0);
}
function show(){
 by('banner').hidden=source!=='archive';
 by('banner').textContent='Архив Qwen · 69 патентов. Роли пересчитаны по правилам v08. Даты и классы не перенесены. Новые запуски учитываются отдельно.';
 document.querySelectorAll('#scope button').forEach((el,i)=>el.classList.toggle('on',i===(source==='archive'?1:0)));
 if(!state)return;
 if(page==='history')historyList();
 if(page==='catalog')catalog(0);
 if(page==='rating')rating();
}
async function scope(value){
 source=value;by('hquery').value='';by('hfilter').value='';state=null;
 by('events').innerHTML=by('rank').innerHTML='Загрузка…';
 if(page==='analysis'&&source==='archive')go('history');else go(page);
 await refresh();
}
async function refresh(){
 const n=++version;
 const query=params08();
 const info=await api('overview?'+query);
 info.query=query;
 if(n!==version)return;
 state=info;by('normal').textContent=info.stats.weights.map((v,i)=>'К'+(i+1)+' · '+(v*100).toFixed(1)+'%').join('   ');localStorage.setItem('v08weights',new URLSearchParams(query).get('weights'));
 by('live').hidden=!info.active;
 by('start').disabled=!!info.active||!by('model').value;
 by('preview').disabled=!!info.active;
 if(info.active){
  const batch=info.rows.filter(x=>x.batch===info.active),r=batch.find(x=>x.state==='running');
  const done=batch.filter(x=>['done','error','stopped'].includes(x.state)).length;
  const times=batch.filter(x=>x.state==='done').map(x=>x.seconds);
  const eta=times.length?' · осталось примерно '+Math.ceil(times.reduce((a,b)=>a+b,0)*(batch.length-done)/times.length/60)+' мин':'';
  by('live').innerHTML=eta+`<div class="row"><b>${r?esc(r.pid)+' · '+esc(r.stage)+' · '+Math.max(0,Math.floor(Date.now()/1000-r.started))+' с':'Идёт обработка'} ${batch.length?' · '+done+' из '+batch.length:''}</b><button onclick="stopBatch()" ${info.stop?'disabled':''}>${info.stop?'Остановка после документа':'Остановить очередь'}</button></div>`+(batch.length?`<progress value="${done}" max="${batch.length}"></progress>`:'');
 }
 show();
}
async function stopBatch(){await api('stop',{batch:state.active});await refresh()}
function mode(x){
 kind=x;['sample','text','files'].forEach((v,i)=>{by(v).hidden=x!==v;document.querySelectorAll('.tabs button')[i].classList.toggle('on',x===v)});
 by('clear').hidden=x!=='sample';count();
}
const matches=()=>Object.entries(data.samples).filter(pair=>pair.join(' ').toLowerCase().includes(by('filter').value.toLowerCase().trim()));
function samples(){
 by('list').innerHTML=matches().map(([pid,title])=>`<label class="sample"><input type="checkbox" value="${esc(pid)}" ${chosen.has(pid)?'checked':''} onchange="this.checked?chosen.add(this.value):chosen.delete(this.value);count()"><b>${esc(pid)}</b><span title="${esc(title)}">${esc(title)}</span></label>`).join('')||empty('Нет совпадений');count()
}
function selectAll(){matches().forEach(([id])=>chosen.add(id));samples()}
function count(){by('selected').textContent=kind==='sample'?'Выбрано '+chosen.size+' из '+Object.keys(data.samples).length:kind==='files'?'Документов в очереди · '+files.length:'Длина текста · '+by('body').value.length}
async function readFiles(){
 files=[];count();const entries=[],selected=[...by('file').files];by('fileinfo').textContent='Проверяю файлы…';
 try{
 if(selected.reduce((n,f)=>n+f.size,0)>25000000)throw Error('Размер превышает 25 МБ');
 for(const f of selected){
  const txt=new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer());
  if(/\.txt$/i.test(f.name))entries.push({patent_id:f.name.slice(0,-4),text:txt});
  else if(/\.jsonl$/i.test(f.name))entries.push(...txt.split(/\r?\n/).filter(s=>s.trim()).map(s=>JSON.parse(s)));
  else {const obj=JSON.parse(txt);entries.push(...(Array.isArray(obj)?obj:[obj]))}
 }
 if(entries.length>100||entries.some(r=>!r||typeof r!=='object'||Array.isArray(r)))throw Error('Ожидается до 100 записей JSON');
 files=entries.map(({patent_id,title,year,ipc,classifications,description,abstract,claims,text})=>({patent_id,title,year,ipc,classifications,description,abstract,claims,text}));
 by('fileinfo').textContent=files.map(x=>x.patent_id||'Без номера').join(' · ').slice(0,450);count()
 }catch(e){by('fileinfo').textContent='Ошибка чтения. '+e.message}
}
async function models(){
 const n=++modelNo;by('start').disabled=true;by('model').innerHTML='';by('health').textContent='Проверяю подключение…';
 try{const items=await api('models?backend='+by('backend').value);if(n!==modelNo)return;
 if(!items.length)by('model').add(new Option('Нет моделей',''));for(const id of items)by('model').add(new Option(id,id));
 by('model').value=items.find(id=>/qwen.*35b/i.test(id))||items[0]||'';
 by('start').disabled=!items.length||!!state?.active;
 by('health').textContent=items.length?'Сервер доступен · для v22 рекомендуется контекст 16 384 токена':'Нет доступных моделей'}
 catch(e){if(n===modelNo){by('health').textContent='Сервер недоступен. Запустите его или выберите другой.';by('model').add(new Option('Нет подключения',''))}}
}
async function start(preview){
 const field=by('field').value;
 const docs=kind==='sample'?[...chosen].map(sample=>({sample,field})):kind==='text'?[{patent_id:by('pid').value,field,text:by('body').value,year:by('year').value,ipc:by('classes').value}]:files.map(x=>({...x,field}));
 if(!docs.length)return toast('Выберите документы');
 by('start').disabled=by('preview').disabled=true;
 try{
 const x=await api('start',{docs,backend:preview?'preview':by('backend').value,model:by('model').value});
 by('hquery').value=x.batch;by('hfilter').value='';go('history');await refresh()
 }finally{by('start').disabled=!!state?.active||!by('model').value;by('preview').disabled=!!state?.active}
}
function empty(text){return '<div class="empty">'+esc(text)+'</div>'}
function table(headers,rows,foot=''){return `<div class="box scroll"><table><thead><tr>${headers.map(x=>'<th>'+esc(x)+'</th>').join('')}</tr></thead><tbody>${rows.join('')}</tbody></table>${foot}</div>`}
function metrics(list){return '<div class="metrics">'+list.map(([name,count])=>`<div><small>${esc(name)}</small><strong>${count}</strong></div>`).join('')+'</div>'}
function row(click,cells){return `<tr data-click tabindex="0" onclick="${click}" onkeydown="if(event.key==='Enter')this.click()">${cells.map(c=>'<td>'+c+'</td>').join('')}</tr>`}
function historyList(){
 const q=by('hquery').value.toLowerCase().trim(),f=by('hfilter').value;
 const rows=state.rows.filter(x=>[x.pid,x.title,x.model,x.batch].join(' ').toLowerCase().includes(q)&&(!f||(f==='check'?x.items.some(i=>i.role==='Проверить'):x.state===f)));
 const stat={done:['Готово','green'],running:['В работе','amber'],error:['Ошибка','red'],stopped:['Остановлено',''],waiting:['В очереди','']};
 by('events').innerHTML=(state.active?'':[...new Set(rows.filter(r=>['error','stopped'].includes(r.state)).map(r=>r.batch))].map(b=>'<button data-batch="'+esc(b)+'" onclick="resume08(this.dataset.batch)">Продолжить '+esc(b)+'</button>').join(''))+metrics([['Запусков',rows.length],['Готово',rows.filter(r=>r.state==='done').length],['Цитат на проверку',rows.reduce((n,r)=>n+r.items.filter(w=>w.role==='Проверить').length,0)]])+
 (rows.length?table(['Патент','Режим','Статус','Основные ФЭ','Время'],rows.map(r=>row("run('"+r.id+"')",[
 '<b>'+esc(r.pid)+'</b><small>'+esc(r.date)+'</small>',esc(r.model||'Поиск E5')+'<small>'+names[r.field]+'</small>',tag(...stat[r.state]),r.backend==='preview'||r.state!=='done'?'—':new Set(r.items.filter(w=>w.role==='Основной').map(w=>w.key)).size,r.seconds==null?'—':fmt(r.seconds)+' с'
 ]))):empty('Нет записей. Измените фильтр или откройте архив v22.'))
}
function catalog(p){
 const q=by('query').value.toLowerCase().trim(),f=by('origin').value;
 const list=Object.entries(data.cards).filter(([id,[name,num,type,aliases]])=>(!f||(f==='main'?num:!num))&&(!q||num===q||[id,name,aliases].join(' ').toLowerCase().includes(q)));
 const chunk=list.slice(p,p+25);
 by('catalogList').innerHTML=chunk.length?table(['Код','Карточка','IDFE','Источник или статус'],chunk.map(([id,[name,num,type]])=>row("card('"+id+"')",[tag(id),'<b>'+esc(name)+'</b>',num||'—',esc(type)])),`<div class="pager row"><span>${p+1}–${p+chunk.length} из ${list.length}</span><button onclick="catalog(${p-25})" ${p?'':'disabled'}>Назад</button><button onclick="catalog(${p+25})" ${p+25>=list.length?'disabled':''}>Далее</button></div>`):empty('Нет совпадений')
}
function rating(){
 const a=state.stats,groups={};
 for(const x of a.effects)(groups[x.mask]??=[]).push(x);
 by('rank').innerHTML=metrics([['Патентов в расчёте',a.total],['Эффектов',a.effects.length],['Классов',a.classes]])+
 `<small>Год известен у ${a.dated} из ${a.total} документов · классификация у ${a.classified} из ${a.total}</small>`+
 (a.effects.length?Object.entries(groups).map(([mask,list])=>`<h3>${mask} · покрытие ${Math.round(list[0].share*1000)/10}%</h3>`+table(['Место','Эффект','Патенты','К1','К2','К3','К4','К5',list[0].full==null?'Частично':'Итог'],list.map((x,i)=>row("card('"+x.key+"')",[1+list.findIndex(t=>t.partial===x.partial),esc(data.cards[x.key][0]),x.count,...x.scores.map(fmt),tag(fmt(x.partial),x.full==null?'':'green')])))).join(''):empty('Пока нет основных применений. Проверьте роли цитат в истории.'))
}
async function terms(){
 const n=++termVersion,q=by('term').value.trim();if(!q){by('termList').innerHTML='';return}
 const a=await api('terms?q='+encodeURIComponent(q));if(n!==termVersion)return;
 by('termList').innerHTML=a.map(t=>`<h3>${esc(t.name)} ${tag(t.id)}</h3><p>${t.path.map(x=>esc(x.name)).join(' → ')}</p>`).join('')||empty('Термин не найден')
}
function dialog(html,next){
 if(!by('detail').open){stack=[];by('detail').showModal()}
 if(next && stack.at(-1)!==next)stack.push(next);
 by('back').style.visibility=stack.length>1?'visible':'hidden';
 by('inside').innerHTML='<p class="msg" id="error"></p>'+html;
 by('detail').scrollTop=0
}
function backDetail(){stack.pop();const [type,id]=stack.at(-1).split(':');if(type==='run')run(id);else card(id)}
async function card(id){
 const n=++dialogSeq,c=await api('card?id='+id);if(n!==dialogSeq)return;
 const [name,num,type]=data.cards[id],r=state.stats.effects.find(x=>x.key===id);
 let html=`${tag(id)} ${tag(num?'IDFE '+num:type)}<h2>${esc(name)}</h2><p>${esc(c.description||c.definition||'Описания нет')}</p>`;
 for(const [k,v] of [['Вход',c.input],['Объект',c.object],['Выход',c.output],['Применение',c.application],['Другие названия',[...new Set(c.aliases)].filter(a=>a!==name).join(', ')]])if(v)html+=`<h3>${k}</h3><p>${esc(v)}</p>`;
 if(r){
  html+='<h3>Оценка · '+r.count+' патентов, из них проверено '+r.confirmed+'</h3>';
  html+=trend08(r);
  const why=[r.count+' / '+state.stats.total,r.series.map(([y,n,N])=>y+' — '+n+'/'+N).join(', '),r.codes.join(', '),r.scores[3]===1?'Изготовление и испытания':r.scores[3]===.5?'Изготовление':'',r.ranges.map(x=>x.join('…')+' '+state.stats.unit).join(', ')];
  html+=table(['Критерий','Балл','Основание'],data.criteria.map((t,i)=>`<tr><td>К${i+1} · ${esc(t)}</td><td>${fmt(r.scores[i])}</td><td>${esc(why[i]||'Недостаточно данных')}</td></tr>`));
  html+=`<p>Покрытие ${Math.round(r.share*1000)/10}% · ${r.full==null?'частичная оценка':'итог'} ${fmt(r.partial)}</p>`
 }
 const links=state.rows.filter(x=>x.items.some(w=>w.key===id));
 html+='<h3>Связанные запуски · '+links.length+'</h3>'+links.map(x=>`<button class="quiet" onclick="run('${x.id}')">${esc(x.pid)} · ${esc(x.date)}</button><br>`).join('');
 dialog(html,'card:'+id)
}
function factText(f){return [f.built?'Изготовление':'',f.test?'Испытания':'',...Object.entries({temp:'°C',pressure:'Па',voltage:'В',frequency:'Гц',humidity:'%'}).flatMap(([k,u])=>(f[k]||[]).map(x=>x.join('…')+' '+u))].filter(Boolean).join(' · ')}
function witness(w,support){
 const title=data.cards[w.key],idx=w.ref;
 const facts=factText(w.facts);
 return `<div class="review">
 <div class="row"><button class="quiet" style="white-space:normal;text-align:left" onclick="card('${w.key}')">${esc(title[0])} · ${w.key}${title[1]?' · IDFE '+title[1]:''}</button>${tag(w.reviewed?'Проверено':'Предложено',w.reviewed?'green':'amber')}</div>
 <blockquote>${esc(w.sentence).replace(esc(w.quote),()=>'<mark>'+esc(w.quote)+'</mark>')}</blockquote>
 <small>${esc(w.evidence_type)}${w.recovered?' · найдено программой':''} · роль v22 — ${esc(w.raw)} · предложение v08 — ${esc(w.auto)}</small>
 ${facts?`<label><input id="f${idx}" type="checkbox" ${w.facts_verified?'checked':''}> Подтверждаю связь с эффектом и сведения — ${esc(facts)}</label>`:''}
 ${support.some(x=>x.text!==w.sentence)?`<details><summary>Возможные свидетельства К4 и К5 в других предложениях</summary><small>Отметьте только то, что относится к этому основному применению. При смене роли на другую связь снимается.</small>${support.map((x,j)=>x.text===w.sentence?'':`<label><input type="checkbox" name="extra${idx}" value="${j}" ${w.additional.includes(x.text)?'checked':''}> ${esc(factText(x.facts))}</label><blockquote>${esc(x.text)}</blockquote>`).join('')}</details>`:''}
 <div class="row"><select aria-label="Роль эффекта" id="w${idx}">${data.roles.map(t=>`<option ${w.role===t?'selected':''}>${t}</option>`).join('')}</select><button onclick="review('${idx}',false)">Сохранить роль</button>${w.reviewed?`<button class="quiet" onclick="review('${idx}',true)">Сбросить</button>`:''}</div></div>`
}
async function run(id){
 const n=++dialogSeq,r=await api('run?id='+encodeURIComponent(id));if(n!==dialogSeq)return;
 currentRun=id;
 let html=`<h2>${esc(r.pid)} · ${names[r.field]}</h2><p>${esc(r.title)}</p><p>${esc(r.model||'Предпросмотр E5')} · ${esc(r.date)} · ${esc(r.batch)}</p>
 <p>Поиск ${fmt(r.search_seconds)} с · модель ${fmt(r.model_seconds)} с · всего ${fmt(r.seconds)} с</p>
 <p>Год публикации — ${r.year||'нет данных'} · классы — ${esc(r.classes.join(', ')||'нет данных')}</p>`;
 if(r.error)html+='<p class="msg">'+esc(r.error)+'</p>';
 if(r.state==='stopped')html+='<p>Запуск остановлен. Документ можно отправить повторно.</p>';
 if(r.backend==='preview')html+='<p>Модель не запускалась. В рейтинг этот документ не входит.</p>';
 if(r.state==='done'&&r.backend!=='preview'&&!r.items.length)html+='<p>Эффекты с текстовой опорой не найдены.</p>';
 for(const role of data.roles){
  const list=r.items.filter(w=>w.role===role);
  if(list.length)html+=`<h3>${esc(role)} · ${list.length}</h3>`+list.map(w=>witness(w,r.support)).join('')
 }
 if(r.cards)html+=`<details><summary>Кандидаты · ${Object.keys(r.cards).length}</summary>${Object.entries(r.cards).map(([k,c],j)=>`<p>${j+1}. <button class="quiet" style="white-space:normal" onclick="card('${k}')">${esc(c.name)} · ${k}</button> · ${esc(c.search)}</p>`).join('')}</details>`;
 if(r.source?.sentences)html+='<details><summary>Предложения в запросе</summary>'+Object.entries(r.source.sentences).map(([k,s])=>'<p>'+esc(k)+' · '+esc(s)+'</p>').join('')+'</details>';
 html+=`<details><summary>Исходный текст</summary><pre>${esc(r.text)}</pre></details><details><summary>${r.backend==='archive'?'Сохранённые находки v22':'Запрос, ответ и протокол JSON'}</summary><pre>${esc(JSON.stringify(r.backend==='archive'?r.results:r,null,2))}</pre></details>`;
 dialog(html,'run:'+id)
}
async function review(ref,reset){
 const scroll=by('detail').scrollTop;
 await api('review',{id:currentRun,ref,reset,additional:[...document.getElementsByName('extra'+ref)].filter(x=>x.checked).map(x=>Number(x.value)),role:by('w'+ref).value,facts_verified:by('f'+ref)?.checked||false});
 await refresh();await run(currentRun);by('detail').scrollTop=scroll
}

function params08(){
 const weights=[...by('weights').querySelectorAll('input')].map(e=>Number(e.value));
 return new URLSearchParams({scope:source,verified:by('basis').value||0,param:by('param').value,target:by('target').value,weights:weights.join(',')}).toString()
}
async function resume08(batch){await api('resume',{batch});by('hfilter').value='';by('hquery').value=batch;await refresh()}
async function download08(ext){
 if(state.query!==params08())return toast('Проверьте параметры расчёта');
 const res=await fetch('/api/'+ext+'?'+state.query);
 if(!res.ok)throw Error((await res.json()).error);
 const a=document.createElement('a');a.download='FE_'+source+'_08.'+ext;a.href=URL.createObjectURL(await res.blob());a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)
}
function trend08(e){
 if(!e.series.length)return '<p>Нет дат публикаций.</p>';
 return '<h3>Доля по годам</h3>'+e.series.map(([y,n,N])=>'<div class="row"><small>'+y+'</small><progress style="width:42%" max="'+N+'" value="'+n+'"></progress><small>'+n+' / '+N+' · '+(100*n/N).toFixed(1)+'%</small></div>').join('')
}
function compare08(){
 if(state.stats.effects.length<2)return toast('Нужно хотя бы два эффекта с основными применениями');
 const opts=state.stats.effects.map(e=>'<option value="'+e.key+'">'+esc(data.cards[e.key][0])+' · '+e.key+'</option>').join('');
 dialog('<h2>Сравнение эффектов</h2>'+['left','right'].map(k=>'<select id="'+k+'" onchange="pair08()">'+opts+'</select>').join('')+'<div id="pair"></div>');
 by('right').selectedIndex=1;pair08()
}
function pair08(){
 const pair=['left','right'].map(k=>state.stats.effects.find(x=>x.key===by(k).value));
 if(!pair.every(Boolean)||pair[0]===pair[1]){by('pair').textContent='Выберите два разных эффекта';return}
 const same=pair[0].mask===pair[1].mask;
 by('pair').innerHTML=table(['Показатель',...pair.map(x=>x.key)],['Патентов',...data.criteria,'Покрытие',same?'Оценка по общим критериям':'Разный состав критериев'].map((k,i)=>'<tr><td>'+esc(k)+'</td>'+pair.map(x=>'<td>'+[x.count,...x.scores.map(fmt),Math.round(100*x.share)+'%',same?fmt(x.partial):'—'][i]+'</td>').join('')+'</tr>'))+pair.map(x=>'<h3>'+esc(data.cards[x.key][0])+'</h3>'+trend08(x)).join('')
}
async function boot(){
 const saved=(localStorage.getItem('v08weights')||'20,20,20,20,20').split(',');
 by('weights').innerHTML=Array.from({length:5},(_,i)=>'<label>К'+(i+1)+'<input type="number" min="0.001" max="100" step="any" value="'+(Number(saved[i])||20)+'" onchange="refresh()"></label>').join('')+'<button onclick="by(&quot;weights&quot;).querySelectorAll(&quot;input&quot;).forEach(e=>e.value=20);refresh()">Равные веса</button>';

 data=await api('init');
 by('nav').innerHTML=Object.entries(pages).map(([id,[label,,path]])=>`<button data-page="${id}" onclick="go('${id}')"><svg viewBox="0 0 24 24"><path d="${path}"/></svg>${label}</button>`).join('');
 chosen.add('RU2191942C2');samples();by('body').oninput=count;
 by('detail').addEventListener('close',()=>{dialogSeq++;stack=[]});
 go('analysis');models();await refresh();
 setInterval(()=>{if(state?.active)refresh()},2000)
}
boot()

