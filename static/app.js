'use strict';
(()=>{
const $=s=>document.querySelector(s);
const paths={
 home:'<path d="M3 10.2 12 3l9 7.2v9.3A1.5 1.5 0 0 1 19.5 21h-5v-6.5h-5V21h-5A1.5 1.5 0 0 1 3 19.5Z"/>',
 eye:'<path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3.2"/>',
 eyeOff:'<path d="M3 3l18 18M10 5.2A11 11 0 0 1 22 12a14 14 0 0 1-3 4M6 6.6A14 14 0 0 0 2 12s3 7 10 7a11 11 0 0 0 5-1.2M10 10a3 3 0 0 0 4 4"/>',
 sms:'<rect x="2.2" y="4.5" width="19.6" height="15" rx="3"/><path d="m3.5 7 8.5 6 8.5-6"/>',
 call:'<path d="m6 3 3 5-2 2q2 5 7 7l2-2 5 3q-1 5-6 3C9 19 5 15 3 9q-2-5 3-6Z"/>',
 right:'<path d="M4 12h16m-6-6 6 6-6 6"/>',
 next:'<path d="m9 6 6 6-6 6"/>',
 upRight:'<path d="M5 19 19 5M6 5h13v13"/>',
 spark:'<path fill="currentColor" stroke="none" d="M10 3C11.5 10 12 10.5 19 12C12 13.5 11.5 14 10 21C8.5 14 8 13.5 1 12C8 10.5 8.5 10 10 3ZM19 0C19.8 4 20 4.2 24 5C20 5.8 19.8 6 19 10C18.2 6 18 5.8 14 5C18 4.2 18.2 4 19 0ZM19 15Q19.7 18.3 23 19Q19.7 19.7 19 23Q18.3 19.7 15 19Q18.3 18.3 19 15Z"/>',
 battery:'<rect x="2" y="7" width="18" height="10" rx="2"/><path d="M22 11v2"/><path fill="currentColor" d="M5 10h12v4H5Z"/>',
 profile:'<circle cx="12" cy="8" r="4"/><path d="M4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1"/>',
 chat:'<path d="M20.8 11.4a8.7 8.7 0 0 1-9 8.6 10 10 0 0 1-4-.8l-4.7 1.5 1.3-4.4a8.3 8.3 0 0 1-1.5-4.9 8.8 8.8 0 0 1 9-8.3 8.7 8.7 0 0 1 8.9 8.3Z"/><path d="M8.5 10h7m-7 3.5h4"/>',
 layers:'<path d="m2 7.2 10-5 10 5-10 5ZM2 12l10 5 10-5M2 17l10 5 10-5"/>',
 support:'<path d="M3 14v-2a9 9 0 0 1 18 0v3a5.5 5.5 0 0 1-5.5 5.5H13M5 11h1a1.5 1.5 0 0 1 1.5 1.5v4A1.5 1.5 0 0 1 6 18H5a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2Zm14 0h-1a1.5 1.5 0 0 0-1.5 1.5v4A1.5 1.5 0 0 0 18 18h1a2 2 0 0 0 2-2v-3a2 2 0 0 0-2-2Z"/>',
 history:'<path d="M3.5 10a8.8 8.8 0 1 1 2 8M3 5v5.4h5.4M12 7.5v5l3.3 2"/>',
 down:'<path d="m6 9 6 6 6-6"/>',plus:'<path d="M5 12h14M12 5v14"/>',close:'<path d="M5 5l14 14M19 5 5 19"/>',
 mic:'<rect x="8.5" y="2" width="7" height="13" rx="3.5"/><path d="M5 11.3a7 7 0 0 0 14 0M12 18.5v3.3"/>',
 send:'<path d="M20.6 3.1 3.3 9.4a1.1 1.1 0 0 0 0 2.1l6.9 2.1 2.4 7a1 1 0 0 0 2 .1l6.8-16.6q.5-1.4-.8-1Z"/><path d="M10.3 13.6 21 3.5"/>',
 shield:'<path d="M12 2.2c2.8 2.1 5.5 3 8.1 3.2v6c0 4.9-3.2 8.2-8.1 10.4-4.9-2.2-8.1-5.5-8.1-10.4v-6C6.5 5.2 9.2 4.3 12 2.2Z"/><path d="m8.6 11.9 2.3 2.3 4.9-5"/>',
 edit:'<path d="M12 4H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h13a2 2 0 0 0 2-2v-7M10 11l8.3-8.3a2.1 2.1 0 0 1 3 3L13 14l-4 1Z"/>',
 copy:'<rect x="8" y="8" width="13" height="13" rx="3"/><path d="M5 16a2 2 0 0 1-2-2V6a3 3 0 0 1 3-3h8a2 2 0 0 1 2 2"/>',
 check:'<path d="m5 12 4 4 10-10"/>',book:'<path d="M12 6Q8 3 2 4v15q6-1 10 2 4-3 10-2V4Q16 3 12 6Zm0 0v15"/>',
 sim:'<path d="M4 5a2 2 0 0 1 2-2h8l6 6v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2ZM8 12h8v5H8Z"/>',
 phone:'<rect x="5.5" y="2" width="13" height="20" rx="3"/><path d="M11 18.5h2"/>',
 wallet:'<path d="M19 8V4.5A1.5 1.5 0 0 0 17 3L5 6q-2 .5-2 3v9a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-8a2 2 0 0 0-2-2H4m17 4h-5a2 2 0 0 0 0 4h5"/>',
 globe:'<circle cx="12" cy="12" r="9.4"/><ellipse cx="12" cy="12" rx="4" ry="9.4"/><path d="M3 12h18"/>',
 trash:'<path d="M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7"/>',
 sliders:'<path d="M4 7h5m5 0h6M4 17h8m5 0h3"/><circle cx="11.5" cy="7" r="2.5"/><circle cx="14.5" cy="17" r="2.5"/>',
 clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
 cycle:'<path d="m18 3 3 4-4 3M3 10a9 9 0 0 1 17-3M6 21l-3-4 4-3m14 0a9 9 0 0 1-17 3"/>'
};
const avatarURL=document.querySelector('.floating img').getAttribute('src');
const icon=name=>'<svg viewBox="0 0 24 24" fill="none" aria-hidden="true" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">'+paths[name]+'</svg>';
document.querySelectorAll('[data-icon]').forEach(i=>i.innerHTML=icon(i.dataset.icon));
const esc=t=>String(t??'').replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]));
const amt=q=>(q/100).toFixed(q%100?2:0).replace('.',',')+' ₼';
const fmt=q=>(q/100).toFixed(2).replace('.',',')+' ₼';
const dialog=$('#drawer'),body=$('#drawbody'),stream=$('#stream'),input=$('#input'),page=$('#page');
const shortcuts=['İnternet paketlərini müqayisə et','Balansımı göstər','Tarifim nədir?','Rominq haqqında məlumat ver'];
const refreshBalance=shortcuts[1];
const refreshHint='Paket seçməzdən əvvəl balansı yenidən yoxlayın.';
const services=[
 ['layers','İnternet paketləri',shortcuts[0]],['wallet','Balans və pulqabı',shortcuts[1]],['sim','Cari tarif',shortcuts[2]],['globe','Rouminq',shortcuts[3]],['phone','Aktiv paketlər','Aktiv paketlərim'],['cycle','Yenilənməni necə dayandırım?','Paket yenilənməsin, amma qalan internetimi itirmək istəmirəm.'],['support','Operatorla necə əlaqə saxlayım?','Operatorla danışmaq istəyirəm']
];
const button=(cmd,title,ico='',cls='subtle')=>`<button data-act="${cmd}" class="${cls}">${ico?icon(ico):''}${esc(title)}</button>`;
const askButton=(msg,title,cls='chip',ico='')=>`<button data-q="${esc(msg)}" class="${cls}">${ico?icon(ico):''}${esc(title)}</button>`;
const chips=(arr=[])=>arr.length?`<div class="chips">${arr.map(x=>askButton(x,x)).join('')}</div>`:'';
const links=(items)=>'<div class="services">'+items.map(([i,label,msg])=>askButton(msg,label,'service',i)).join('')+'</div>';
$('#service-menu').innerHTML=links(services);
const refs=ids=>ids?.length?`<div class="refs">${icon('book')}${ids.map(s=>`<button data-source="${esc(s)}" title="${esc(HP.sources[s]?.title||s)}">${esc(s)}</button>`).join('')}</div>`:'';
let HP,seq=0,history=[],current,noticeTimer,recognition=null,busy=false;
const gateway=$('#gateway');
const defaultBudget=a=>Math.min(1200,a.mobile_q+a.wallet_q);
const limitOK=q=>q===null||(Number.isSafeInteger(q)&&q>=0);
const accountOK=a=>a && [a.mobile_q,a.wallet_q,a.version].every(q=>Number.isSafeInteger(q)&&q>=0) &&
 typeof a.tariff==='string' && ['active','outgoing_blocked'].includes(a.line_status) && typeof a.roaming_active==='boolean' &&
 Array.isArray(a.packs) && a.packs.every(p=>HP.packs.some(x=>x.id===p?.pack_id) &&
   Number.isInteger(p.used_pct)&&p.used_pct>=0&&p.used_pct<=100&&typeof p.auto_renew==='boolean');
