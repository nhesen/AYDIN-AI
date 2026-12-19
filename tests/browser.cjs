'use strict';
const assert = require('node:assert/strict');
const {chromium} = require('playwright');

async function run() {
  // This suite covers the standalone demo started by node NEBZ_App/server.cjs.
  const origin = 'http://127.0.0.1:' + Number(process.env.UI_PORT || 47824);
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROMIUM_BIN || undefined});
  try {
    for (const [width, height] of [[1440,900],[390,844],[320,640],[844,390]]) {
      const page = await browser.newPage({viewport:{width,height}});
      const errors = [];
      page.on('pageerror', e => errors.push(e.message));
      page.on('response', r => { if (r.status() >= 400) errors.push(r.url()); });
      const click = name => page.getByRole('button',{name,exact:true}).click({timeout:5000});
      await page.goto(origin);
      assert.match(await page.title(), /NƏBZ/);
      await click('Açıq rejimə keç');
      await page.reload();
      await click('Tünd rejimə keç');
      await click('Hərəkəti dayandır');
      await click('Hərəkəti başlat');
      await click('Söhbətə başlayaq');
      await click('Balansımı göstər');
      await page.getByRole('dialog').getByText(/6,00/).first().waitFor({timeout:5000});
      await click('Paketlər');
      assert.equal(await page.getByRole('button',{name:'Önizləməyə bax'}).count(), 3);
      await click('Yoxla');
      await click('Mətni araşdır');
      await page.getByText(/13,50/).first().waitFor({timeout:5000});
      await click('Əsas');
      await page.getByRole('button',{name:'Söhbətə başlayaq'}).waitFor();
      assert.deepEqual(errors, []);
      await page.close();
    }
  } finally { await browser.close(); }
}
run().catch(e => { console.error(e); process.exitCode = 1; });
