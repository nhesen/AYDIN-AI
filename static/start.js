(() => {
  'use strict';
  const tabs = {home:['Əsas','home'],packages:['Paketlər','signal'],chat:['Ayla','chat'],
    detective:['Yoxla','scan'],account:['Hesabım','user']};
  const dock = document.querySelector('.dock');
  dock.innerHTML = Object.entries(tabs).map(([mode, [label, icon]]) =>
    `<button data-open="${mode}"><svg class="icon" aria-hidden="true"><use href="#i-${icon}"/></svg>${label}</button>`
  ).join('');
  const motion = document.querySelector('#motion-control');
  const preference = matchMedia('(prefers-reduced-motion: reduce)');
  function pause(value) {
    document.body.classList.toggle('paused', value);
    document.body.classList.toggle('motion-opt-in', !value);
    motion.title = value ? 'Hərəkəti başlat' : 'Hərəkəti dayandır';
    motion.setAttribute('aria-label', motion.title);
    motion.querySelector('use').setAttribute('href', value ? '#i-play' : '#i-pause');
  }
  pause(preference.matches);
  preference.addEventListener('change', event => pause(event.matches));
  motion.addEventListener('click', () => pause(!document.body.classList.contains('paused')));
  document.addEventListener('click', event => {
    const button = event.target.closest('[data-open]');
    if (!button || !button.isConnected || button.disabled) return;
    window.NabzApp.open(button.dataset.open);
  });
  if (location.protocol !== 'file:') {
    const link = document.createElement('link');
    link.rel = 'manifest';
    link.href = 'manifest.webmanifest';
    document.head.append(link);
    if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js', {updateViaCache:'none'}).catch(() => {});
  }
})();