function offerOK(result,prev){
 // Never present a confirmation for a different catalogue price or payment split.
 const success=result.kind==='success',o=result.offer,a=success?prev?.account:result.account;
 if(!o||!a||result.pending!==(result.kind==='quote')||(o.wallet&&!result.wallet_allowed))return false;
 const {choice}=planPackages({account:a,packs:HP.packs,budget:result.budget??o.price,days:'all',wallet:result.wallet_allowed,wallet_limit:result.wallet_limit,selected:o.id});
 if(!choice||!['id','days','gb','price','mobile','wallet'].every(k=>choice[k]===o[k]))return false;
 if(!success)return true;
 const after=result.account;
 return !prev.closed && prev.result.kind==='quote' && prev.result.offer.id===o.id &&
  after.version===a.version+1 && after.mobile_q===a.mobile_q-o.mobile && after.wallet_q===a.wallet_q-o.wallet &&
  after.packs.length===a.packs.length+1 && after.packs.at(-1).pack_id===o.id;
}
const randomId=()=>crypto.randomUUID?.() || Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
async function api(path,payload){
 const ctl=new AbortController(),alarm=setTimeout(()=>ctl.abort(),23000);
 try{
  const opts={signal:ctl.signal,credentials:'same-origin',cache:'no-store',redirect:'error',headers:{'Accept':'application/json'}};
  if(payload){opts.method='POST';opts.headers['Content-Type']='application/json';opts.body=JSON.stringify(payload)}
  const res=await fetch('/ui/'+path,opts);
  if(!res.ok){const err=new Error('UI service unavailable');err.status=res.status;throw err}
  return await res.json();
 }finally{clearTimeout(alarm)}
}
function lock(active){
 busy=active;
 for(const el of document.querySelectorAll('header,footer,.quick,.suggest,.feature,.portrait,.overview,#page,.threadtop'))el.inert=active;
 // Inert on the form ancestor can leave Chromium's textarea shadow tree uneditable.
 // Keep the next draft editable while the server responds. send() rejects repeats.
 for(const btn of document.querySelectorAll('#composer button'))btn.disabled=active;
 stream.setAttribute('aria-busy',String(active));
}

