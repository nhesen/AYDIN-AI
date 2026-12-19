'use strict';
const el = id => document.getElementById(id);
const esc = s => String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const clock = t => new Date(t * 1000).toLocaleTimeString('az-AZ', {timeZone:'Asia/Baku'});
const azn = p => (p / 100).toFixed(2).replace('.', ',') + ' AZN';
let token = '', generation = 0, data, busy = false;
function logout() {
  generation++; token = ''; data = null; el('secret').value = '';
  el('login').hidden = false;
  for (const id of ['exit','refresh','dashboard']) el(id).hidden = true;
  for (const id of ['tickets','groups','stats','changes','tariff','current','feedback']) el(id).replaceChildren();
  el('publish').reset();
}
function priceForm() {
  const t = data.tariffs.plans.find(t => t.code === el('tariff').value);
  el('publish').dataset.revision = t.revision;
  el('current').textContent = 'Cari şərtlər · ' + azn(t.price) + ' · ' + t.mb + ' MB';
  el('price').value = (t.price / 100).toFixed(2);
  el('volume').value = t.mb;
  el('date').min = el('date').value = data.tariffs.today;
}
function render(force) {
  el('login').hidden = true;
  for (const id of ['exit','refresh','dashboard']) el(id).hidden = false;
  el('stamp').textContent = 'Bakı vaxtı · ' + clock(data.at);
  const groups = data.groups;
  const stats = [['Müraciətlər',groups.reduce((n,g)=>n+(g.reports??g.count),0)],['Artan mövzular',groups.filter(g=>g.level!=='normal').length],
    ['Açıq nasazlıqlar',groups.filter(g=>g.status==='open').length],['Növbədə',data.tickets.length]];
  el('stats').innerHTML = stats.map(([k,v])=>'<div class="stat"><small>'+k+'</small><b>'+v+'</b></div>').join('');
  const labels = {normal:'Adi',rising:'Artım',high:'Yüksək sıxlıq',open:'Təsdiqlənib',resolved:'Həll edilib'};
  el('groups').innerHTML = data.categories.map(c=>
    '<h3 class="category">'+esc(c.name)+' · '+c.count+' söhbət'+
    (c.level==='normal'?'':' <span class="pill '+c.level+'">'+labels[c.level]+'</span>')+'</h3>'+
    groups.filter(g=>g.parent===c.name).map(g=>{
    const status = g.status==='watch'?g.level:g.status;
    return '<article class="record"><div><b>'+esc(g.name)+'</b><p>'+esc(g.guide)+'</p><small>'+(g.reports??g.count)+' müraciət</small></div><b>'+g.count+' söhbət</b>'+
      '<span class="pill '+status+'">'+labels[status]+'</span><button data-code="'+g.code+'" '+(!g.count&&g.status!=='open'?'disabled':'')+'>'+
      (g.status==='open'?'Həll edildi':'Nasazlığı təsdiqlə')+'</button></article>';
  }).join('')).join('');
  el('tickets').innerHTML = data.tickets.map(t=>'<article class="ticket"><small>'+clock(t.at)+'</small><p>'+esc(t.text)+
    '</p><button data-close="'+t.ticket+'">İşləndi</button></article>').join('') || '<p>Növbədə müraciət yoxdur.</p>';
  if (!el('tariff').options.length || force) {
    const selected = el('tariff').value;
    el('tariff').innerHTML = data.tariffs.plans.map(t=>'<option value="'+t.code+'">'+esc(t.name)+'</option>').join('');
    if (selected) el('tariff').value = selected;
    priceForm();
  }
  el('changes').innerHTML = data.tariffs.history.map(h=>'<article class="ticket"><p>'+esc(h.text)+'</p>'+
    (h.cancel ? '<button data-cancel="'+h.code+'" data-revision="'+h.revision+'">Planı ləğv et</button>' : '')+'</article>').join('') || '<p>Yayımlanmış dəyişiklik yoxdur.</p>';
}
async function request(path,body) {
  const res = await fetch('/admin/'+path,{method:body?'POST':'GET',credentials:'omit',cache:'no-store',redirect:'error',
    headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});
  const result = await res.json();
  if (!res.ok) throw Object.assign(new Error(typeof result.detail==='string'?result.detail:'Sorğunu yoxlayın.'),{status:res.status});
  return result;
}
async function sync(path,body) {
  if (busy || !token) return;
  const current = generation;
  busy = true;
  try {
    if (path) await request(path,body);
    if (generation !== current) return;
    const next = await request('data');
    if (generation !== current) return;
    data = next;
    render(path==='tariff');
    el('feedback').textContent = path?'Dəyişiklik saxlanıldı.':'';
  } catch (err) {
    if (generation !== current) return;
    if (err.status===401) logout();
    if (err.status===409) el('tariff').replaceChildren();
    el('feedback').textContent = err.message;
  } finally { busy = false; }
}
el('login').onsubmit = e=>{e.preventDefault();if(busy)return;token=el('secret').value.trim();el('secret').value='';sync();};
el('exit').onclick = logout;
el('refresh').onclick = ()=>sync();
el('tariff').onchange = priceForm;
el('publish').onsubmit = e=>{
  e.preventDefault();
  if (confirm('Təsdiqlənmiş şərtləri abunəçilərə elan edirsiniz?'))
    sync('tariff',{code:el('tariff').value,revision:Number(el('publish').dataset.revision),
      price:Math.round(Number(el('price').value)*100),mb:Number(el('volume').value),date:el('date').value});
};
document.addEventListener('click', e=>{
  const b = e.target.closest('button');
  if (!b || !data) return;
  const {tab,code,close,cancel} = b.dataset;
  if (tab) for (const item of document.querySelectorAll('[data-tab]')) {
    el(item.dataset.tab).hidden = item.dataset.tab!==tab;
    item.setAttribute('aria-selected', String(item.dataset.tab===tab));
  }
  if (code) {
    const group = data.groups.find(g=>g.code===code);
    if (confirm(group.name+' · '+b.textContent+'?'))
      sync('status',{code,revision:group.revision,action:group.status==='open'?'resolved':'open'});
  }
  if (close) sync('close',{ticket:close});
  if (cancel && confirm('Planlaşdırılmış elanı ləğv edirsiniz?')) sync('tariff',{code:cancel,revision:Number(b.dataset.revision),cancel:true});
});
setInterval(()=>{if(data && !document.hidden) sync();},15000);
window.addEventListener('pagehide', logout);
