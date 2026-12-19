'use strict';
// Optional code-level UI integration test, using an isolated local Chromium context.
// Start run.py first. External hosts are blocked for this test.
const assert = require('node:assert/strict');
const {chromium} = require('playwright');

async function run() {
  const origin = 'http://127.0.0.1:' + Number(process.env.UI_PORT || 8080);
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROMIUM_BIN || undefined});
  try {
    for (const [width,height] of [[1440,900],[390,844],[320,640],[844,390]]) {
      const context = await browser.newContext({viewport:{width,height}, reducedMotion:'reduce'});
      await context.route('**/*', route => {
        if (new URL(route.request().url()).origin === origin) return route.continue();
        return route.abort();
      });
      const page = await context.newPage();
      const errors = [];
      page.on('pageerror', e=>errors.push(e.message));
      page.setDefaultTimeout(7000);
      const layout = async (name) => {
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth + 1),
          name + ' overflow ' + width);
        if (process.env.UI_SHOTS)
          await page.screenshot({path:process.env.UI_SHOTS+'/'+width+'-'+name+'.png'});
      };
      await page.goto(origin);
      await page.locator('#gateway').waitFor({state:'hidden'});
      await page.evaluate(()=>document.fonts.ready);
      assert.ok(await page.evaluate(()=>[...document.images].every(i=>i.complete && i.naturalWidth>0)));
      await layout('home');

      // Both service menus use the same actions. Opening them must leave a draft intact.
      const draft = 'Tarifim haqqında sualım var';
      const input = page.locator('#input');
      await input.fill(draft);
      if (await page.locator('.more').isVisible()) {
        const summary = page.locator('.more summary');
        await summary.click();
        await page.locator('#service-menu .service').first().waitFor();
        await page.keyboard.press('Escape');
        assert.equal(await page.locator('.more').getAttribute('open'),null);
        assert.ok(await summary.evaluate(el=>document.activeElement===el));
      }
      await page.locator('.quick [data-act="services"]').click();
      assert.deepEqual(await page.locator('#drawbody .service').allTextContents(),
                       await page.locator('#service-menu .service').allTextContents());
      await page.locator('#drawbody .service').filter({hasText:'Balans və pulqabı'}).click();
      await page.locator('.response .money').waitFor();
      assert.equal(await input.inputValue(),draft);
      assert.equal(await page.locator('#composer').count(),1);
      await page.locator('.brand').click();
      assert.equal(await page.locator('#ask #input').inputValue(),draft);
      await page.locator('.feature').scrollIntoViewIfNeeded();
      await page.locator('header.scrolled').waitFor();
      await page.locator('.feature [data-act="try"]').click();
      await page.locator('.payactions').waitFor();
      assert.equal(await input.inputValue(),'');
      assert.equal(await page.locator('.done').count(),0);
      await page.locator('.brand').click();
      await page.locator('#awaitingOffer').click();
      await page.locator('.payactions').waitFor();
      await page.locator('.threadtop button').click();
      await page.locator('#home').waitFor();
      await page.locator('header [data-act="support"]').click();
      await page.locator('.helpgrid .service').first().waitFor();
      await layout('support');
      await page.locator('header [data-act="packs"]').click();
      await page.locator('#budget').fill('8,99');
      await page.locator('[data-filter="28"]').click();
      await page.getByText('Uyğun paket tapılmadı').waitFor();
      await page.locator('#budget').fill('9');
      await layout('planner');
      await page.locator('#forecast button.primary').click();
      await page.locator('.payactions').waitFor();
      await layout('offer');
      await page.locator('.payactions button.primary').click();
      await page.locator('.done').waitFor();
      assert.match(await page.locator('.pair').last().innerText(),/2,00/);
      assert.equal(await page.locator('.payactions').count(),0);
      await layout('success');
      await page.locator('.threadtop button').click();
      await page.locator('#home').waitFor();
      await page.locator('#input').fill('3 GB internet al');
      assert.equal(await page.locator('#input').inputValue(), '3 GB internet al');
      await page.locator('#composer button.send').click();
      await page.locator('.proposal .optout').click();
      await page.getByText(/3,00 AZN çatmır/).first().waitFor();
      await page.locator('#input').fill('Bəli');
      await page.locator('#input').press('Enter');
      await page.getByText(/Təsdiq gözləyən/).first().waitFor();
      assert.equal(await page.locator('.done').count(),0);
      await page.locator('header [data-act="packs"]').click();
      assert.equal(await page.locator('#wallet').isChecked(),false);
      await page.locator('#wallet').check();
      await page.locator('#forecast button.primary').click();
      await page.locator('.payactions').waitFor();
      await page.locator('header [data-act="packs"]').click();
      await page.locator('#wallet').uncheck();
      await page.locator('header [data-act="chat"]').click();
      assert.equal(await page.locator('.payactions').count(),0);
      await page.locator('#input').fill('Bəli');
      await page.locator('#input').press('Enter');
      await page.locator('.pair').last().getByText(/Təsdiq gözləyən qüvvədə olan təklif yoxdur/).waitFor();
      assert.equal(await page.locator('.done').count(),0);
      await page.locator('.threadtop button').click();
      await page.locator('#home').waitFor();
      await page.locator('#input').fill('Büdcəm 9 manatdır, pulqabımdan ən çox 2,99 manat götür.');
      await page.locator('#input').press('Enter');
      await page.locator('#thread .response:not(.unsent)').waitFor();
      await page.locator('header [data-act="packs"]').click();
      assert.equal(await page.locator('#budget').inputValue(),'9');
      assert.equal(await page.locator('#choices [data-volume="3"]').isDisabled(),true);
      assert.match(await page.locator('#forecast').innerText(), /2 GB · 4 ₼/);
      await layout('wallet-limit');
      assert.deepEqual(errors,[]);
      console.log(width+'×'+height+' OK');
      await context.close();
    }
  } finally {await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1});