function clearMessage(){clearTimeout(noticeTimer);$('#snack').classList.remove('show')}
function message(txt){const n=$('#snack');n.textContent=txt;n.classList.add('show');clearTimeout(noticeTimer);noticeTimer=setTimeout(()=>n.classList.remove('show'),3700)}
async function newSession(fixture=current?.fixture||'split'){
 if(busy)return false;
 stopMic();close();lock(true);
 if(!current){gateway.hidden=false;gateway.classList.add('connecting');gateway.innerHTML='<span class="activity"></span> Sınaq hesabına qoşuluruq…'}
 try{
  if(!HP)HP=await api('config');
  if(!HP?.sources||!HP?.tariffs||!HP?.fixtures||!Array.isArray(HP.packs)||!HP.packs.length||
     !HP.packs.every(p=>typeof p?.id==='string'&&[p.gb,p.days,p.price].every(v=>Number.isSafeInteger(v)&&v>0)))throw Error('Config');
  if(HP.provider==='openai')$('#demo-mode').textContent='OpenAI sınağı';
  if(HP.provider==='offline')$('#demo-mode').textContent='Oflayn demo';
  const initial=await api('start',{fixture});
  if(typeof initial?.session!=='string'||!initial.session.trim()||!accountOK(initial.account))throw Error('Missing account');
  current={id:++seq,fixture,session:initial.session,account:initial.account,messages:[],draft:'',time:null,
           planner:{days:'all',budget:defaultBudget(initial.account),wallet:true,wallet_limit:null}};
  gateway.hidden=true;
  view('home');
  return true;
 }catch(e){
  if(!current)HP=null;
  if(!current){
   $('#home').hidden=true;$('#dock').hidden=true;gateway.hidden=false;
   gateway.innerHTML=`<div class="offline"><img src="${avatarURL}" alt=""><h2>Sınaq hesabı əlçatan deyil</h2>
    <p>${[403,404,405].includes(e.status)?'Bu serverdə veb-sınaq rejimi bağlı ola bilər.':'Hesab xidmətinə qoşula bilmədim.'} Məşq rejimini və hesab xidmətini yoxlayıb yenidən cəhd edin.</p>
    ${button('reconnect','Yenidən qoşul','cycle','primary')}</div>`;
  }else message('Yeni sınaq hesabı açıla bilmədi. Cari söhbət saxlanıldı.');
  return false;
 }finally{gateway.classList.remove('connecting');if(current)lock(false);else busy=false}
}
function draw(title,contents){
 $('#drawtitle').textContent=title;body.innerHTML=contents;
 if(!dialog.open)dialog.showModal();body.scrollTop=0;dialog.querySelector('.round').focus({preventScroll:true});
}
function close(){if(dialog.open)dialog.close()}
function resize(){input.style.height='auto';input.style.height=Math.min(114,input.scrollHeight)+'px';if(current)current.draft=input.value}

let hiddenAmounts=false;
function privacy(){
 hiddenAmounts=!hiddenAmounts;
 const el=$('#privacy');
 const label=hiddenAmounts?'Məbləğləri göstər':'Məbləğləri gizlət';
 el.setAttribute('aria-pressed',String(hiddenAmounts));
 el.setAttribute('aria-label',label);
 el.title=label;
 el.innerHTML=icon(hiddenAmounts?'eyeOff':'eye');
 showAmounts();
}
function showAmounts(){
 const a=current.account;
 $('#balance').textContent=hiddenAmounts?'••••':fmt(a.mobile_q);
 $('#purse').textContent=hiddenAmounts?'••••':fmt(a.wallet_q);
}
function tariff(){
 const id=current.account.tariff;
 draw('Cari tarif',`<div class="source"><h3>${esc(HP.tariffs[id])}</h3>
  <p>${esc(HP.sources[id]?.text || 'Tarif haqqında məlumatı Ayladan soruşun.')}</p></div>
  <div class="stack">${askButton(shortcuts[2],'Ayladan soruş','primary','chat')}${button('packs','İnternet paketləri','globe')}</div>`);
}
function dashboard(){
 const a=current.account;
 showAmounts();
 $('#planName').textContent=HP.tariffs[a.tariff]||a.tariff;
 // The fixture exposes tariff allowances, not remaining voice/SMS usage.
 // Hide any figure that cannot be read from this plan's own catalogue entry.
 const text=HP.sources[a.tariff]?.text||'';
 const amount=pattern=>text.match(pattern)?.[1];
 const quotas=[
  ['globe','İnternet',amount(/(\d+ (?:GB|MB))\b/)],
  ['call','Dəqiqə',amount(/(\d+(?: \d{3})?) ölkədaxili dəqiqə/)],
  ['sms','SMS',amount(/(\d+(?: \d{3})?) (?:ölkədaxili )?SMS/)]
 ];
 $('#allowances').innerHTML=quotas.filter(row=>row[2]).map(([name,title,value])=>
  `<button data-act="tariff"><i>${icon(name)}</i><span>${title}<b>${esc(value)}</b></span></button>`).join('');
 const active=a.packs.at(-1);
 const pack=active&&HP.packs.find(p=>p.id===active.pack_id);
 const usage=$('#usage');
 if(!pack){
  usage.innerHTML=`<i class="object globe"></i><strong>Aktiv əlavə paket yoxdur</strong>
   <p>${a.line_status==='active'?'Büdcənizə uyğun internet paketi seçin.':'Xəttiniz birtərəfli bağlıdır.'}</p>
   ${a.line_status==='active'?button('packs','Paket seç','layers','primary'):button('support','Dəstək','support','primary')}`;
  return;
 }
 usage.innerHTML=`<strong>${pack.gb} GB · ${pack.days} gün</strong>
   <p>${active.used_pct}% istifadə edilib · Yenilənmə ${active.auto_renew?'aktivdir':'bağlıdır'}</p>
   <progress aria-label="Son əlavə paketin istifadəsi" max="100" value="${active.used_pct}"></progress>
   ${button('account','Paketlərim ('+a.packs.length+')','layers','subtle')}`;
}

function view(mode){
 if(current.stale&&!current.outbox&&mode!=='thread'){mode='thread';message(refreshHint)}
 if(current.outbox && mode!=='thread'){mode='thread';message('Gözləyən sorğunu yoxlayın və ya yeni söhbət açın.')}
 close();stopMic();document.body.dataset.view=mode;
 document.querySelectorAll('nav button').forEach(el=>{
   if(el.dataset.act===(mode==='thread'?'chat':mode))el.setAttribute('aria-current','page');else el.removeAttribute('aria-current')
 });
 $('#home').hidden=mode!=='home';$('#thread').hidden=mode!=='thread';page.hidden=!['packs','support'].includes(mode);
 // Move the one composer only when switching between the landing page and chat.
 // The same node keeps its draft, speech controls and submit listener.
 const dock=$('#dock'),host=mode==='home'?$('#ask'):$('main');
 if(dock.parentNode!==host)host.append(dock);
 dock.hidden=!page.hidden;
 if(mode==='home')dashboard();
 if(mode==='packs')showPacks();
 if(mode==='support')showSupport();
 const latest=current.messages.at(-1),last=latest?.result,alert=$('#awaitingOffer');
 alert.hidden=mode!=='home'||last?.kind!=='quote'||!last.pending||!!latest.closed;
 if(!alert.hidden)alert.textContent=`${last.offer.gb} GB · ${amt(last.offer.price)} · Təsdiq gözləyən təklifə bax`;
 input.value=current.draft;resize();
 if(mode==='thread')renderThread();
 window.scrollTo(0,0)
}

