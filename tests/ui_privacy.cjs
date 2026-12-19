'use strict';
// Exercise the production HTML renderers without network calls or a browser binary.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../DigiCell_App/app.js'), 'utf8');
const stub = {addEventListener() {}};
const context = {
  document:{querySelector:()=>stub, querySelectorAll:()=>[], addEventListener() {}},
  window:{addEventListener() {}},
  navigator:{onLine:true},
};
const injected = source.replace(/\}\)\(\);\s*$/, `
  globalThis.announce = announce;
  globalThis.renderPrivacy = (hidden, items) => {
    privateBalance = hidden;
    config = {sources:{}};
    messages = items;
    return {chat:items.map((m,i)=>turn(m,i,true)).join(''), history:historyPage()};
  };
})();`);
assert.notEqual(injected, source);
vm.runInNewContext(injected, context);
const account = {mobile_q:600, wallet_q:500, packs:[]};
const balance = {kind:'balance', user:'Balansımda 6 manat var?',
  reply:'Mobil balans 6,00 AZN, pulqabı 5,00 AZN.',
  summary:'Nömrədə 6,00 AZN qalır.', account, source_ids:[], suggestions:[]};
const quote = {kind:'quote', user:'3 GB paket 28 gün üçün 9 AZN-dir?',
  reply:'3 GB paket 28 gün üçün 9,00 AZN. Mobil 6,00 AZN, pulqabı 3,00 AZN.',
  account, source_ids:[], offer:{gb:3,days:28,price:900,mobile:600,wallet:300}};
const visible = context.renderPrivacy(false, [balance, quote]);
assert.match(visible.chat, /6,00 AZN/);
assert.match(visible.chat, /9,00 ₼/);
const hidden = context.renderPrivacy(true, [balance, quote]);
for (const html of [hidden.chat, hidden.history]) {
  assert.doesNotMatch(html, /[3569](?:,00)?\s*(?:AZN|₼|manat)/);
  assert.match(html, /••••/);
  assert.match(html, /3 GB/);
  assert.match(html, /28 gün/);
}
// Hide before clipping a long history preview, even if the unit crosses the cutoff.
context.announce(balance.reply);
assert.doesNotMatch(stub.textContent, /6,00|5,00/);
assert.match(stub.textContent, /••••/);
const long = {...balance, reply:'x'.repeat(103)+'6,00 AZN qalıb'};
assert.doesNotMatch(context.renderPrivacy(true,[long]).history, /6,00/);
assert.deepEqual(context.renderPrivacy(false,[balance,quote]), visible);
context.announce(balance.reply);
assert.equal(stub.textContent, balance.reply);
assert.equal(balance.reply,'Mobil balans 6,00 AZN, pulqabı 5,00 AZN.');
console.log('Privacy renderers: balances, quotes, summaries and history hidden; amounts restored; GB/days preserved.');
