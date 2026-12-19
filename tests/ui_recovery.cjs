'use strict';
// Run against a loopback practice server (DIGICELL_PROVIDER=openai OPENAI_API_KEY=).
// UI_PORT defaults to 8080. --preview opens the checked-in screens interactively.
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const {chromium, webkit} = require('playwright');
const safari = process.argv.includes('--webkit');
const origin = 'http://127.0.0.1:' + Number(process.env.UI_PORT || 8080);
const url = origin + '/static/index.html';
const preview = process.argv.includes('--preview');
const shots = process.env.UI_SCREENSHOTS;
const errors = [];
const approval = 'Bəli, təsdiq edirəm.';
const balance = 'Balansımı göstər';
const button = (page,name) => page.getByRole('button', {name,exact:true});
const click = (page,name) => button(page,name).click();
const wait = (page,selector) => page.locator(selector).last().waitFor();
async function snap(page, name) {
  if (!shots) return;
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({path:path.join(shots,name+'.png'), animations:'disabled'});
}

async function context(browser, width, height) {
  const ctx = await browser.newContext({viewport:{width,height}, colorScheme:'light',serviceWorkers:'block',reducedMotion:'reduce'});
  ctx.setDefaultTimeout(10000);
  ctx.on('page', page => page.on('pageerror', error => errors.push(error.name)));
  return ctx;
}
async function launchPage(ctx) {
  const page = await ctx.newPage();
  await page.goto(url);
  await wait(page,'#home');
  assert.match(await page.title(),/DigiCell/);
  assert.equal(await page.locator('.word').textContent(),'DigiCell');
  return page;
}
async function fits(page) {
  const issues = await page.evaluate(() => {
    const nodes = document.querySelectorAll('html, #surface, #home, .splash, .dock, .dock button, .top, .scroll, .digicell-scroll-page, #digicell-workspace *, #home button:not(.hero-mascot), #detail');
    return [...nodes].filter(el => el.clientWidth && el.scrollWidth > el.clientWidth + 1 &&
      !el.matches('input,textarea,svg,svg *')).map(el => el.id || el.className || el.tagName);
  });
  assert.deepEqual(issues, [], 'Horizontal overflow in ' + issues.join(', '));
}
async function session(page) {
  return page.evaluate(() => JSON.parse(sessionStorage.getItem('digicell.practice.v1')));
}
async function haveBalance(page, mobile, wallet, count) {
  await wait(page,'[data-mobile]');
  assert.equal(await page.locator('[data-mobile]').last().textContent(),mobile + ' ₼');
  assert.equal(await page.locator('[data-wallet]').last().textContent(),wallet + ' ₼');
  assert.equal(await page.locator('.active-pack').count(),count);
}
async function requestQuote(page) {
  await click(page,'Paketlər');
  await click(page,'Təklif al');
  await wait(page,'[data-act=confirm]');
  assert.match(await page.locator('.proposal').last().innerText(),/3 GB · 28 gün/);
  assert.match(await page.locator('.proposal').last().innerText(),/9,00/);
}

