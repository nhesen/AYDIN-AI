/* Landing navigation and subtle pointer motion, independent of chat state. */
(() => {
  const bar = document.querySelector('header');
  const menu = bar.querySelector('.more');
  const summary = menu.querySelector('summary');
  const mascot = document.querySelector('.floating img');
  const hero = document.querySelector('.hero');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const compact = matchMedia('(max-width: 1100px)');
  const updateBar = () => bar.classList.toggle('scrolled', window.scrollY > 40);
  updateBar();
  window.addEventListener('scroll', updateBar, {passive: true});
  document.addEventListener('click', event => {
    if (!menu.contains(event.target) || event.target.closest('button')) menu.open = false;
  });
  document.addEventListener('focusin', event => {
    if (!menu.contains(event.target)) menu.open = false;
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && menu.open) {
      menu.open = false;
      summary.focus();
    }
  });
  compact.addEventListener('change', () => { menu.open = false });
  hero.addEventListener('pointermove', event => {
    if (reduced.matches || event.pointerType !== 'mouse') return;
    const x = event.clientX / innerWidth - .5;
    const y = event.clientY / innerHeight - .5;
    mascot.style.transform = `translate(${x*14}px, ${y*10}px) rotate(${x*7}deg)`;
  });
  hero.addEventListener('pointerleave', () => { mascot.style.transform = '' });
})();