function accountPanel(a){
 return `<div class="money">
  <div><small>${icon('phone')}Mobil balans</small><b>${fmt(a.mobile_q)}</b></div>
  <div><small>${icon('wallet')}Pulqabı</small><b>${fmt(a.wallet_q)}</b></div>
 </div>`;
}
function line(a,b,cls=''){return `<div class="line ${cls}"><span>${a}</span><strong>${b}</strong></div>`}
function refreshPanel(){
 return `<div class="refresh"><p>${refreshHint} Bu sorğu ödəniş etmir.</p>${askButton(refreshBalance,refreshBalance,'primary','cycle')}</div>`
}
function account(){
 if(current.stale&&!current.outbox){draw('Hesabım',refreshPanel());return}
 if(current.outbox){
  draw('Hesabım',`<p>Son sorğunun nəticəsi məlum deyil. Balans məlumatları köhnəlmiş ola bilər.</p>
   <div class="stack">${button('chat','Söhbətə qayıt','chat','primary')}${button('scenarios','Sınaq hesabını dəyiş','sliders')}</div>`);
  return;
 }
 const a=current.account;
 draw('Hesabım',`<div class="identity"><span>${icon('profile')}</span><div><h3>Sınaq hesabı</h3><p>Fakturasız xətt</p></div></div>${accountPanel(a)}
 ${line('Tarif',esc(HP.tariffs[a.tariff]))}${line('Xətt',a.line_status==='active'?'Aktiv':'Birtərəfli bağlı')}${line('Rouminq',a.roaming_active?'Aktiv':'Deaktiv')}
 <h3 class="group">Əlavə paketlər</h3>${a.packs.length?a.packs.map(p=>{
 const pack=HP.packs.find(x=>x.id===p.pack_id);
 if(!pack||!Number.isFinite(p.used_pct))return '<p>Paketin məlumatı əlçatan deyil.</p>';
 return `<div class="meter">${line(pack.gb+' GB · '+pack.days+' gün',p.used_pct+'% istifadə edilib')}<progress aria-label="${pack.gb} GB paketinin istifadəsi" max="100" value="${p.used_pct}"></progress><small>Avtomatik yenilənmə ${p.auto_renew?'aktivdir':'dayandırılıb'}</small></div>`
 }).join(''):'<p>Aktiv əlavə internet paketi yoxdur.</p>'}
 <div class="stack">${button('packs','Paketlərə bax','layers','primary')}${button('scenarios','Sınaq hesabını dəyiş','sliders')}</div>
 <p class="note">Sınaq ssenarisi · ${esc(HP.fixtures[current.fixture])}</p>`);
}
function scenarios(){
 draw('Sınaq hesabları',`<p>Hər seçim həmin hesabın ilkin balansları ilə yeni söhbət açır. Əvvəlki söhbətlər tarixçədə qalır.</p><div class="fixturelist">${Object.entries(HP.fixtures).map(([f,name])=>{

 return `<button class="choice ${current.fixture===f?'active':''}" aria-pressed="${current.fixture===f}" data-fix="${esc(f)}"><span>${esc(name)}</span>${current.fixture===f?icon('check'):''}</button>`}).join('')}</div>`)
}
function demo(){draw('HackProp demosu',`<div class="about"><img src="${avatarURL}" alt=""><h3>AYDIN AI · Ayla</h3><p>Azercell abunəçiləri üçün virtual köməkçi konsepti</p></div>
 ${HP.provider==='offline'?'<p>Bu faylda Ayla sınaq məlumatları və yerli qaydalarla işləyir. Canlı AI üçün AYDIN AI layihəsini serverlə başladın.</p>':''}
 ${HP.provider==='openai'?`<h3 class="group">${esc(HP.ai_model)} · ${HP.ai_mode==='ultrafast'?'Ultrafast':'Fast'}${HP.ai_effort?' · '+esc(HP.ai_effort):''}</h3>
 <p>OpenAI sualınızı söhbətin kontekstinə görə şərh edir və uyğun mənbələri seçməyə kömək edir. Hesablamaları və alış təsdiqini Ayla özü yoxlayır.</p>
 <p>OpenAI-yə göndərilən hər sorğu API balansından vəsait sərf edə bilər. Sınaqda şəxsi məlumat yazmayın.</p>
 <div class="stack">${button('tryOpenAI','DigiMax sualını sına','chat','primary')}</div>`:HP.provider==='qwen'?`<h3 class="group">Lokal rejim</h3><p>Qwen əlçatandırsa, sualın məqsədini və əvvəlki mövzuya istinadları təhlil edir. Ayla qiyməti, qalıqları və alışa razılığı ayrıca yoxlayır.</p>`:''}
 <p>Bu demo HackProp sınaq məlumatlarından istifadə edir. Paketlər bölməsində büdcəni dəyişib alışdan sonra nə qədər vəsait qalacağını görə bilərsiniz.</p>
 <p>Kart və təsdiq kodlarını paylaşmayın. Paket alışı və ödəniş simulyasiyadır.</p>
 <h3 class="group">Bölünmüş ödənişi yoxlayın</h3><p>3 GB paketi seçin. Təklifi nəzərdən keçirin və ya təsdiqləyin, ya da imtina edin.</p>
 <div class="stack">${button('try','3 GB ilə sınağa başla','layers','primary')}${button('scenarios','Digər sınaq hesabları','sliders')}</div>
 <p class="note">Yeni sınaq ayrıca söhbətdə açılır.</p>`)}