async function layout(browser,width,height,scale) {
  const ctx = await context(browser,width,height);
  const page = await launchPage(ctx);
  await page.evaluate(value => { document.documentElement.style.fontSize = value+'%'; },scale);
  const prefix = width + '-' + scale;
  await fits(page);
  await snap(page,prefix+'-home');
  await click(page,'Hesabım');
  await click(page,'Məbləğləri gizlət');
  assert.doesNotMatch(await page.locator('#summary').innerText(),/6,00/);
  await click(page,'Məbləğləri göstər');
  await page.locator('.tariff').click();
  await wait(page,'#detail');
  await fits(page);
  await click(page,'Bağla');
  await click(page,'Ana səhifəyə qayıt');
  await button(page,'Söhbətə başlayaq').focus();
  await page.keyboard.press('Enter');
  await wait(page,'#input');
  await fits(page);
  await snap(page,prefix+'-chat');
  await click(page,'Paketlər');
  await fits(page);
  await snap(page,prefix+'-plan');
  const wallet = page.locator('#wallet');
  await wallet.focus();
  await page.keyboard.press('Space');
  assert.match(await page.locator('#forecast').innerText(),/2 GB/);
  await page.keyboard.press('Space');
  await page.locator('#budget').fill('3,99');
  assert.equal(await page.locator('[data-act=offer]').count(),0);
  await page.locator('#budget').fill('9');
  await click(page,'7 gün');
  assert.match(await page.locator('#forecast').innerText(),/2 GB/);
  await click(page,'Hamısı');
  await click(page,'Önizləməyə bax · 3 GB');
  await click(page,'Bu paketi seç');
  await page.keyboard.press('Enter');
  await wait(page,'[data-act=confirm]');
  assert.equal(await page.evaluate(() => document.activeElement.className),'card proposal');
  await fits(page);
  await snap(page,prefix+'-quote');
  await click(page,'NET-01');
  await wait(page,'#detail');
  await fits(page);
  await page.keyboard.press('Escape');
  await click(page,'İmtina edirəm');
  await wait(page,'#input');
  assert.equal(await page.locator('[data-act=confirm]').count(),0);
  await click(page,'Hesabım');
  await haveBalance(page,'6,00','5,00',0);
  await fits(page);
  await click(page,'Yoxla');
  assert.equal(await page.locator('#sample').inputValue(),'');
  await page.locator('#sample').fill('Abunə üçün günlük haqq 0,45 AZN');
  await click(page,'Mətni araşdır');
  assert.match(await page.locator('#analysis').innerText(),/13,50/);
  await fits(page);
  await ctx.close();
  console.log('Layout, keyboard, preview, sources and refusal OK',prefix);
}

async function recovery(browser, delivered) {
  const ctx = await context(browser,390,844);
  const timeoutTest = delivered && process.env.UI_SLOW === '1';
  let unblock, started;
  const withheld = new Promise(resolve => { unblock = resolve; });
  let starts = 0, confirmations = 0, checkFailures = 2, approvedId, firstCheck, elapsed;
  const checks = [];
  const page = await ctx.newPage();
  page.on('request', r => { if (r.url() === origin + '/ui/start') starts++; });
  await page.route('**/ui/message', async route => {
    const data = route.request().postDataJSON();
    if (data.message === approval) {
      confirmations++;
      approvedId = data.client_id;
      if (delivered) {
        started = performance.now();
        const response = await route.fetch();
        elapsed = Math.round(performance.now() - started);
        const result = await response.json();
        assert.equal(result.kind,'success');
        assert.equal(result.account.mobile_q,0);
        assert.equal(result.account.wallet_q,200);
        assert.equal(result.account.packs.length,1);
        if (timeoutTest) await withheld;
      }
      return route.abort('connectionreset');
    }
    if (confirmations) {
      assert.equal(data.message,balance);
      assert.deepEqual(data.planner,{});
      checks.push(data.client_id);
      if (checkFailures-- > 0) {
        firstCheck ??= data.client_id;
        return route.abort('internetdisconnected');
      }
    }
    return route.continue();
  });
  await page.goto(url);
  await wait(page,'#home');
  const initial = await session(page);
  await requestQuote(page);
  await page.locator('[data-act=confirm]').evaluate(el => {el.click();el.click();});
  try {
    await page.locator('[data-act=check]').waitFor({timeout:timeoutTest ? 30000 : 10000});
  } finally { unblock(); }
  if (timeoutTest) {
    const ms = Math.round(performance.now() - started);
    assert.ok(ms >= 22500 && ms < 30000);
    console.log('Withheld confirmation, browser timeout:',ms,'ms');
  }
  const pending = await session(page);
  assert.ok(pending.pending === approvedId && approvedId);
  assert.deepEqual(Object.keys(pending).sort(),['check','pending','session']);
  assert.equal(await page.locator('[data-act=confirm]').count(),0);
  await page.reload();
  await wait(page,'[data-act=check]');
  const interrupted = await session(page);
  assert.ok(interrupted.pending === approvedId && interrupted.check === firstCheck && approvedId !== firstCheck);
  await click(page,'Nəticəni yoxla');
  await wait(page,'[data-mobile]');
  assert.ok(checks.length === 3 && checks.every(k => k === firstCheck));
  assert.ok((await session(page)).session === initial.session);
  assert.equal(await page.locator('[data-act=confirm],.ok').count(),0);
  const expected = delivered ? ['0,00','2,00',1] : ['6,00','5,00',0];
  await haveBalance(page,...expected);
  if (delivered) await snap(page,'390-recovered');
  await page.reload();
  await wait(page,'.past');
  await click(page,'Hesabım');
  await haveBalance(page,...expected);
  assert.equal(starts,1);
  assert.equal(confirmations,1);
  await ctx.close();
  console.log(delivered ? 'Lost receipt, split and reload OK (' + elapsed + ' ms)' :
    'Unsent confirmation, failed check and reload OK');
}

