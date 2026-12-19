/* Local-only, opt-in sign support. No account requests, model calls or payment actions. */
(function() {
  'use strict';
  let dataPromise, box, renderer, full, current, index=0, started=0, elapsed=0, raf=0, playing=false;
  let generation=0, speed=1, returnFocus, getLatest=()=>'', disabled=true, toggle;
  const core=window.DigiCellSignCore;
  const asset=new URL('assets/signs/azsl.json',document.currentScript.src).href;
  const $=selector=>box.querySelector(selector);
  function stop() { playing=false;cancelAnimationFrame(raf);raf=0;if(box)$('[data-sign-action=play]').textContent='Davam et'; }
  function clear() {
    generation++;stop();full=null;current=null;returnFocus=null;index=0;elapsed=0;
    if(box){if(box.open)box.close();box.hidden=true;$('[data-sign-transcript]').textContent='';$('[data-sign-token]').textContent='';$('[data-sign-detail]').textContent='';renderer?.draw(core.frame());}
  }
  function close() {
    const focus=returnFocus;clear();
    if(focus?.isConnected)focus.focus({preventScroll:true});
  }
  function create() {
    if(box)return;
    box=document.createElement('dialog');box.id='digicell-signs';box.className='digicell-signs';box.hidden=true;
    box.setAttribute('role','dialog');box.setAttribute('aria-label','Azərbaycan işarə dili dəstəyi');
    box.innerHTML='<header><div><strong>İşarə dəstəyi</strong><small>Azərbaycan · Sınaq versiyası</small></div><button type="button" data-sign-action="expand" aria-label="Avatarı böyüt" aria-pressed="false">⤢</button><button type="button" data-sign-action="close" aria-label="İşarə pəncərəsini bağla">×</button></header>'+
      '<div class="sign-stage"><canvas aria-label="Mənbədən götürülmüş əl hərəkətlərini göstərən bənövşəyi DigiCell avatarı"></canvas><p data-sign-status role="status"></p></div>'+
      '<div class="sign-caption"><strong data-sign-token></strong><span data-sign-detail></span></div>'+
      '<div class="sign-controls"><button type="button" data-sign-action="back" aria-label="Əvvəlki işarə">‹</button><button type="button" data-sign-action="play">Başlat</button><button type="button" data-sign-action="next" aria-label="Növbəti işarə">›</button><button type="button" data-sign-action="replay" aria-label="Əvvəldən göstər">↺</button><label>Sürət <select aria-label="İşarə sürəti"><option value=".5">0,5×</option><option value=".75">0,75×</option><option value="1" selected>1×</option><option value="1.5">1,5×</option></select></label></div>'+
      '<button type="button" data-sign-action="spell" aria-pressed="false" hidden>Barmaq əlifbası</button>'+
      '<p class="sign-scope">Lüğətdə olmayan sözlər yazı ilə göstərilir. Sınaq rejimi yalnız ayrı-ayrı işarələri göstərir.</p>'+
      '<details><summary>Cavabın tam mətni</summary><p data-sign-transcript></p></details>'+
      '<footer><a href="assets/signs/ATTRIBUTION.txt" target="_blank" rel="noopener">AzSLD · mənbə və lisenziya</a><span>Mətn cihazda qalır</span></footer>';
    document.body.append(box);
    renderer=window.DigiCellSignAvatar.create($('canvas'));renderer.draw(core.frame());
    box.addEventListener('click',e=>{
      const b=e.target.closest('[data-sign-action]');if(!b)return;
      e.stopPropagation();
      switch(b.dataset.signAction) {
        case 'close':return close();
        case 'expand': {
          const expanded=box.classList.toggle('is-expanded');b.setAttribute('aria-pressed',String(expanded));
          b.setAttribute('aria-label',expanded?'Avatarı kiçilt':'Avatarı böyüt');return;
        }
        case 'spell': {
          if(!full)return;
          const spell=b.getAttribute('aria-pressed')!=='true';
          b.setAttribute('aria-pressed',String(spell));
          stop();index=0;elapsed=0;current=spell?full:core.compact(full);
          $('[data-sign-action=play]').textContent='Başlat';showStep();return;
        }
        case 'play':if(playing)pause();else play();return;
        case 'replay':index=0;elapsed=0;stop();showStep();play();return;
        case 'back':stop();index=Math.max(0,index-1);elapsed=0;showStep();return;
        case 'next':stop();index=Math.min(Math.max(0,(current?.steps.length||1)-1),index+1);elapsed=0;showStep();return;
      }
    });
    $('select').addEventListener('change',e=>{pause();speed=Number(e.target.value);});
    box.addEventListener('cancel',e=>{e.preventDefault();close();});
    box.addEventListener('keydown',e=>{
      if(e.key==='Escape'){e.preventDefault();e.stopPropagation();close();}
      if(e.key==='Tab') {
        const nodes=[...box.querySelectorAll('button,select,summary,a')].filter(n=>!n.disabled&&!n.hidden);
        if(e.shiftKey&&document.activeElement===nodes[0]){e.preventDefault();nodes.at(-1).focus();}
        else if(!e.shiftKey&&document.activeElement===nodes.at(-1)){e.preventDefault();nodes[0].focus();}
      }
    });
  }
  async function load() {
    if(!dataPromise)dataPromise=fetch(asset,{credentials:'omit',referrerPolicy:'no-referrer',redirect:'error'})
      .then(async r=>{if(!r.ok)throw Error();const data=await r.json();return core.validate(data);})
      .catch(error=>{dataPromise=null;throw error;});
    return dataPromise;
  }
  function showStep() {
    if(!current?.steps.length)return;
    const step=current.steps[index];
    $('[data-sign-token]').textContent=step.token;
    $('[data-sign-detail]').textContent=step.kind==='word'?'Söz işarəsi':
      step.kind==='letter'?'Barmaq əlifbası · '+step.label.toLocaleUpperCase('az')+' · '+step.position+'/'+step.length:
        step.kind==='caption'?'Yazılı söz · Hərflər üçün barmaq əlifbasını seçin':'Mətn';
    $('[data-sign-status]').textContent=(index+1)+' / '+current.steps.length;
    renderer.draw(core.frame(step));
  }
  function tick(now) {
    if(!playing||!current)return;
    const step=current.steps[index], duration=core.duration(step);
    // A first rAF timestamp can precede the click that started playback.
    const progress=elapsed+Math.max(0,now-started)*speed;
    if(progress>=duration+220) {
      if(index>=current.steps.length-1){stop();elapsed=0;$('[data-sign-action=play]').textContent='Yenidən başlat';$('[data-sign-status]').textContent='Göstəriş tamamlandı';return;}
      index++;elapsed=0;started=now;showStep();
    } else renderer.draw(progress>=duration?core.frame():core.frame(step,Math.min(.999,progress/duration)));
    raf=requestAnimationFrame(tick);
  }
  function pause() {
    if(playing)elapsed+=Math.max(0,performance.now()-started)*speed;
    stop();
  }
  function play() {
    if(!current?.steps.length||playing)return;
    if(index===current.steps.length-1 && elapsed===0 && $('[data-sign-action=play]').textContent==='Yenidən başlat') {
      index=0;showStep();
    }
    playing=true;started=performance.now();$('[data-sign-action=play]').textContent='Dayandır';
    raf=requestAnimationFrame(tick);
  }
  async function open(text) {
    if(disabled)return;
    clear();returnFocus=document.activeElement;
    try {create();}catch{return;}
    box.hidden=false;box.showModal();
    $('[data-sign-action=close]').focus({preventScroll:true});
    $('[data-sign-status]').textContent='İşarələr yüklənir…';
    $('[data-sign-transcript]').textContent=typeof text==='string'?text:'';
    const version=++generation;
    const spell=$('[data-sign-action=spell]');
    spell.hidden=true;spell.setAttribute('aria-pressed','false');
    $('details').open=false;
    box.querySelectorAll('.sign-controls button').forEach(n=>n.disabled=true);
    try {
      const data=await load();
      if(version!==generation||box.hidden)return;
      full=core.plan(text,data);
      current=core.compact(full);
      spell.hidden=current.steps.length===full.steps.length;
      // A short standalone term without a recorded word sign still gets a hand sequence.
      if(!spell.hidden && full.words===0 && current.steps.length<=2) {
        current=full;spell.setAttribute('aria-pressed','true');
      }
      index=0;elapsed=0;
      if(!current.steps.length) {
        $('[data-sign-status]').textContent='Əvvəlcə DigiCell-ə sual verin, sonra cavabın yanındakı “İşarə ilə göstər” düyməsinə basın.';
        return;
      }
      box.querySelectorAll('.sign-controls button').forEach(n=>n.disabled=false);
      $('[data-sign-action=play]').textContent='Başlat';
      showStep();
    } catch {
      if(version!==generation||box.hidden)return;
      $('[data-sign-status]').textContent='İşarə məlumatını açmaq olmadı. Cavabın tam mətni aşağıdadır. Bağlayıb yenidən sınayın.';
    }
  }
  function attach(options) {
    getLatest=options.getText;
    if(toggle)return;
    const b=document.createElement('button');b.id='digicell-sign-toggle';b.type='button';b.className='digicell-sign-toggle';
    b.setAttribute('aria-label','İşarə dəstəyini aç');b.title='Azərbaycan işarə dili dəstəyi';
    b.innerHTML='<img src="assets/mascot.png" alt=""><span>İşarə</span>';
    b.hidden=disabled;
    b.addEventListener('click',()=>open(getLatest()));document.body.append(b);toggle=b;
  }
  function dock(parent) {
    if(!toggle)return;
    const toolbar=parent.querySelector('.digicell-header-tools');
    if(toolbar)toolbar.prepend(toggle);else parent.append(toggle);
  }
  function available(value) {
    disabled=!value;
    const b=document.getElementById('digicell-sign-toggle');if(b)b.hidden=disabled;
    if(disabled)clear();
  }
  window.addEventListener('pagehide',clear);
  document.addEventListener('visibilitychange',()=>{if(document.hidden)pause();});
  window.DigiCellSigns={attach,available,open,clear,dock};
})();

