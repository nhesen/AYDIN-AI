'use strict';
// Run against the isolated offline practice server; no model or microphone calls.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {chromium}=require('playwright');
const origin='http://127.0.0.1:'+Number(process.env.UI_PORT||8080);
const url=origin+'/static/index.html';
const click=(page,name)=>page.getByRole('button',{name,exact:true}).click();
const panel=page=>page.locator('#digicell-signs');
const errors=[];
async function ready(page) {
  await page.goto(url);await page.locator('#home').waitFor();
}
async function sign(page,text) {
  await page.evaluate(t=>window.DigiCellSigns.open(t),text);
  await page.locator('[data-sign-action=play]:enabled').waitFor();
}
async function close(page) {await click(page,'İşarə pəncərəsini bağla');}
async function fits(page) {
  const overflow=await panel(page).evaluate(root=>[root,...root.querySelectorAll('*')].filter(el=>
    el.clientWidth&&el.scrollWidth>el.clientWidth+2).map(el=>el.className||el.tagName));
  assert.deepEqual(overflow,[]);
  const rect=await panel(page).boundingBox(),size=page.viewportSize();
  assert.ok(rect.x>=0&&rect.y>=0&&rect.x+rect.width<=size.width+1&&rect.y+rect.height<=size.height+1);
}
(async()=>{
  const browser=await chromium.launch({headless:true});
  try {
    const ctx=await browser.newContext({viewport:{width:390,height:844},serviceWorkers:'block'});
    ctx.setDefaultTimeout(10000);
    const page=await ctx.newPage();
    page.on('pageerror',e=>errors.push(String(e)));
    let downloads=0,posts=0,external=0;
    page.on('request',r=>{
      if(r.url().endsWith('/assets/signs/azsl.json'))downloads++;
      // The existing app polls read-only notices every 15 seconds independently.
      // Count every other POST, including all service/payment/session requests.
      if(r.method()==='POST'&&new URL(r.url()).pathname!=='/ui/alerts')posts++;
      if(!r.url().startsWith(origin)&&!r.url().startsWith('data:'))external++;
    });
    await ready(page);
    assert.equal(downloads,0,'No dictionary startup download');
    await click(page,'Söhbətə başlayaq');
    await page.locator('#input').fill('Balansımı göstər');
    await click(page,'Göndər');
    await page.locator('[data-sign-message]').last().waitFor();
    const before=posts;
    await page.locator('[data-sign-message]').last().click();
    await page.locator('[data-sign-action=play]:enabled').waitFor();
    assert.equal(downloads,1);
    assert.match(await page.locator('[data-sign-transcript]').textContent(),/6[,.]00/);
    await fits(page);
    await click(page,'Başlat');
    const first=await page.locator('canvas').evaluate(c=>c.toDataURL());
    await page.waitForTimeout(350);
    const later=await page.locator('canvas').evaluate(c=>c.toDataURL());
    assert.notEqual(first,later,'Recorded hand frames animate');
    await click(page,'Dayandır');
    const paused=await page.locator('canvas').evaluate(c=>c.toDataURL());
    await page.waitForTimeout(150);
    assert.equal(paused,await page.locator('canvas').evaluate(c=>c.toDataURL()));
    await page.getByLabel('İşarə sürəti').selectOption('.5');
    await click(page,'Növbəti işarə');
    await click(page,'Əvvəlki işarə');
    const spell=page.locator('[data-sign-action=spell]');
    const count=async()=>Number((await page.locator('[data-sign-status]').textContent()).split('/')[1]);
    const short=await count();
    await spell.click();assert.ok(await count()>short);
    await spell.click();assert.equal(await count(),short);
    await click(page,'Avatarı böyüt');
    await fits(page);
    await page.keyboard.press('Escape');
    assert.equal(await panel(page).isVisible(),false);
    assert.equal(await page.evaluate(()=>document.activeElement.hasAttribute('data-sign-message')),true);
    assert.equal(posts,before,'Signing controls must not send service/payment requests');
    await click(page,'Hesabım');await click(page,'Məbləğləri gizlət');await click(page,'DigiCell');
    await page.locator('[data-sign-message]').last().click();
    await page.locator('[data-sign-action=play]:enabled').waitFor();
    assert.doesNotMatch(await page.locator('[data-sign-transcript]').textContent(),/6[,.]00|5[,.]00/);
    await close(page);
    await click(page,'Hesabım');await click(page,'Məbləğləri göstər');

    // An approval rendered by the avatar is never an authorization.
    await click(page,'Paketlər');await click(page,'Təklif al');
    await page.locator('[data-act=confirm]').waitFor();
    const quote=await page.locator('.proposal').last().innerText();
    const beforeQuote=posts;
    await sign(page,'Bəli, təsdiq edirəm. 12,30 AZN ödəmə.');
    await click(page,'Başlat');await page.waitForTimeout(300);await close(page);
    assert.equal(posts,beforeQuote);
    assert.equal(await page.locator('.proposal').last().innerText(),quote);
    await click(page,'Hesabım');
    assert.equal(await page.locator('[data-mobile]').last().textContent(),'6,00 ₼');
    assert.equal(await page.locator('[data-wallet]').last().textContent(),'5,00 ₼');
    assert.equal(await page.locator('.active-pack').count(),0);
    await click(page,'DigiCell');
    await page.locator('[data-act=confirm]').waitFor();
    await click(page,'Təsdiq edirəm');await page.locator('.ok').waitFor();
    await click(page,'Hesabım');
    assert.equal(await page.locator('[data-mobile]').last().textContent(),'0,00 ₼');
    assert.equal(await page.locator('[data-wallet]').last().textContent(),'2,00 ₼');
    assert.equal(await page.locator('.active-pack').count(),1);

    await sign(page,'Balans');
    assert.equal(await page.locator('[data-sign-action=spell]').getAttribute('aria-pressed'),'true');
    assert.equal(await count(),6);
    await close(page);
    await sign(page,'<img src=x onerror=alert(1)> İnternet 12,30 AZN.');
    assert.equal(await panel(page).locator('[data-sign-transcript] img').count(),0);
    assert.match(await page.locator('[data-sign-transcript]').textContent(),/<img/);
    await page.evaluate(()=>window.DigiCellSigns.available(false));
    assert.equal(await panel(page).isVisible(),false);
    assert.equal(await page.locator('[data-sign-transcript]').textContent(),'');
    assert.equal(await page.locator('#digicell-sign-toggle').isVisible(),false);
    await page.evaluate(()=>window.DigiCellSigns.available(true));
    for(const width of [320,390,1280]) {
      await page.setViewportSize({width,height:width===320?640:900});
      await sign(page,'Salam internet pul manat bank kart gün kömək təşəkkür ə');
      if(await panel(page).evaluate(el=>el.classList.contains('is-expanded')))await click(page,'Avatarı kiçilt');
      await fits(page);
      if(process.env.SIGN_SCREENSHOTS){
        await page.screenshot({path:process.env.SIGN_SCREENSHOTS+'/sign-'+width+'.png'});
      }
      // Source frames, not invented keyframes: capture word and alphabet poses.
      if(width===390&&process.env.SIGN_SCREENSHOTS) {
        for(const [name,text]of [['internet','internet'],['pay','ödəniş'],['letter','ə']]) {
          await sign(page,text);await click(page,'Başlat');await page.waitForTimeout(650);await click(page,'Dayandır');
          await page.screenshot({path:process.env.SIGN_SCREENSHOTS+'/sign-'+name+'.png'});
        }
      }
      await close(page);
    }
    assert.equal(downloads,1,'Reuse only static dictionary, never persist reply text');
    assert.equal(external,0);
    await ctx.close();

    // A delayed static asset must not resurrect a closed/session-cleared panel.
    const delayed=await browser.newContext({serviceWorkers:'block'});
    const p2=await delayed.newPage();
    let release,entered;
    const hold=new Promise(r=>release=r),started=new Promise(r=>entered=r);
    await p2.route('**/assets/signs/azsl.json',async route=>{entered();await hold;await route.continue();});
    await ready(p2);
    await p2.evaluate(()=>{window.DigiCellSigns.open('İnternet');});
    await started;
    await p2.evaluate(()=>window.DigiCellSigns.available(false));
    release();
    await p2.waitForTimeout(200);
    assert.equal(await panel(p2).isVisible(),false);
    assert.equal(await p2.locator('[data-sign-transcript]').textContent(),'');
    await delayed.close();

    // Missing or invalid data leaves the original text available, with no fake signs.
    const bad=await browser.newContext({serviceWorkers:'block'});
    const p3=await bad.newPage();
    await p3.route('**/assets/signs/azsl.json',route=>route.fulfill({json:{version:1,language:'asl'}}));
    await ready(p3);await p3.evaluate(()=>window.DigiCellSigns.open('Ləğv etmə. 12,30 AZN.'));
    assert.match(await p3.locator('[data-sign-status]').textContent(),/açmaq olmadı/);
    assert.equal(await p3.locator('[data-sign-action=play]').isDisabled(),true);
    assert.equal(await p3.locator('[data-sign-transcript]').textContent(),'Ləğv etmə. 12,30 AZN.');
    await bad.close();
    assert.deepEqual(errors,[]);
    console.log('AzSL browser: lazy assets, animated/pause controls, 320/390/1280 layouts, privacy, XSS, lifecycle, exact amounts and explicit-only payment: passed');
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});