async function isolation(browser) {
  const ctx = await context(browser,320,640);
  const page = await launchPage(ctx);
  const created = ctx.waitForEvent('page');
  await page.evaluate(() => { window.open(location.href, '_blank'); });
  const other = await created;
  await wait(other,'#home');
  assert.ok((await session(page)).session !== (await session(other)).session);
  await requestQuote(page);
  await button(page,'Təsdiq edirəm').focus();
  await page.keyboard.press('Enter');
  await wait(page,'.ok');
  await snap(page,'320-success');
  await click(page,'Hesabım');
  await haveBalance(page,'0,00','2,00',1);
  await click(other,'Hesabım');
  await haveBalance(other,'6,00','5,00',0);
  await click(other,'DigiCell');
  const code = String(100000 + Math.floor(Math.random()*900000));
  await other.route('**/ui/message', async route => {
    // Deliberately inject an echo into a real support turn to test all display sinks.
    const response = await route.fetch();
    const data = await response.json();
    data.reply = 'OTP ' + code;
    data.summary = 'PIN ' + code;
    return route.fulfill({response,json:data});
  }, {times:1});
  await other.locator('#input').fill('Sınaq kodu ' + code.slice(0,3) + ' ' + code.slice(3));
  await other.keyboard.press('Enter');
  await wait(other,'[data-copy]');
  async function masked() {
    assert.ok(await other.evaluate(code => ![document.body.innerHTML,JSON.stringify(localStorage),
      JSON.stringify(sessionStorage),JSON.stringify(history.state)].some(text => text.includes(code)),code));
    assert.deepEqual(Object.keys(await session(other)),['session']);
  }
  await masked();
  assert.match(await other.locator('.mine').textContent(),/••••/);
  assert.match(await other.locator('.reply .card').innerText(),/PIN ••••/);
  await click(other,'Tarixçə');
  await masked();
  assert.match(await other.locator('.record').innerText(),/••••/);
  await other.route('**/ui/message', route => route.fulfill({status:410,json:{detail:'Expired'}}));
  await other.reload();
  await wait(other,'[data-act=new]');
  const old = await session(other);
  await click(other,'Yeni sınaq hesabı aç');
  await wait(other,'#home');
  assert.ok(old.session !== (await session(other)).session);
  await ctx.close();
  console.log('Isolated opener, keyboard purchase, redaction and expiration OK');
}

async function scenarios(browser) {
  const ctx = await context(browser,390,844);
  const page = await launchPage(ctx);
  for (const fixture of ['blocked','reject_once','lost_once']) {
    await click(page,'Hesabım');
    await click(page,'Sınaq hesabını dəyiş');
    await page.locator('[data-fixture="'+fixture+'"]').click();
    await wait(page,'#home');
    if (fixture === 'blocked') {
      await click(page,'Paketlər');
      assert.equal(await page.locator('[data-act=offer]').count(),0);
      continue;
    }
    await requestQuote(page);
    await click(page,'Təsdiq edirəm');
    await wait(page,'#input');
    const paid = fixture === 'lost_once';
    assert.equal(await page.locator('.ok').count(),paid ? 1 : 0);
    await click(page,'Hesabım');
    if (paid) await haveBalance(page,'0,00','2,00',1);
    else await haveBalance(page,'6,00','5,00',0);
  }
  await ctx.close();
  console.log('Blocked line, rejected payment and recovered server receipt OK');
}


