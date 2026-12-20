'use strict'
const $=s=>document.getElementById(s)
const esc=v=>String(v??'').replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]))
let state,me,view='review',selected='',timer,busy=false,last=''
const modal=$('modal')
let auditRequest=0, before=0
function toast(msg){
  const t=$('toast')
  ;(modal.open?modal:document.body).append(t)
  t.innerText=msg;t.hidden=false
  clearTimeout(timer);timer=setTimeout(()=>t.hidden=true,5500)
}
function signOut(){
  releasePreview();state=me=null;last='';tour.close();modal.close();view='review';auditRequest++
  observer.disconnect()
  for(const key of ['content','people','activity','actor','event','nav','summary','profile','account','navigate'])$(key).replaceChildren()
  $('find').value='';$('historyFilters').reset()
  $('signin').elements.password.value=''
  $('workspace').hidden=true;$('access').hidden=false;$('signin').hidden=false
}
async function api(route,body){
  const r=await fetch('/api/'+route,body?{method:'POST',headers:{'Content-Type':'application/json','X-Studio':'1'},body:JSON.stringify(body)}:{cache:'no-store'})
  const d=await r.json().catch(()=>({error:'Sem conexão com o Studio. Tente novamente.'}))
  if(r.status===401)signOut()
  if(!r.ok||d.error)throw Error(d.error||'Não foi possível concluir.')
  return d
}
function form(id,fn){
  const f=$(id)
  f.onsubmit=async ev=>{
    ev.preventDefault()
    if(f.dataset.busy)return
    const b=ev.submitter||f.querySelector('button')
    const original=b.textContent
    f.dataset.busy=1;b.disabled=true;b.textContent='Aguarde…'
    try{await fn(Object.fromEntries(new FormData(f)),f,ev.submitter?.value)}
    catch(e){toast(e.message)}
    finally{delete f.dataset.busy;b.disabled=false;b.textContent=original}
  }
}
async function login(info){
  me=info
  if(me.role==='admin')views.audit=[me.shared?'Histórico':'Equipe e histórico','M9 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21v-2a7 6 0 0 1 14 0v2M16 5a4 4 0 0 1 0 7m2 2a6 5 0 0 1 4 5v2']
  else delete views.audit
  $('signin').reset();$('signin').hidden=true
  $('access').hidden=true;$('workspace').hidden=false
  $('people').hidden=!!me.shared
  $('account').textContent=me.user+' ▾'
  await refresh(true)
  if(me===info&&state&&state.guideSeen===false&&!modal.open)tutorial()
}
form('signin',async d=>login(await api('login',d)))
function openBox(title,markup,wide=false){
  $('heading').textContent=title;$('body').innerHTML=markup
  modal.classList.toggle('wide',wide)
  if(!modal.open)modal.showModal()
  modal.scrollTop=0
}
$('close').onclick=()=>modal.close()
modal.onclose=()=>{releasePreview();selected='';$('body').replaceChildren();document.body.append($('toast'))}
$('account').onclick=()=>{
  openBox('Minha conta','<p>'+esc(me.user)+' · '+(me.role==='admin'?'Administração':'Edição')+'</p><button id="logout">Sair do Studio</button>')
  $('logout').onclick=async()=>{await api('logout',{});signOut()}
}
const views={
  review:['Para revisar','M3 4h18v16H3z M8 12l3 3 5-6'],
  queue:['Produção','M3 5h18M3 12h12M3 19h7M18 10l4 3-4 3z'],
  files:['Envios','M2 5h8l2 3h10v12H2z M12 17v-6m-3 3 3-3 3 3'],
  all:['Biblioteca','M3 4h7v7H3zM14 4h7v7h-7zM3 15h7v6H3zM14 15h7v6h-7z'],
  agenda:['Calendário','M3 5h18v16H3z M3 10h18M8 3v5M16 3v5'],
  live:['Publicados','M21 12a9 9 0 1 0-9 9M9 12l3 3 9-10']
}
const lessons=[
  ['review','01','Comece pela revisão','Em <b>Para revisar</b>, filtre por perfil e abra o vídeo. Assista com som e confira a frase de abertura, o ritmo da voz e a chamada final.','Para a sua primeira edição, escolha um vídeo pronto. Você pode baixar o arquivo sem mudar o original.'],
  ['files','02','Envie um vídeo','Em <b>Enviar vídeo</b>, escolha o perfil e o arquivo. Depois, abra o original em <b>Envios</b>.','A criação do zero depende de um motor de produção conectado.'],
  ['all','03','Dirija a edição','Em <b>Editor IA</b>, use <b>Pedir sugestão</b> para conversar ou <b>Gerar versão</b> para editar. Em <b>Ajustes</b>, altere a headline, corte, enquadramento, velocidade e áudio.','Experimente “Reduza o volume em 2 dB”. A velocidade muda a voz e a imagem juntas.'],
  ['queue','04','Acompanhe o pedido','Abra <b>Produção</b> para ver o andamento, a causa de uma falha e a próxima ação. Se o editor desconectar, o pedido fica na fila até o notebook voltar.','Evite enviar o mesmo pedido de novo. Quando estiver pronto, abra a nova versão e compare com o original.'],
  ['agenda','05','Aprove só a versão final','Em <b>Legenda</b>, salve o texto do post. Abra <b>Aprovar</b>, confira o perfil e o horário de Brasília e marque a confirmação. <b>Aprovar e simular</b> registra uma simulação no calendário.','Confira o agendamento em Calendário sem publicar. Para rever este guia, use Como usar o Studio no menu.']
]
const tour=document.createElement('dialog')
tour.id='tour'
tour.setAttribute('aria-labelledby','tourTitle')
document.body.append(tour)
function tutorial(){
  if(!me||!state||tour.open)return
  let step=0
  const owner=me
  const render=()=>{
    let [section,num,title,lesson,tip]=lessons[step]
    if(state.official&&step===1)tip='Em Criar vídeo, envie o tema ao editor do notebook. Cada versão volta para revisão.'
    if(state.official&&step===4){
      lesson='Revise imagem, voz e legenda. Se a versão veio de Envios, prepare-a para revisão. Em <b>Aprovar</b>, confira o perfil e o horário de Brasília.'
      tip='Aprovar e agendar libera a publicação real. Em caso de envio em verificação, aguarde a conferência e não repita o pedido.'
    }
    const end=step===lessons.length-1
    tour.innerHTML=`<div class="tourHead"><span>GUIA DO STUDIO</span><button id="skipTour">Pular guia</button></div>
    <div class="tourBody" aria-live="polite" aria-atomic="true">
      <div class="tourProgress" aria-hidden="true">${lessons.map((_,i)=>'<i class="'+(i<=step?'past':'')+'"></i>').join('')}</div>
      <div class="tourStep"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="${views[section][1]}"/></svg> PASSO ${num} DE 05</div>
      <h2 id="tourTitle" tabindex="-1">${title}</h2>
      <p>${lesson}</p><div class="tourTip">${tip}</div>
    </div>
    <div class="tourFoot"><button id="backTour" ${step?'':'hidden'}>Voltar</button><button id="nextTour" class="primary">${end?'Concluir guia':'Próximo →'}</button></div>`
    $('backTour').onclick=()=>{step--;render()}
    $('nextTour').onclick=()=>{if(end)finish('completed');else{step++;render()}}
    $('skipTour').onclick=()=>finish('skipped')
    if(!tour.open)tour.showModal()
    tour.scrollTop=0
    $('tourTitle').focus({preventScroll:true})
  }
  const finish=async action=>{
    if(owner!==me||!tour.open)return
    tour.close()
    if(state.guideSeen)return
    state.guideSeen=true
    try{await api('tutorial',{action})}
    catch{if(owner===me)toast('Não foi possível salvar o progresso. O guia poderá aparecer novamente.')}
  }
  tour.oncancel=ev=>{ev.preventDefault();finish('skipped')}
  render()
}
function options(all){
  return (all?`<option value="all">${all}</option>`:'')+Object.entries(state.profiles).map(([k,v])=>`<option value="${esc(k)}">${esc(v)}</option>`).join('')
}
function nav(){
  $('nav').innerHTML=Object.entries(views).map(([k,[name,path]])=>`<button data-view="${k}" class="${view===k?'selected':''}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"><path d="${path}"/></svg>${name}</button>`).join('')
  $('nav').insertAdjacentHTML('beforeend','<button type="button" id="showTour"><svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="9"/><path d="M9 10a3 3 0 1 1 5 2.2c-1 .7-2 .9-2 2.3M12 16v2"/></svg>Como usar o Studio</button>')
  $('showTour').onclick=tutorial
  $('sourceCode').hidden=!state.sourceAvailable
  $('installInfo').textContent=state.remoteMedia
    ? (state.partSize?'Acervo · '+Math.ceil(state.storageUsed/1e6)+' de '+Math.floor(state.storageLimit/1e6)+' MB':'Vídeos compartilhados')+' · Edição no notebook · A agenda simula publicações.'
    : 'Mídia local · A agenda simula publicações.'
  $('historyOrigin').hidden=!state.official
  if(state.official)$('installInfo').textContent='Agenda oficial · Horários de Brasília · Envios na nuvem '+Math.ceil(state.storageUsed/1e6)+' de '+Math.floor(state.storageLimit/1e6)+' MB'
  $('title').textContent=views[view][0]
  const audit=view==='audit'
  $('section').textContent=audit?'ADMINISTRAÇÃO':'VÍDEOS'
  document.querySelectorAll('.filters,.actions,#content,#summary').forEach(el=>el.hidden=audit)
  $('team').hidden=!audit
  const active=document.querySelector('nav .selected')
  active.setAttribute('aria-current','page')
  $('navigate').innerHTML=Object.entries(views).map(([k,[name]])=>'<option value="'+k+'">'+esc(name)+'</option>').join('')
  $('navigate').add(new Option('Como usar o Studio','tour'))
  $('navigate').value=view
}
function go(k){
  modal.close();last='';window.scrollTo(0,0);view=k;$('find').value='';$('profile').value='all';nav();paint()
}
$('navigate').onchange=e=>{
  if(e.target.value==='tour'){e.target.value=view;tutorial()}
  else go(e.target.value)
}
$('summary').onclick=$('nav').onclick=e=>{let b=e.target.closest('[data-view]');if(b)go(b.dataset.view)}
function date(s){
  return s?`${s.slice(8,10)}/${s.slice(5,7)} · ${s.slice(11,16)}`:'Sem data'
}
function item(id){return [...state.items,...state.uploads,...(state.samples||[])].find(x=>x.id===id)}
const badge={revisar:'Revisão',postado:'Publicado',arquivado:'Arquivo',aprovado:'Aprovado'}
const label=v=>v.titulo||v.name||v.title||v.prompt
function profile(v){return state.profiles[v.boneco||v.profile]||"Amostra"}
function card(v){
  const when=v.status==='aprovado'?v.agendado_para:v.postado_em||v.criado_em||v.stamp
  return `<button class="card" data-open="${esc(v.id)}"><span class="poster"><video playsinline muted preload="none" data-key="${esc(v.id)}"></video>
  <span class="status ${v.status==='postado'?'done':''}">${v.sample?'Amostra':v.pendingCheck?'Verificar envio':badge[v.status]||'Original'}</span><span class="play">▶</span></span>
  <span class="info"><span>${esc(profile(v))} · ${v.versao?'V'+v.versao:'Envio'}</span><strong>${esc(label(v))}</strong><span class="meta">${date(when)}</span></span></button>`
}
const queueJobs=()=>[...state.jobs,...(state.recovery||[])]
function job(j){
  return `<article class="job"><div class="row between"><b>${esc(profile(j))} · ${date(j.stamp)}</b><span class="status ${j.stage==='Pronto'?'done':''}">${esc(j.stage)}</span></div>
  <span>${esc(j.prompt)}</span><p>${esc(j.answer||(state.online?'Aguardando o editor…':'A produção continua quando o notebook conectar.'))}</p>
  <div class="row">${j.result||j.source?`<button data-open="${esc(j.result||j.source)}">${j.result?'Ver nova versão':'Abrir original'}</button>`:''}
  ${j.next?'<span class="quiet">'+(j.next<=state.clock?'Aguardando o editor disponível':'Próxima análise em '+esc(date(j.next))+' (Brasília)')+'</span>':''}
  ${!j.automatic&&['Pausado','Aguardando'].includes(j.stage)?`<button data-retry="${esc(j.id)}">Tentar novamente</button>`:''}
  <span class="quiet">${esc(j.author)} · ${j.attempt} tentativa(s)</span></div></article>`
}
const observer=new IntersectionObserver(es=>es.forEach(x=>{
  if(x.isIntersecting){
    let v=x.target;v.preload='metadata';v.src='/api/media/'+v.dataset.key+'?poster=1#t=0.55';observer.unobserve(v)
  }
}),{rootMargin:'100px'})
function paint(){
  if(!state)return
  if(view==='audit'){
    if(!last){last='audit';loadAudit()}
    return
  }
  renderSummary()
  const filter=$('profile').value,q=$('find').value.toLowerCase()
  let list=(view==='queue'?queueJobs():view==='files'?state.uploads.concat(state.samples||[]):state.items).filter(v=>
    (filter==='all'||(v.boneco||v.profile)===filter)&&(label(v)+' '+profile(v)).toLowerCase().includes(q))
  if(view==='review')list=list.filter(forReview)
  if(view==='live')list=list.filter(v=>v.status==='postado')
  if(view==='agenda')list=list.filter(v=>v.status==='aprovado').sort((a,b)=>(a.agendado_para||'').localeCompare(b.agendado_para||''))
  if(view==='queue')list.sort((a,b)=>(a.stage==='Pronto')-(b.stage==='Pronto'))
  const sign=JSON.stringify([view,list,state.online])
  if(last===sign)return
  last=sign
  observer.disconnect()
  $('total').textContent=list.length+(list.length===1?' item':' itens')
  $('content').innerHTML=list.length?(view==='queue'?list.map(job).join(''):`<section class="grid">${list.map(card).join('')}</section>`):
    `<div class="empty"><h2>${view==='agenda'?'Nenhum vídeo agendado':'Nenhum item aqui'}</h2><p>${view==='agenda'?(state.official?'As aprovações vão aparecer aqui.':'Aprove uma versão para testar o calendário.'):'Envie um vídeo, crie um pedido ou ajuste os filtros.'}</p></div>`
  document.querySelectorAll('[data-key]').forEach(v=>observer.observe(v))
}
$('find').oninput=paint;$('profile').onchange=paint
async function refresh(first=false){
  if(!me)return
  if(busy){await new Promise(done=>setTimeout(done,160));return refresh(first)}
  busy=true
  try{
    state=await api('state')
    if(first||!$('profile').options.length){$('profile').innerHTML=options('Todos os perfis');nav()}
    $('online').textContent=state.online?(state.assisted?'Editor e IA conectados':'Ajustes locais conectados'):'Editor desconectado'
    $('online').classList.toggle('on',state.online)
    if(state.official){
      $('online').textContent=state.archiveOnline?(state.online?'Editores conectados':'Editor do acervo conectado'):'Editor do acervo desconectado'
      $('online').classList.toggle('on',state.archiveOnline)
    }
    $('online').title=$('online').textContent
    paint();messages()
  }catch(e){$('online').textContent='Sem conexão';$('online').classList.remove('on');if(first)toast(e.message)}
  finally{busy=false}
}
function send(d){return api('job',{id:crypto.randomUUID(),...d})}
$('create').onclick=()=>{
  if(!state)return
  if(state.official){
    openBox('Criar vídeo',`<form id="new"><label>Perfil<select name="profile">${options('Todos os perfis')}</select></label>
      <label>Tema e direção<textarea name="prompt" maxlength="1800" rows="6" required placeholder="O que contar, como começar e qual é a chamada final?"></textarea></label>
      <p>O roteiro usa a assinatura do editor e a narração consome a franquia de voz. O resultado vai para revisão.</p>
      <button class="primary">Enviar para produção</button></form>`)
    $('new').elements.profile.value=$('profile').value==='all'?Object.keys(state.profiles)[0]:$('profile').value
    form('new',async d=>{await send({...d,kind:'create'});await refresh();go('queue')})
    return
  }
  openBox('Criar vídeo','<p>Criação do zero requer um motor de produção instalado. Você já pode enviar um vídeo e pedir ajustes.</p><button id="startUpload">Enviar vídeo</button>')
  $('startUpload').onclick=()=>{$('upload').click()}
}
$('upload').onclick=()=>{
  if(!state)return
  openBox('Enviar vídeo',`<form id="up"><label>Perfil<select name="profile">${options()}</select></label>
    <label>Arquivo MP4 ou MOV · até 280 MB<input type="file" accept=".mp4,.mov" name="file" required></label>
    <p>Até 10 minutos e 4K. O original fica em Envios. Abra o vídeo para pedir uma edição.</p>
    <progress id="progress" hidden max="100"></progress><button class="primary">Enviar para a biblioteca</button></form>`)
  if($('profile').value!=='all')$('up').elements.profile.value=$('profile').value
  form('up',async d=>{
    if(d.file.size>280*1024*1024)throw Error('Escolha um vídeo de até 280 MB.')
    const progress=$('progress');progress.hidden=false
    const grant=await api('uploads',{profile:d.profile,name:d.file.name,size:d.file.size})
    let receipt
    for(const [index,url] of (grant.parts||[grant.url]).entries()){
      const off=index*(grant.chunk||0)
      const part=grant.parts?d.file.slice(off,off+grant.chunk,'video/mp4'):d.file
      const send=()=>new Promise((resolve,reject)=>{
        const xhr=new XMLHttpRequest()
        xhr.open('PUT',url)
        xhr.responseType='json'
        xhr.timeout=240000
        xhr.ontimeout=()=>reject(Error('Tempo de envio esgotado.'))
        xhr.upload.onprogress=e=>progress.value=100*(off+e.loaded)/d.file.size
        xhr.onload=()=>xhr.status>=200&&xhr.status<300?resolve(xhr.response):reject(Error(xhr.response?.message||xhr.response?.error||'Arquivo não aceito.'))
        xhr.onerror=()=>reject(Error('Envio interrompido. Tente novamente.'))
        xhr.setRequestHeader('Content-Type',grant.parts?'video/mp4':'application/octet-stream')
        xhr.send(part)
      })
      if(!grant.parts)receipt=(await send())?.receipt
      else for(let attempt=0;attempt<3;attempt++){
        try{await send();break}
        catch(error){
          const saved=await api('check-part',{ticket:grant.ticket,index}).catch(()=>null)
          if(saved){
            const digest=await crypto.subtle.digest('SHA-256',await part.arrayBuffer())
            const hex=Array.from(new Uint8Array(digest),n=>n.toString(16).padStart(2,'0')).join('')
            if(saved.sha!==hex)throw Error('Parte inconsistente. Selecione o arquivo novamente.')
            break
          }
          if(attempt===2||!me)throw error
          await new Promise(resolve=>setTimeout(resolve,1000*(attempt+1)))
        }
      }
    }
    if(grant.parts){
      const b=$('up')?.querySelector('button')
      if(b)b.textContent='Conferindo vídeo…'
      receipt=(await api('confirm-transfer',{ticket:grant.ticket})).receipt
    }
    const result=await api('uploads/finish',{receipt})
    await refresh();view='files';$('profile').value='all';$('find').value='';nav();paint();editor(result.id)
  })
}
document.addEventListener('click',async ev=>{
  const b=ev.target.closest('[data-open],[data-retry]')
  if(!b)return
  try{
    if(b.dataset.open)editor(b.dataset.open)
    else{await api('retry/'+b.dataset.retry,{catalog:state.jobs.some(j=>j.id===b.dataset.retry&&j.catalog)});await refresh();toast('Pedido na fila.')}
  }catch(e){toast(e.message)}
})
let previewURL='',pendingPreview=null
function releasePreview(){
  pendingPreview?.abort()
  pendingPreview=null
  if(previewURL)URL.revokeObjectURL(previewURL)
  previewURL=''
}
async function assemble(id){
  const task=pendingPreview=new AbortController()
  const player=modal.querySelector('video.player')
  const download=modal.querySelector('[data-download]')
  const progress=modal.querySelector('[data-loading]')
  try{
    const list=await api('parts/'+encodeURIComponent(id))
    const blocks=[]
    for(const [index,url] of list.parts.entries()){
      if(task.signal.aborted)return
      progress.textContent='Carregando vídeo · '+(index+1)+' de '+list.parts.length
      const response=await fetch(url,{signal:task.signal,referrerPolicy:'no-referrer'})
      if(!response.ok)throw Error('Não foi possível abrir o vídeo.')
      blocks.push(await response.blob())
    }
    if(task.signal.aborted)return
    const video=new Blob(blocks,{type:'video/mp4'})
    if(video.size!==list.size)throw Error('Transferência incompleta. Abra o vídeo novamente.')
    previewURL=URL.createObjectURL(video)
    player.src=previewURL
    download.href=previewURL
    download.download='studio-'+id+'.mp4'
    download.hidden=false
    progress.hidden=true
  }catch(e){if(!task.signal.aborted)progress.textContent='Falha ao baixar. Reabra o vídeo para tentar novamente.'}
}
function editor(id){
  const v=item(id)
  if(!v)return toast('Atualize o acervo para abrir a versão.')
  api('view/'+encodeURIComponent(id),{}).catch(e=>toast(e.message))
  releasePreview()
  const multi=state.partSize>0&&v.size_bytes>state.partSize
  selected=id
  openBox(`${profile(v)} · ${v.versao?'Versão '+v.versao:'Original'}`,`<div class="split">
    <section class="left"><video class="player" ${multi?'':'src="/api/media/'+esc(id)+'"'} controls playsinline preload="metadata"></video><div class="row">
    ${multi?'<span data-loading>Carregando vídeo…</span><a data-download class="button" hidden>↓ Baixar vídeo</a>':'<a class="button" href="/api/media/'+esc(id)+'?download=1">↓ Baixar vídeo</a>'}
    ${item(v.studio_parent)?`<button data-open="${esc(v.studio_parent)}">Ver original</button>`:''}
    ${/^https:\/\/(www\.)?instagram\.com\//.test(v.link)?`<a href="${esc(v.link)}" target="_blank" rel="noopener noreferrer">Ver no Instagram</a>`:''}</div>
    <p>Se o navegador não reproduzir o formato, baixe o original.</p></section>
    <div class="stack"><h2>${esc(label(v))}</h2>
    <div class="tabs">${['Editor IA','Ajustes',...(v.status?['Legenda']:[]),...(v.status==='revisar'&&!v.sample&&!v.hold?[state.official&&!v.catalog?'Preparar':'Aprovar']:[])].map(t=>`<button data-tab="${t}">${t}</button>`).join('')}</div>
    <div id="tool"></div></div></div>`,true)
  document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>tab(b.dataset.tab))
  if(v.sample){
    modal.querySelector('.tabs').replaceChildren()
    $('tool').textContent='Amostra de teste preservada. Disponível apenas para assistir e baixar.'
  }else tab(v.pendingCheck?'Legenda':'Editor IA')
  if(multi)assemble(id)
}
function messages(){
  if(!$('messages')||!selected)return
  const box=$('messages')
  const jobs=state.jobs.filter(j=>j.source===selected).reverse()
  const key=JSON.stringify(jobs)
  if(box.dataset.items===key)return
  box.dataset.items=key
  box.innerHTML=jobs.length?jobs.map(j=>`<div class="bubble mine">${esc(j.prompt)}</div><div class="bubble"><small>${esc(j.stage)}</small>${esc(j.answer||(state.online?'Preparando seu pedido…':'O pedido aguarda o notebook.'))}
   ${j.result?`<button data-open="${esc(j.result)}">Ver versão editada →</button>`:''}</div>`).join(''):
   '<p>Peça sugestões de abertura, uma nova headline ou uma análise dos quadros. Para alterar o arquivo, descreva a mudança e escolha <b>Gerar versão</b>.</p>'
  box.scrollTop=box.scrollHeight
}
function tab(t){
  const v=item(selected)
  if(!v)return
  document.querySelectorAll('[data-tab]').forEach(b=>b.classList.toggle('active',b.dataset.tab===t))
  const tool=$('tool')
  if(t==='Editor IA'){
    tool.innerHTML=`<form id="chat"><div id="messages"></div><label>Mensagem para o editor<textarea name="prompt" required maxlength="1900" rows="4" placeholder="Troque a headline para duas linhas e acelere a fala e a imagem para 1,1x."></textarea></label>
    <div class="row"><button value="chat">Pedir sugestão</button><button value="edit" class="primary">Gerar versão</button></div>
    <p>${state.official?'O original permanece salvo. Cada nova versão exige revisão.':'O vídeo original fica salvo. A agenda é simulada.'}</p></form>`
    if(v.catalog?!state.archiveOnline:!state.assisted){
      tool.querySelector('form p').textContent='A análise por IA aguarda conexão com a assinatura do notebook. Para corte, volume e velocidade, use Ajustes.'
    }
    messages()
    form('chat',async(d,f,kind)=>{
      await send({...d,source:v.id,kind:kind||'chat'})
      f.reset();toast('Pedido recebido pelo Studio.');await refresh()
    })
  }else if(t==='Ajustes'){
    tool.innerHTML=`<form id="adjust"><label>Headline · linha 1<input name="a" maxlength="24" placeholder="Manter atual"></label>
      <label>Linha 2<input name="b" maxlength="24" placeholder="Manter atual"></label>
      <label>Enquadramento<select name="format"><option value="">Manter original</option><option value="vertical">Vertical · preencher 9:16</option><option value="completo">Vertical · sem cortar</option></select></label>
      <div class="row"><label>Início em segundos<input name="start" type="number" step="0.1" min="0" max="600"></label><label>Fim em segundos<input name="end" type="number" step="0.1" min="0" max="600"></label></div>
      <div class="row"><label>Velocidade<select name="speed">${[1,.9,1.05,1.1,1.15,1.2,1.25].map(n=>`<option value="${n}">${String(n).replace('.',',')}x</option>`).join('')}</select></label>
      <label>Som geral (dB)<input type="number" min="-15" max="4" value="0" name="gain"></label>
      ${v.catalog?'<label>Música separada (dB)<input type="number" min="-15" max="4" value="0" name="music"></label>':''}
      <p>A velocidade altera voz e imagem juntas. O volume geral afeta todas as faixas.</p>
      <button class="primary">Gerar nova versão</button></form>`
    form('adjust',async d=>{
      if(Boolean(d.a)!==Boolean(d.b))throw Error('Preencha as duas linhas da headline.')
      const edits=[d.a&&`Substitua a headline exatamente por “${d.a}” na primeira linha e “${d.b}” na segunda.`,d.format&&`Modelo ${d.format}.`,+d.start&&`Início ${d.start}s.`,+d.end&&`Fim ${d.end}s.`,+d.speed!==1&&`Velocidade ${d.speed}x.`,+d.gain&&`Som geral ${d.gain} dB.`,+d.music&&`Somente música ${d.music} dB.`].filter(Boolean)
      if(!edits.length)throw Error('Escolha pelo menos uma mudança.')
      await send({source:v.id,kind:'edit',prompt:edits.join(' '),plan:{headline:d.a?[d.a,d.b]:[],modelo:d.format||'original',inicio:+d.start,fim:+d.end,velocidade:+d.speed,volume_db:+d.gain}})
      tab('Editor IA');await refresh()
    })
  }else if(t==='Legenda'){
    tool.innerHTML=`${v.pendingCheck?'<p role="alert">Envio em verificação. A publicação ainda não foi confirmada. Não reenvie este vídeo.</p>':''}<form id="legend"><label>Texto da publicação<textarea name="caption" rows="12" required maxlength="4000" ${v.status==='revisar'?'':'readonly'}>${esc(v.legenda)}</textarea></label>
    ${v.status==='revisar'?'<button class="primary">Salvar legenda</button>':'<p>Somente leitura para preservar o histórico e o calendário.</p>'}</form>`
    form('legend',async d=>{await api('caption/'+v.id,{...d,previous:v.legenda});await refresh();tab(t);toast('Legenda salva.')})
  }else{
    if(t==='Preparar'){
      tool.innerHTML=`<form id="prepare"><p>Leve esta versão para o acervo de ${esc(profile(v))}. A publicação só será liberada após a aprovação no calendário.</p><button class="primary">Preparar para revisão</button></form>`
      form('prepare',async()=>{
        const r=await api('prepare/'+v.id,{confirm:v.id,previous:v.legenda})
        await refresh();editor(r.id);tab('Legenda')
      })
      return
    }
    const slot=state.slots[v.boneco]
    tool.innerHTML=`<form id="approve"><p>${state.official?'Liberar publicação automática em':'Simular agendamento para'} <b>${esc(state.handles[v.boneco]||profile(v))}</b>.</p>
    <div class="bubble">${esc(v.legenda||'Cadastre a legenda antes de aprovar.')}</div>
    <label>Data e hora de Brasília<input type="datetime-local" name="when" required min="${state.clock.replace(' ','T')}" value="${slot?slot.replace(' ','T'):''}"></label>
    <label><span><input type="checkbox" required> Conferi o perfil, o vídeo e a legenda.</span></label>
    ${state.approvalLock?'<label>Senha de aprovação<input name="approvalPassword" type="password" autocomplete="off" required></label>':''}
    <button class="primary">${state.official?'Aprovar e agendar':'Aprovar e simular'}</button></form>`
    form('approve',async d=>{
      await api('approve/'+v.id,{...d,live:!!v.catalog,revision:v.revision,version:v.versao,profile:v.boneco,confirm:v.id,previous:v.legenda})
      await refresh();go('agenda');toast((state.official?'Agendado para ':'Simulação salva para ')+date(d.when))
    })
  }
}
setInterval(()=>{if(!document.hidden)refresh()},10000)
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()})
function forReview(v){
  return v.status==='revisar'&&!v.sample
}
function renderSummary(){
  const counts=[
    ['review','Em revisão',state.items.filter(forReview).length],
    ['queue','Pedidos em aberto',queueJobs().filter(j=>j.stage!=='Pronto').length],
    ['agenda','Agendados',state.items.filter(v=>v.status==='aprovado').length],
    ['live','Publicados',state.items.filter(v=>v.status==='postado').length]
  ]
  const key=JSON.stringify([counts,view])
  if($('summary').dataset.key===key&&$('summary').childElementCount)return
  $('summary').dataset.key=key
  $('summary').innerHTML=counts.map(([k,title,n])=>
    `<button data-view="${k}" aria-pressed="${k===view}"><span>${title}</span><b>${n}</b></button>`).join('')
}
function populate(name,all,values){
  const el=$(name), previous=el.value
  el.innerHTML=`<option value="">${all}</option>`+values.map(v=>`<option value="${esc(v)}">${esc(v)}</option>`).join('')
  if(values.includes(previous))el.value=previous
}
async function loadAudit(older=false){
  if(me?.role!=='admin'||view!=='audit')return
  const request=++auditRequest, q=new URLSearchParams(new FormData($('historyFilters')))
  if(older)q.set('before',before)
  else $('activity').textContent='Carregando histórico…'
  $('more').hidden=true
  try{
    const r=await api('admin/activity?'+q)
    if(request!==auditRequest||view!=='audit')return
    $('people').innerHTML=r.people.map(p=>`<article>
      <span class="avatar">${esc(p.login.slice(0,2).toUpperCase())}</span>
      <div><b>${esc(p.login)}</b><span>${p.role==='admin'?'Administrador':'Editor'}</span></div>
      <small>${!p.active?'Inativo':p.last_login?'Entrou em '+esc(date(p.last_login)):'Conta ativa'}</small></article>`).join('')
    populate('actor','Todos os usuários',r.actors)
    populate('event','Todas as ações',r.events)
    if(!older)$('activity').replaceChildren()
    const rows=r.entries.map(e=>`<article><time>${esc(date(e.stamp))}${esc(e.stamp.slice(16))}</time><b>${esc(e.actor)}</b><div>
      <strong>${esc(e.event)}</strong><span>${esc(e.detail)}</span></div><code>${esc(e.item)}</code></article>`)
    $('activity').insertAdjacentHTML('beforeend',rows.join(''))
    if(!$('activity').childElementCount)$('activity').textContent='Nenhum registro para estes filtros.'
    if(r.entries.length)before=r.entries.at(-1).id
    $('more').hidden=!r.more
  }catch(e){if(request===auditRequest)$('activity').textContent=e.message}
}
$('historyFilters').onchange=e=>{
  if(e.target.name==='origin'){$('actor').value='';$('event').value=''}
  loadAudit()
}
$('historyFilters').onsubmit=e=>{e.preventDefault();loadAudit()}
$('historyFilters').onreset=()=>setTimeout(()=>loadAudit(),0)
$('more').onclick=()=>loadAudit(true)
api('me').then(login).catch(()=>signOut())
