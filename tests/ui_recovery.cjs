'use strict';
// Run against a loopback practice server (AYDIN_PROVIDER=qwen AYDIN_OLLAMA=off).
// UI_PORT defaults to 8080. --preview opens the checked-in screens interactively.
// --served exercises the server's own static mount after integration.
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const {chromium} = require('playwright');
const origin = 'http://127.0.0.1:' + Number(process.env.UI_PORT || 8080);
const url = origin + '/static/index.html';
const root = path.resolve(__dirname, '../static');
const preview = process.argv.includes('--preview');
const served = process.argv.includes('--served');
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
  const ctx = await browser.newContext({viewport:{width,height}, serviceWorkers:'block',reducedMotion:'reduce'});
  ctx.setDefaultTimeout(10000);
  ctx.on('page', page => page.on('pageerror', error => errors.push(error.name)));
  if (!served) {
    // main currently mounts the standalone concept. Substitute only frontend files
    // in this isolated browser. All practice requests still hit the real backend.
    const headers = (await ctx.request.get(url)).headers();
    await ctx.route(origin + '/static/**', route => {
      const file = new URL(route.request().url()).pathname.slice('/static/'.length);
      if (!/^(?:assets\/)?[\w.-]+\.(?:html|css|js|png|svg|woff2|webmanifest)$/.test(file)) return route.abort();
      return route.fulfill({path:path.join(root,file),headers:{
        'cache-control':'no-store','content-security-policy':headers['content-security-policy']
      }});
    });
  }
  return ctx;
}
async function launchPage(ctx) {
  const page = await ctx.newPage();
  await page.goto(url);
  await wait(page,'#home');
  assert.match(await page.title(),/Ayla/);
  return page;
}
async function fits(page) {
  const issues = await page.evaluate(() => {
    const nodes = document.querySelectorAll('html, #surface, .scroll, .scrolling, #workspace *, #home button, #detail');
    return [...nodes].filter(el => el.clientWidth && el.scrollWidth > el.clientWidth + 1 &&
      !el.matches('input,textarea,svg,svg *')).map(el => el.id || el.className || el.tagName);
  });
  assert.deepEqual(issues, [], 'Horizontal overflow in ' + issues.join(', '));
}
async function session(page) {
  return page.evaluate(() => JSON.parse(sessionStorage.getItem('ayla.practice.v1')));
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
  let starts = 0, confirmations = 0, checkFailure = true, approvedId, firstCheck, elapsed;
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
      if (checkFailure) {
        checkFailure = false;
        firstCheck = data.client_id;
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
  assert.deepEqual(Object.keys(pending).sort(),['pending','session']);
  assert.equal(await page.locator('[data-act=confirm]').count(),0);
  await page.reload();
  await wait(page,'[data-act=check]');
  const interrupted = await session(page);
  assert.ok(interrupted.pending === approvedId && interrupted.check === firstCheck && approvedId !== firstCheck);
  await click(page,'Nəticəni yoxla');
  await wait(page,'[data-mobile]');
  assert.ok(checks.length === 2 && checks.every(k => k === firstCheck));
  assert.ok((await session(page)).session === initial.session);
  assert.equal(await page.locator('[data-act=confirm],.ok').count(),0);
  const expected = delivered ? ['0,00','2,00',1] : ['6,00','5,00',0];
  await haveBalance(page,...expected);
  if (delivered) await snap(page,'390-recovered');
  await page.reload();
  await wait(page,'#home');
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
  await click(other,'Ayla');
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

async function run() {
  const health = await (await fetch(origin+'/health')).json();
  assert.ok(health.practice && health.provider !== 'openai','Use a local, unpaid practice server');
  if (shots) fs.mkdirSync(shots,{recursive:true});
  const browser = await chromium.launch({headless:!preview, executablePath:process.env.CHROMIUM_BIN || undefined});
  try {
    if (preview) {
      const page = await launchPage(await context(browser,390,844));
      await page.waitForEvent('close',{timeout:0});
      return;
    }
    for (const [w,h] of [[320,640],[390,844]]) {
      for (const scale of [100,200]) await layout(browser,w,h,scale);
    }
    await recovery(browser,true);
    await recovery(browser,false);
    await isolation(browser);
    await scenarios(browser);
    assert.deepEqual(errors,[]);
    console.log('Practice UI OK · ' + (served ? 'server mount' : 'local static/ + live /ui'));
  } finally { await browser.close(); }
}
run().catch(e => { console.error(e); process.exitCode = 1; });