async function interactions(browser) {
  const ctx = await context(browser,390,844);
  const page = await launchPage(ctx);
  let requests = 0;
  page.on('request', r => {
    if (r.url() === origin+'/ui/message') requests++;
  });
  await click(page,'Açıq rejimə keç');
  assert.equal(await page.locator('html').getAttribute('data-theme'),'light');
  await click(page,'Tünd rejimə keç');
  await snap(page,'390-dark-home');
  assert.equal(await page.locator('html').getAttribute('data-theme'),'dark');
  await click(page,'Hərəkəti başlat');
  assert.equal(await page.locator('body').evaluate(el => el.classList.contains('paused')),false);
  await click(page,'Hərəkəti dayandır');
  await click(page,'Şübhəli SMS-i yoxla');
  assert.match(await page.locator('#input').inputValue(),/dələduzluq baxımından yoxla/);
  assert.equal(requests,0,'Opening Shield must only prepare an editable draft');
  await page.locator('#input').fill('SMS gəlib, bank əməkdaşı OTP istəyir. Öz balansım nə qədərdir?');
  await click(page,'Göndər');
  await wait(page,'.reply');
  assert.match(await page.locator('.reply').last().innerText(),/Yüksək risk/);
  assert.match(await page.locator('.reply').last().innerText(),/6,00 AZN/);
  assert.equal(await page.locator('[data-act=confirm]').count(),0);
  await click(page,'Ana səhifəyə qayıt');
  await page.locator('#home [data-open="support"]').click();
  await click(page,'Xəttim aktivdir?');
  await wait(page,'.turn:nth-of-type(2) .reply');
  await click(page,'Tarixçə');
  await page.locator('.record').first().click();
  await wait(page,'.turn');
  await click(page,'Ana səhifəyə qayıt');
  await page.locator('.hero-mascot').click();
  await wait(page,'#hello.visible');
  await click(page,'Yaz');
  await wait(page,'#input');
  await page.locator('#input').fill(balance);
  await page.keyboard.press('Shift+Enter');
  assert.equal(requests,2);
  await click(page,'Göndər');
  await wait(page,'.turn:nth-of-type(3) .reply');
  await haveBalance(page,'6,00','5,00',0);
  await snap(page,'390-dark-balance');
  await page.reload();
  await wait(page,'.past');
  assert.equal(await page.locator('html').getAttribute('data-theme'),'dark');
  await page.locator('.past summary').click();
  assert.equal(await page.locator('.past li').count(),3);
  assert.equal(await page.locator('[data-act=confirm]').count(),0);
  await click(page,'Açıq rejimə keç');
  // Only the customer's separate, explicit close command can end the hold.
  await page.locator('#input').fill('Şübhəli söhbəti dayandırdım, alışa qayıdaq');
  await click(page,'Göndər');
  await page.locator('.reply').last().filter({hasText:'Hadisəni bağladım'}).waitFor();
  await click(page,'Ana səhifəyə qayıt');
  await page.locator('[data-plan="NET-01"]').click();
  await click(page,'Bu paketi seç');
  await click(page,'Təklif al');
  await click(page,'Pulqabımdan istifadə etmə');
  await wait(page,'#input');
  assert.equal(await page.locator('.ok').count(),0);
  await click(page,'Hesabım');
  await haveBalance(page,'6,00','5,00',0);
  await click(page,'Paketlərə bax');
  assert.equal(await page.locator('#wallet').isChecked(),false);
  await ctx.close();
  console.log('Dark/light, motion, shortcuts, balance, history, catalogue and wallet refusal OK');
}