function archive(){
 draw('Söhbət tarixçəsi',`${button('new','Yeni söhbət','plus','primary full')}
 <div class="archive">${history.length?history.map(s=>`<div class="arch ${s===current?'active':''}"><button class="architem" data-load="${s.id}">${icon('chat')}<span>${esc(s.messages[0]?.user??s.outbox?.message)}<small>${s.time} · ${esc(HP.fixtures[s.fixture])}</small></span></button><button aria-label="Söhbəti sil" class="trash" data-delete="${s.id}">${icon('trash')}</button></div>`).join(''):'<p class="empty">Hələ söhbət yoxdur.</p>'}</div>
 <p class="note">Söhbətlər yalnız bu səhifə açıq olduğu müddətdə saxlanır. Hər söhbətin öz sınaq balansı var.</p>`);
}
function packList(a){
 const {options}=planPackages({account:a,packs:HP.packs,...current.planner,days:'all'});
 return `<div class="packlist">${options.map(p=>{
  const restriction=p.reason;
  return `<button class="pack" data-volume="${p.gb}" ${restriction?'disabled':`data-q="${p.gb} GB əlavə internet paketi al"`}>
   <span class="packvolume"><strong>${p.gb}</strong> GB</span>
   <span class="duration">${icon('clock')}${p.days} gün</span><span class="cost">${amt(p.price)}</span>
   <span class="selectpack ${restriction?'restricted':''}">${restriction||'Seç'}</span></button>`
 }).join('')}</div>`
}
function editPlan(changes={}){
 // Keep edits on this conversation until a verified response, including
 // when the user leaves it in history or a request needs to be retried.
 current.edits={...current.edits,...changes};
 const last=current.messages.at(-1);
 if(last?.result.pending&&!last.closed){
  last.closed='Seçim dəyişdiyi üçün təklif qüvvədən düşdü. Yeni təklif alın.';
  stream.innerHTML='';
  message(last.closed);
 }
}
function showPacks(){
 const plan=current.planner;
 page.innerHTML=`<div class="sectionhead"><h1>İnternet paketləri</h1><i class="object globe"></i></div>
 <p>Büdcənizə uyğun paketi seçin, alışdan sonra qalacaq məbləği görün.</p>
 <div class="controls">
   <div class="filters" role="group" aria-label="Paketin müddəti">${[['all','Hamısı'],['7','7 gün'],['28','28 gün']].map(([val,name])=>`<button aria-pressed="${plan.days===val}" data-filter="${val}">${name}</button>`).join('')}</div>
   <label class="budget">Büdcə <span><input type="text" id="budget" inputmode="decimal" maxlength="7" value="${plan.budget===null?'':(plan.budget/100).toFixed(plan.budget%100?2:0).replace('.',',')}" aria-label="Büdcə, manat" aria-describedby="forecast" aria-invalid="${plan.budget===null}">₼</span></label>
   <label class="switch"><input type="checkbox" id="wallet" role="switch" ${plan.wallet?'checked':''}><span>Qalanını pulqabından ödə</span></label>
 </div>
 <div id="choices"></div><div id="forecast" aria-live="polite"></div>
 <div class="infofoot"><p class="note">Paketlər avtomatik yenilənir. Tarifiniz dəyişmir. Alış üçün ayrıca təsdiq tələb olunur.</p>
 ${button('account','Hesabım','wallet')}</div>
 <div id="papers"></div>`;
 $('#budget').addEventListener('input',()=>{
  const val=$('#budget').value.trim().replace(',','.');
  const valid=/^\d{1,4}(?:\.\d{1,2})?$/.test(val);
  $('#budget').setAttribute('aria-invalid',String(!valid));
  const budget=valid?Math.round(Number(val)*100):null;
  if(plan.budget===budget)return;
  plan.budget=budget;plan.selected=null;
  editPlan({budget});
  forecast();
 });
 $('#wallet').addEventListener('change',()=>{
  plan.wallet=$('#wallet').checked;plan.selected=null;
  editPlan({wallet:plan.wallet});
  forecast();
 });
 forecast()
}
function forecast(){
 const plan=current.planner,a=current.account;
 const {options,best,choice}=planPackages({account:a,packs:HP.packs,...plan});
 $('#choices').innerHTML=`<div class="packlist">${options.map(p=>`
  <button class="pack" data-volume="${p.gb}" data-select="${esc(p.id)}" aria-pressed="${p===choice}" ${p.reason?'disabled':''}>
    <span class="packvolume"><strong>${p.gb}</strong> GB</span><span class="duration">${icon('clock')}${p.days} gün</span>
    <span class="cost">${amt(p.price)}</span><span class="selectpack ${p.reason?'restricted':''}">
    ${p.reason||(p===choice?icon('check')+'Seçilib':'Müqayisə et')}</span>
  </button>`).join('')}</div>`;
 const panel=$('#forecast');
 if(choice){
  const q=`${choice.gb} GB əlavə internet paketi al.${plan.wallet?'':' Yalnız mobil balansdan ödə.'}`;
  panel.innerHTML=`<div class="forecastTop"><div><h3>${choice.gb} GB · ${amt(choice.price)}</h3>
   <p>${choice===best?'Bu şərtlərlə ala biləcəyiniz ən böyük paketdir.':`Daha ${amt(best.price-choice.price)} ödəsəniz, ${best.gb} GB ala bilərsiniz.`}</p></div>
   ${askButton(q,'Təklif al','primary','chat')}</div>
   <table class="after" aria-label="Alışdan sonra qalacaq vəsait">
    <thead><tr><td></td><th scope="col">İndi</th><th scope="col">Ödəniş</th><th scope="col">Qalacaq</th></tr></thead>
    <tbody>
     <tr><th scope="row">Mobil balans</th><td>${amt(a.mobile_q)}</td><td>${amt(choice.mobile)}</td><td>${amt(a.mobile_q-choice.mobile)}</td></tr>
     <tr><th scope="row">Pulqabı</th><td>${amt(a.wallet_q)}</td><td>${amt(choice.wallet)}</td><td>${amt(a.wallet_q-choice.wallet)}</td></tr>
    </tbody>
   </table>`;
 }else{
  const last=a.packs.at(-1);
  const canUseWallet=!plan.wallet&&options.some(p=>!p.reason.includes('95%')&&p.price<=plan.budget&&p.wallet<=a.wallet_q&&(plan.wallet_limit===null||p.wallet<=plan.wallet_limit));
  const reason=plan.budget===null?'Büdcəni manatla yazın. Məsələn, 9,50.':a.line_status!=='active'?'Xəttiniz birtərəfli bağlıdır.':options.length&&options.every(p=>p.reason==='95% tələb olunur')?`Cari paketin ${last.used_pct}%-i istifadə olunub. Kiçik paketə keçmək üçün 95% lazımdır.`:canUseWallet?'Mobil balansınız kifayət etmir. Pulqabını da seçsəniz, əlavə seçimlər görünəcək.':`Mobil balansda ${amt(a.mobile_q)}, pulqabında ${amt(a.wallet_q)} var. Paketlərin üzərində uyğun gəlməmə səbəbi göstərilir.`;
  panel.innerHTML=`<div class="forecastTop"><div><h3>Uyğun paket tapılmadı</h3><p>${reason}</p></div>${button('support','Dəstək','support')}</div>`;
 }
 $('#papers').innerHTML=refs([...options.map(p=>p.id),'GEN-01','HP-05',...(options.some(p=>p.reason.includes('95%'))?['NET-24']:[])]);
}
function showSupport(){
 page.innerHTML=`<div class="sectionhead"><h1>Sizə necə kömək edim?</h1><img src="${avatarURL}" alt=""></div>
 <p>Mövzu seçin. Cavabı söhbətdə göstərəcəyəm.</p>
 <div class="helpgrid">${links([['globe','Xaricdə şəbəkə yoxdur','Xaricdəyəm, şəbəkəyə qoşula bilmirəm.'],['cycle','Yenilənməni necə dayandırım?','Paket yenilənməsin, amma qalan internetimi itirmək istəmirəm.'],['phone','Xəttin vəziyyəti','Xəttim aktivdir?'],['wallet','Balansı yoxlamaq',shortcuts[1]],['sim','Tarifin şərtləri',shortcuts[2]],['support','Operatorla necə əlaqə saxlayım?','Operatorla danışmaq istəyirəm']])}</div>
 <div class="call"><h3>Telefon mərkəzi · *1111</h3><p>Hər gün 24 saat. Premium seqmentinə daxil olmayan Azercell abunəçiləri üçün bir zəng 0,10 ₼-dir.</p>${refs(['SUP-02'])}</div>`;
}
function quoteCard(m,latest){
 const o=m.result.offer, valid=latest&&m.result.pending===true && !current.outbox && !m.closed;
 const pc=o.mobile/o.price*100;
 return `<div class="proposal" role="group" aria-label="Paket təklifi" tabindex="-1"><div class="quotehead"><div><h3>${o.gb} GB əlavə internet</h3><small>${o.days} gün · Avtomatik yenilənir</small></div><b>${amt(o.price)}</b></div>
 <div class="splitbar"><i style="width:${pc}%"></i></div>
 ${line('<em></em>Mobil balansdan',amt(o.mobile),'payline')}${line('<em class="mint"></em>Pulqabından',amt(o.wallet),'payline')}
 ${valid?`<p class="projection">Alışdan sonra mobil balansda ${amt(m.account.mobile_q-o.mobile)}, pulqabında ${amt(m.account.wallet_q-o.wallet)} qalacaq.</p>`:''}
 <p>Tarifiniz dəyişmir. ${m.account.packs.length?'Yalnız son paket avtomatik yenilənəcək. ':''}${o.wallet?'Pulqabından yalnız bu alış üçün istifadə olunacaq.':'Pulqabından vəsait tutulmur.'}</p>
 <details class="details"><summary>Təklifin tam mətni</summary><p>${esc(m.result.reply)}</p></details>
 ${valid?`<div class="payactions">${askButton('Bəli, təsdiq edirəm','Təsdiq edirəm','primary','check')}${askButton('İmtina edirəm','İmtina edirəm','subtle')}</div>${o.wallet?askButton('Pulqabımdan istifadə etmə','Pulqabımdan istifadə etmə','optout'):''}`:`<small class="closed">${m.closed||'Cavab gözlənilir'}</small>`}</div>`
}
function replyHTML(m,latest){
 const r=m.result;let content=`<p>${esc(r.reply)}</p>`;
 if(r.kind==='quote'&&r.offer)content=quoteCard(m,latest);
 if(current.stale&&['balance','success'].includes(r.kind)&&!r.account_stale){
  content=`<details class="details"><summary>Əvvəlki balans · yenilənməyib</summary>${content}</details>`;
 }else if(!current.stale&&!r.account_stale){
  if(r.kind==='success')content=`<div class="done">${icon('check')}Paket aktivləşdi</div>${content}${accountPanel(m.account)}`;
  if(r.kind==='packages'&&latest)content+=packList(m.account)+button('packs','Büdcəmə uyğun paket tap','sliders','chip planlink');
  if(r.kind==='balance')content+=accountPanel(m.account);
 }
 if(r.ai_status){
  const local={
   planned:'Qwen sualı təhlil etdi',applied:'Ayla Qwen-in şərhindən istifadə etdi',
   fallback:'Ayla yerli qaydalarla cavab verdi',slow:'Qwen gecikdi, Ayla yerli qaydalarla cavab verdi',
   invalid:'Yerli modeldən uyğun cavab alınmadı',unavailable:'Qwen hazırda əlçatan deyil'
  };
  const label=HP.provider==='qwen'?local[r.ai_status]:{
   planned:'OpenAI sualı təhlil etdi',applied:'Ayla OpenAI-nin şərhindən istifadə etdi',
   fallback:'Ayla yerli qaydalarla cavab verdi',selected:'Mənbəni OpenAI seçdi',
   cached:'Mənbə əvvəlki OpenAI seçimindən götürüldü',slow:'OpenAI cavabı gecikdi',
   unclear:'OpenAI dəqiqləşdirmə istəyir',key:'OpenAI açarını yoxlayın',
   limit:'OpenAI limitini və API balansını yoxlayın',access:'Modelə giriş icazəsini yoxlayın',
   invalid:'Modeldən uyğun cavab alınmadı',unavailable:'OpenAI hazırda əlçatan deyil'
  }[r.ai_status];
  if(typeof label==='string'){
   const tier={ultrafast:'Ultrafast',fast:'Fast',priority:'Priority',default:'Standard',standard:'Standard'}[r.ai_tier];
   const time=Number.isSafeInteger(r.ai_ms)&&r.ai_ms>=0&&r.ai_status!=='cached'?r.ai_ms+' ms':'';
   const info=[label,typeof tier==='string'?tier:'',time].filter(Boolean).join(' · ');
   content+=`<small class="ai-feedback">${esc(info)}</small>`;
  }
 }
 if(r.summary)content+=`<div class="summary"><strong>Operator üçün xülasə</strong><p>${esc(r.summary)}</p>${button('copy-'+m.n,'Kopyala','copy')}</div>`;
 return `<div class="pair"><div class="user">${esc(m.user)}</div><div class="answer"><img src="${avatarURL}" alt="Ayla"><div class="response">${content}${refs(r.source_ids)}${latest?(current.stale?refreshPanel():chips(r.suggestions)):''}</div></div></div>`
}
function rememberThread(){
 current.time=new Date().toLocaleTimeString('az-AZ',{hour:'2-digit',minute:'2-digit'});
 history=[current,...history.filter(x=>x!==current)];
}
function renderThread(){
 const pending=current.outbox;
 stream.innerHTML=current.messages.map((m,i)=>replyHTML(m,!pending&&i===current.messages.length-1)).join('');
 if(!pending&&!current.messages.length){
  stream.innerHTML=`<div class="welcome">
   <img src="${avatarURL}" alt="">
   <h2>Sizə necə kömək edim?</h2>
   <p>${HP.provider==='offline'?'Oflayn demo üçün hazır mövzu seçin və ya qısa sual yazın.':'Balans, tarif və əlavə internet barədə sual verin.'}</p>
   ${chips(['Balansımı göstər','Tarifim nədir?','İnternet paketlərini müqayisə et'])}
  </div>`;
 }
 if(pending){
  const status=pending.expired?
   `<p>${pending.expired} Nəticəni yoxlamaq mümkün olmadı.</p>${button('new','Yeni söhbət','edit','subtle')}`:
   pending.failed?`<p>Cavab gəlmədi. Əməliyyatın nəticəsi məlum deyil. Yalnız eyni sorğunu təkrar yoxlayın.</p>${button('retry','Eyni sorğunu yoxla','cycle','subtle')}`:
   '<p class="waiting"><span class="activity"></span>Ayla cavab hazırlayır…</p>';
  stream.insertAdjacentHTML('beforeend',`<div class="pair"><div class="user">${esc(pending.message)}</div><div class="answer"><img src="${avatarURL}" alt="Ayla"><div class="response unsent">${status}</div></div></div>`);
 }
 $('#dock').hidden=!!pending?.failed||!!current.stale;

 const last=stream.lastElementChild;
 if(last){
   const proposal=last.querySelector('.proposal');
   if(proposal && last.offsetHeight>stream.clientHeight) {
     stream.scrollTop=Math.max(0,proposal.getBoundingClientRect().top-stream.getBoundingClientRect().top+stream.scrollTop-6);
   } else stream.scrollTop=stream.scrollHeight-Math.max(stream.clientHeight,last.offsetHeight+12);
 }
}
async function send(raw,retry=false,fromInput=false){
 if(busy||!current)return;
 if(current.outbox&&!retry){close();view('thread');message('Gözləyən sorğunu yoxlayın və ya yeni söhbət açın.');return}
 const user=retry?current.outbox?.message:raw?.trim();
 if(current.stale&&user!==refreshBalance){view('thread');message(refreshHint);return}
 if(!user){input.focus();message('Göndərmək üçün sualınızı yazın.');return}
 clearMessage();
 if(user.length>1200){input.focus();message('Mesaj 1200 simvoldan uzun ola bilməz.');return}
 stopMic();close();
 const prev=current.messages.at(-1);
 const pending=current.outbox??{message:user,client_id:randomId(),planner:current.edits};
 current.outbox=pending;pending.failed=false;
 if(fromInput){current.draft='';input.value=''}
 input.blur();lock(true);view('thread');
 $('#announcement').textContent='Ayla cavab hazırlayır…';
 try{
  const result=await api('message',{session:current.session,message:user,client_id:pending.client_id,planner:pending.planner});
  if(typeof result?.reply!=='string'||!result.reply.trim()||!Array.isArray(result.source_ids)||
     !result.source_ids.every(id=>typeof id==='string')||!accountOK(result.account)||typeof result.wallet_allowed!=='boolean'||
     !limitOK(result.wallet_limit)||!limitOK(result.budget))throw Error('Response');
  if(result.pending&&result.kind!=='quote')throw Error('Missing quote');
  if(!Array.isArray(result.suggestions))result.suggestions=[];
  if(['quote','success'].includes(result.kind)&&(current.stale||result.account_stale||!offerOK(result,prev)))throw Error('Offer');
  // An unverified charge includes the pre-purchase snapshot. Only a fresh balance read unlocks this session.
  current.stale=result.account_stale===true||(!!current.stale&&result.kind!=='balance');
  if(prev?.result.kind==='quote'&&!prev.closed)prev.closed=current.stale?'Nəticə təsdiqlənməyib':result.kind==='success'?'Təsdiqləndi':'Təklif artıq qüvvədə deyil';
  current.edits=undefined;
  current.planner.wallet=result.wallet_allowed;
  current.planner.wallet_limit=result.wallet_limit;
  current.planner.budget=result.budget??defaultBudget(result.account);
  current.account=current.stale?null:result.account;
  if(current.stale)page.innerHTML='';
  current.messages.push({user,result,n:current.messages.length,account:current.account});
  current.outbox=null;
  rememberThread();
  $('#announcement').textContent=result.reply+(current.stale?' '+refreshHint:'');
 }catch(err){
  if(!retry&&[400,413,422].includes(err.status)){
   // A validation rejection occurred before processing. Never generalise this to an uncertain retry.
   current.outbox=null;
   if(!current.draft&&!current.stale)current.draft=user;
   $('#announcement').textContent='';
   message(current.stale?'Balansı yoxlamaq alınmadı. Yenidən cəhd edin.':'Mesaj qəbul edilmədi. Mətni yoxlayıb yenidən göndərin.');
  }else{
   pending.failed=true;
   if([401,403,404,410].includes(err.status))pending.expired='Sınaq sessiyası bitib.';
   if(err.status===409)pending.expired='Sorğu əvvəlki mesajla uyğun gəlmir.';
   rememberThread();
   $('#announcement').textContent=pending.expired||'Cavab gəlmədi. Əməliyyatın nəticəsi məlum deyil.';
  }
 }finally{
  lock(false);view('thread');
  if(current.outbox)stream.querySelector('.unsent button')?.focus({preventScroll:true});
  else if(current.stale)stream.querySelector('.refresh button')?.focus({preventScroll:true});
  else if(current.messages.at(-1)?.result.kind==='quote')stream.lastElementChild?.querySelector('.proposal')?.focus({preventScroll:true});
  else if(innerWidth>=740)input.focus({preventScroll:true});
 }
}

