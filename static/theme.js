(()=>{
  const root=document.documentElement;
  const key='ayla.theme';
  const preference=matchMedia('(prefers-color-scheme: dark)');
  let mode=preference.matches?'dark':'light', chosen=false;
  try{const saved=localStorage.getItem(key);if(['light','dark'].includes(saved)){mode=saved;chosen=true}}catch{}
  const sun='<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.4 1.4m11.2 11.2L19 19M5 19l1.4-1.4M17.6 6.4 19 5"/>';
  const moon='<path d="M20.7 14.5A9 9 0 0 1 9.5 3.3a9 9 0 1 0 11.2 11.2Z"/>';
  function update(){
    root.dataset.theme=mode;
    document.querySelector('meta[name="theme-color"]').content=mode==='dark'?'#100a1d':'#f5f3fc';
    const title=mode==='dark'?'Açıq rejimə keç':'Tünd rejimə keç';
    document.querySelectorAll('.theme-toggle').forEach(b=>{
      b.title=title;b.setAttribute('aria-label',title);
      b.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true">'+(mode==='dark'?sun:moon)+'</svg>';
    });
  }
  preference.addEventListener('change',e=>{if(!chosen){mode=e.matches?'dark':'light';update()}});
  window.syncTheme=update;
  update();
  document.addEventListener('DOMContentLoaded',update);
  document.addEventListener('click',e=>{
    if(!e.target.closest('.theme-toggle'))return;
    chosen=true;
    mode=mode==='dark'?'light':'dark';
    try{localStorage.setItem(key,mode)}catch{}
    update();
  });
})();
