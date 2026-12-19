const $=s=>document.querySelector(s);
const tabs={
home:['Əsas','M3 10 12 3l9 7v10h-6v-6H9v6H3Z'],
packages:['Paketlər','M4 20v-4M9 20V11M14 20V6M19 20V3'],
chat:['DigiCell','M2 12h5l3-7 4 14 3-7h5'],
detective:['Yoxla','M8 3H3v5m13-5h5v5M3 16v5h5m8 0h5v-5M3 12h18'],
account:['Hesabım','M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21a8 7 0 1 1 16 0Z']
};
window.buildDock=active=>Object.entries(tabs).map(([mode,[label,path]])=>`<button data-open="${mode}" ${active===mode?'aria-current="page"':''}><span><svg class="icon" viewBox="0 0 24 24"><path d="${path}"/></svg></span>${label}</button>`).join('');
$('.dock').innerHTML=buildDock('home');
const fit=()=>document.documentElement.style.setProperty('--scale',Math.min(1,(innerHeight-28)/868,(innerWidth-20)/414));
fit();window.addEventListener('resize',fit);
function time(){$('#now').textContent=new Date().toLocaleTimeString('az-AZ',{hour:'2-digit',minute:'2-digit'})}
time();setInterval(time,15000);
document.querySelectorAll('.dust').forEach((dust,j)=>{
 for(let i=0;i<(j?23:55);i++){
 const s=document.createElement('i');
 s.style.cssText='left:'+i*61.803%100+'%;top:'+(i*37+4)%100+'%;animation-delay:-'+i*.73+'s;animation-duration:'+(3+i%6)+'s';
 dust.append(s)
 }
});
document.querySelectorAll('.signal use,.brand-mark i,.spending-bars i').forEach((s,i)=>s.style.animationDelay=-i*.19+'s');
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-open]');if(!b)return;
 if(b.dataset.open==='home'){DigiCellApp.close();return}
 DigiCellApp.open(b.dataset.open,b.dataset.context);
});
const motionControl = $('#motion-control');
const motionPreference = matchMedia('(prefers-reduced-motion: reduce)');
function setMotion(paused) {
 document.body.classList.toggle('paused',paused);
 motionControl.setAttribute('aria-label',paused?'Hərəkəti başlat':'Hərəkəti dayandır');
 motionControl.querySelector('path').setAttribute('d',paused?'M7 4l12 8-12 8Z':'M8 5v14M16 5v14');
}
setMotion(motionPreference.matches);
motionPreference.addEventListener('change',e=>setMotion(e.matches));
motionControl.onclick=()=>setMotion(!document.body.classList.contains('paused'));
let timer;
$('.hero-mascot').onclick=()=>{
 clearTimeout(timer);$('#hello').classList.add('visible');
 if(!document.body.classList.contains('paused'))$('.hero-mascot').animate([{rotate:'0deg'},{rotate:'12deg',translate:'0 -12px'},{rotate:'0deg'}],{duration:620});
 timer=setTimeout(()=>$('#hello').classList.remove('visible'),1900)
};
if(location.protocol!=='file:'){
 let link=document.createElement('link');link.rel='manifest';link.href='manifest.webmanifest';document.head.append(link);
 if('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js', {updateViaCache:'none'}).catch(()=>{});
}
$('.more').onclick=()=>$('.scroll').scrollTo({top:$('.scroll').scrollHeight,behavior:document.body.classList.contains('paused')?'instant':'smooth'});