async function connectivity(browser) {
  const ctx = await context(browser,430,932);
  const page = await ctx.newPage();
  await page.route('**/ui/config',route => route.fulfill({status:503,json:{}}),{times:1});
  await page.goto(url);
  await wait(page,'[data-act=connect]');
  assert.match(await page.locator('#gateway').innerText(),/Server müvəqqəti/);
  await click(page,'Yenidən qoşul');
  await wait(page,'#home');
  await click(page,'Söhbətə başlayaq');
  let sent = 0;
  page.on('request', r => { if (r.url() === origin+'/ui/message') sent++; });
  await page.locator('#input').fill(balance);
  await ctx.setOffline(true);
  await wait(page,'#network');
  assert.match(await page.locator('#network').innerText(),/bağlantısı kəsilib/);
  assert.equal(await button(page,'Göndər').isDisabled(),true);
  await ctx.setOffline(false);
  await page.locator('#network').waitFor({state:'hidden'});
  assert.equal(sent,0);
  let resume;
  const delay = new Promise(resolve => { resume = resolve; });
  await page.route('**/ui/message',async route => {
    await delay;
    await route.continue();
  },{times:1});
  await page.locator('#input').press('Enter');
  try {
    await wait(page,'.typing');
    await page.locator('.typing #waiting').filter({hasText:'Cavab gecikir'}).waitFor();
    assert.equal(await page.locator('#waiting').count(),1);
    assert.equal(sent,1);
  } finally { resume(); }
  await haveBalance(page,'6,00','5,00',0);
  assert.equal(await page.locator('.typing').count(),0);
  await ctx.close();
  console.log('Unavailable service, offline draft, typing, slow response and manual send OK');
}

async function reloadDuringConfirmation(browser) {
  const ctx = await context(browser,390,844);
  const page = await launchPage(ctx);
  const initial = await session(page);
  await requestQuote(page);
  let release, received;
  const done = new Promise(resolve => { received = resolve; });
  const interrupted = new Promise(resolve => { release = resolve; });
  let confirmations = 0;
  await page.route('**/ui/message', async route => {
    const request = route.request().postDataJSON();
    if (request.message !== approval) {
      assert.equal(request.message,balance);
      return route.continue();
    }
    confirmations++;
    const response = await route.fetch();
    assert.equal((await response.json()).kind,'success');
    received();
    await interrupted;
    await route.abort().catch(() => {});
  });
  await click(page,'Təsdiq edirəm');
  try {
    let timer;
    try {
      await Promise.race([done,new Promise((_,reject) => {
        timer = setTimeout(() => reject(Error('Missing receipt')),8000);
      })]);
    } finally { clearTimeout(timer); }
    // Model an installed older UI updating after the payment was sent.
    await page.evaluate(() => {
      for (const suffix of ['', '.topics']) {
        const key = 'digicell.practice.v1' + suffix;
        const saved = sessionStorage.getItem(key);
        if (saved !== null) sessionStorage.setItem('ayla.practice.v1' + suffix, saved);
        sessionStorage.removeItem(key);
      }
      localStorage.removeItem('DigiCell_App-theme');
      localStorage.setItem('NEBZ_App-theme','light');
    });
    await page.reload();
    await haveBalance(page,'0,00','2,00',1);
    assert.ok((await session(page)).session === initial.session);
    assert.equal(await page.evaluate(()=>sessionStorage.getItem('ayla.practice.v1')),null);
    assert.equal(await page.locator('html').getAttribute('data-theme'),'light');
    assert.equal(await page.locator('[data-act=confirm]').count(),0);
    assert.equal(confirmations,1);
  } finally { release(); await ctx.close(); }
  console.log('Reload during confirmation without duplicate debit OK');
}

async function upgradeCache(browser) {
  const ctx = await browser.newContext({serviceWorkers:'allow'});
  try {
    const page = await ctx.newPage();
    await page.goto(origin + '/health');
    const supported = await page.evaluate(() => 'serviceWorker' in navigator);
    if (!supported) return;
    await page.evaluate(async () => {
      for (const name of ['nebz-app-v2', 'nebz-app-ayla-v4', 'nebz-app-v13', 'digicell-app-v13', 'unrelated']) {
        const cache = await caches.open(name);
        await cache.put('/static/index.html', new Response('obsolete demo'));
      }
    });
    await page.goto(origin + '/');
    await page.waitForFunction(() => !!navigator.serviceWorker.controller, null, {timeout:15000});
    const names = await page.evaluate(() => caches.keys());
    assert.ok(names.includes('unrelated'));
    for (const old of ['nebz-app-v2','nebz-app-ayla-v4','nebz-app-v13','digicell-app-v13'])
      assert.ok(!names.includes(old),'Retired cache remains: '+old);
    assert.equal(names.filter(n=>n.startsWith('digicell-app-')).length,1);
    await ctx.setOffline(true);
    const offline = await page.evaluate(async () => {
      const html = await (await fetch('/static/index.html')).text();
      const config = await fetch('/ui/config', {cache:'no-store'}).catch(()=>null);
      return [html.includes('DigiCell'), html.includes('obsolete demo'), config === null];
    });
    assert.deepEqual(offline, [true,false,true]);
    console.log('Old UI caches removed, offline assets current, API uncached');
  } finally { await ctx.close(); }
}