function stopMic(){
 if(recognition){const old=recognition;recognition=null;old.abort()}
 document.querySelector('.mic').setAttribute('aria-pressed','false');input.placeholder='Aylaya yazın…'
}
function mic(){
 if(recognition){stopMic();return}
 const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;
 if(!Speech){draw('Səsli daxiletmə',`<p>Bu brauzer səsli daxiletməni dəstəkləmir. Mesajınızı yaza bilərsiniz.</p><div class="stack">${button('chat','Mesaj yaz','chat','primary')}</div>`);return}
 draw('Səsli daxiletmə',`<p>Brauzer səsinizi mətnə çevirmək üçün öz nitq xidmətinə göndərə bilər. Şəxsi məlumatları səsləndirməyin.</p><p>Mətn əvvəlcə yazı sahəsində görünəcək. Nəzərdən keçirib özünüz göndərə bilərsiniz.</p><div class="stack">${button('listen','Dinləməyə başla','mic','primary')}${button('close','Bağla')}</div>`)
}
function listen(){
 close();
 try{
 const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;
 const rec=recognition=new Speech();rec.lang='az-AZ';rec.interimResults=false;rec.maxAlternatives=1;
 rec.onresult=e=>{if(recognition!==rec)return;input.value=(input.value+' '+e.results[0][0].transcript).trim().slice(0,1200);resize();input.focus()};
 rec.onerror=e=>{if(recognition!==rec)return;message(e.error==='not-allowed'?'Mikrofon icazəsi verilmədi. Mesajınızı yaza bilərsiniz.':'Səs tanınmadı. Yenidən yoxlayın və ya mesajınızı yazın.')};
 rec.onend=()=>{if(recognition===rec){recognition=null;stopMic()}};
 rec.start();input.placeholder='Dinləyirəm...';$('.mic').setAttribute('aria-pressed','true');
 }catch{stopMic();message('Səsli daxiletmə əlçatan deyil. Mesajınızı yaza bilərsiniz.')}
}
document.addEventListener('click',async e=>{
 const btn=e.target.closest('button');if(!btn||btn.disabled)return;
 clearMessage();
 const {q,act,fix,source,filter,load,delete:del,discard}=btn.dataset;
 if(act==='reconnect'){await newSession();return}
 if(busy||!current)return;
 if(q)return send(q);
 if(fix){if(await newSession(fix))message('Yeni sınaq hesabı · '+HP.fixtures[fix]);return}
 if(current.stale&&(filter||btn.dataset.select)){view('thread');return}
 if(filter){
  if(current.planner.days===filter)return;
  editPlan();
  current.planner.days=filter;current.planner.selected=null;
  page.querySelectorAll('[data-filter]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.filter===filter)));
  forecast();return;
 }
 if(btn.dataset.select){
  if(current.planner.selected!==btn.dataset.select||current.messages.at(-1)?.result.offer?.id!==btn.dataset.select)editPlan();
  current.planner.selected=btn.dataset.select;forecast();
  $('#choices [aria-pressed=true]')?.focus({preventScroll:true});return;
 }
 if(source){
  const ref=HP.sources[source];if(!ref){message('Mənbə hazırda əlçatan deyil.');return}
  draw('Mənbə · '+source,`<div class="source"><small>HackProp bilik bazası</small><h3>${esc(ref.title)}</h3><p>${esc(ref.text)}</p></div>${button('close','Geri qayıt','','subtle full')}`);return
 }
 if(load){const saved=history.find(x=>x.id===Number(load));if(saved){current=saved;view('thread')}return}
 if(del){draw('Söhbət silinsin?',`<p>Bu söhbət brauzerdəki tarixçədən silinəcək.</p><div class="stack"><button class="primary" data-discard="${del}">Sil</button>${button('history','Geri qayıt')}</div>`);return}
 if(discard){if(current.id===Number(discard)&&!await newSession())return;history=history.filter(x=>x.id!==Number(discard));archive();return}
 if(act?.startsWith('copy-')){
  const txt=current.messages[Number(act.slice(5))].result.summary;
  try{await navigator.clipboard.writeText(txt);btn.innerHTML=icon('check')+'Kopyalandı'}
  catch{const range=document.createRange();range.selectNodeContents(btn.previousElementSibling);const selection=getSelection();selection.removeAllRanges();selection.addRange(range);message('Xülasə seçildi. Kopyalamaq üçün brauzerin menyusundan istifadə edin.')}
  return;
 }
 const actions={
  privacy,tariff,home:()=>view('home'),chat:()=>{
   view('thread');
   if(!$('#dock').hidden)input.focus({preventScroll:true});
  },new:async()=>{if(await newSession())message('Yeni söhbət açıldı.')},
  packs:()=>view('packs'),support:()=>view('support'),mic,listen,account,history:archive,demo,scenarios,close,
  services:()=>draw('Digər xidmətlər',links(services)),
  retry:()=>send('',true),
  tryOpenAI:async()=>{if(HP.provider==='openai'&&await newSession('split'))await send('DigiMax tarifini yeniləmək istəyirəm')},
  try:async()=>{if(await newSession('split'))send('28 günlük 3 GB əlavə internet paketi al')}
 };
 if(act&&actions[act]){if(!['mic','listen'].includes(act))stopMic();actions[act]()}
});
dialog.addEventListener('click',e=>{if(e.target===dialog){const r=dialog.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)close()}});
$('#composer').addEventListener('submit',e=>{e.preventDefault();send(input.value,false,true)});
input.addEventListener('input',resize);
input.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();send(input.value,false,true)}});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!dialog.open)stopMic()});
newSession()
})();