async function animatedDigiCell(browser) {
  const ctx = await context(browser,390,844);
  // Offline: real browser audio decoding, intercepted transcription only.
  await ctx.route('**/ui/transcribe', route => route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({text:'Bəli, təsdiq edirəm.'})}));
  try {
    const page = await launchPage(ctx);
    assert.equal(await page.locator('.soft-purple').evaluate(el=>getComputedStyle(el).opacity),'1');
    assert.equal(await page.locator('#balance').textContent(),'6,00 ₼');
    const requests = [], alertReads = [];
    page.on('request',req=>{
      if (req.method() !== 'POST') return;
      if (req.url() === origin+'/ui/alerts') {
        // Read-only operator notices run when chat opens. They must never
        // carry a message, confirmation or payment payload.
        const body = req.postDataJSON();
        assert.deepEqual(Object.keys(body),['session']);
        assert.match(body.session,/^[\w-]{1,128}$/);
        alertReads.push(req.url());
      } else if (!req.url().endsWith('/ui/transcribe')) requests.push(req.url());
    });
    await page.emulateMedia({reducedMotion:'no-preference'});
    const running = async (selector, name) => {
      await page.waitForFunction(([s,n])=>document.querySelector(s)?.getAnimations().some(
        a=>a.animationName === n && a.playState === 'running' && a.currentTime > 5), [selector,name],{timeout:4200});
    };
    await running('.robot-hand','waveHello');
    await running('.mascot-float','hoverBot');
    await running('.signal .spark','sweep');
    await running('.float.mint','card');
    const first = await page.locator('.mascot-float').evaluate(el=>getComputedStyle(el).transform);
    await page.waitForFunction(before=>getComputedStyle(document.querySelector('.mascot-float')).transform!==before, first);
    await click(page,'Hərəkəti dayandır');
    await page.waitForFunction(()=>document.querySelector('.robot-hand').getAnimations()[0]?.playState==='paused');
    await click(page,'Hərəkəti başlat');
    await running('.robot-hand','waveHello');
    await click(page,'Göstər');
    await page.locator('#digicell-upload').setInputFiles({
      name:'sample.png', mimeType:'image/png',
      buffer:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+tmQQAAAAASUVORK5CYII=','base64')
    });
    await page.waitForFunction(()=>document.querySelector('#preview img')?.naturalWidth===1);
    await click(page,'Bağla');
    await click(page,'Nümunə SMS');
    await click(page,'Mətni araşdır');
    assert.match(await page.locator('#analysis').innerText(),/13,50/);
    await click(page,'Dəstək al');
    await page.locator('.digicell-support-step').first().click();
    await click(page,'Müraciət xülasəsini hazırla');
    assert.match(await page.locator('#detail').innerText(),/Mobil internet/);
    await click(page,'Bağla');
    await click(page,'Sadə rejim');
    assert.equal(await button(page,'Sadə rejim').getAttribute('aria-pressed'),'true');
    await click(page,'Sadə rejim');
    assert.equal(await button(page,'Sadə rejim').getAttribute('aria-pressed'),'false');
    await click(page,'Ana səhifəyə qayıt');
    await click(page,'Danış');
    const wave = Buffer.alloc(44+16000);
    wave.write('RIFF');wave.writeUInt32LE(wave.length-8,4);wave.write('WAVEfmt ',8);wave.writeUInt32LE(16,16);
    wave.writeUInt16LE(1,20);wave.writeUInt16LE(1,22);wave.writeUInt32LE(16000,24);wave.writeUInt32LE(32000,28);
    wave.writeUInt16LE(2,32);wave.writeUInt16LE(16,34);wave.write('data',36);wave.writeUInt32LE(16000,40);
    for(let i=44;i<wave.length;i+=2)wave.writeInt16LE(i%8<4?800:-800,i);
    await page.locator('#digicell-audio').setInputFiles({name:'voice.wav',mimeType:'audio/wav',buffer:wave});
    await click(page,'Mətnə çevir');
    await page.locator('#voice-review').waitFor();
    assert.equal(await page.locator('#input').inputValue(),'');
    await click(page,'Çata əlavə et');
    await page.waitForFunction(()=>document.querySelector('#input')?.value === 'Bəli, təsdiq edirəm.');
    await running('.digicell-welcome-mascot img','chatFloat');
    assert.deepEqual(requests,[]);
    assert.ok(alertReads.length > 0,'Chat must check read-only operator notices');
    await page.locator('#input').fill('');
    // Closing during microphone permission must stop even a late stream.
    await page.evaluate(() => {
      window.voiceStops=0;
      navigator.mediaDevices.getUserMedia=()=>new Promise(resolve=>{window.voicePermit=()=>resolve({getTracks:()=>[{stop(){window.voiceStops++;}}]});});
    });
    await click(page,'Səsli giriş');
    await click(page,'Səs yaz');
    await page.waitForFunction(()=>!!window.voicePermit);
    await page.locator('#detail').evaluate(el=>el.close());
    await page.waitForFunction(()=>!document.querySelector('#detail').open);
    await page.evaluate(()=>window.voicePermit());
    await page.waitForFunction(()=>window.voiceStops===1);
    assert.deepEqual(requests,[]);
    assert.equal(await page.locator('#input').inputValue(),'');
    await click(page,'Paketlər');
    await running('.digicell-pack-card','packFloat');
    await click(page,'Təklif al');
    await wait(page,'[data-act=confirm]');
    await click(page,'Təsdiq edirəm');
    await wait(page,'.ok');
    assert.equal(requests.length,2);
    await click(page,'Əsas');
    assert.equal(await page.locator('#balance').textContent(),'0,00 ₼');
    assert.match(await page.locator('#period').textContent(),/Aktiv/);
    await click(page,'Hesabım');
    await click(page,'Məbləğləri gizlət');
    await click(page,'Əsas');
    assert.equal(await page.locator('#balance').textContent(),'••••');
    await click(page,'Hesabım');
    assert.doesNotMatch(await page.locator('.digicell-history-row').innerText(),/9,00/);
    await click(page,'Məbləğləri göstər');
    assert.match(await page.locator('.digicell-history-row').innerText(),/9,00/);
    console.log('DigiCell animations, pause, local image, support, speech draft, live home cards OK');
  } finally { await ctx.close(); }
}

function assertUnpaid(health) {
  assert.ok(health.practice === true && health.provider === 'openai' &&
    health.paid_api_enabled === false, 'Use a local OpenAI practice server with OPENAI_API_KEY empty');
}

async function run() {
  const health = await (await fetch(origin+'/health',{redirect:'error'})).json();
  assertUnpaid(health);
  if (shots) fs.mkdirSync(shots,{recursive:true});
  const engine = safari ? webkit : chromium;
  const browser = await engine.launch({headless:!preview, executablePath:safari ? undefined : process.env.CHROMIUM_BIN || undefined});
  try {
    if (preview) {
      const page = await launchPage(await context(browser,390,844));
      await page.waitForEvent('close',{timeout:0});
      return;
    }
    await animatedDigiCell(browser);
    for (const [w,h] of [[320,640],[390,844],[430,932],[768,1024],[1440,900]]) {
      for (const scale of [100,200]) await layout(browser,w,h,scale);
    }
    await upgradeCache(browser);
    await recovery(browser,true);
    await recovery(browser,false);
    await isolation(browser);
    await scenarios(browser);
    await interactions(browser);
    await connectivity(browser);
    await reloadDuringConfirmation(browser);
    assert.deepEqual(errors,[]);
    console.log('Practice UI OK · server mount');
  } finally { await browser.close(); }
}
module.exports = {assertUnpaid};
if (require.main === module) run().catch(e => { console.error(e); process.exitCode = 1; });
