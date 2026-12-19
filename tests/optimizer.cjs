'use strict';
// Run with node tests/optimizer.cjs. Load the same package planner as the practice UI without a DOM.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const file = require.resolve('../DigiCell_App/optimizer.js');
const plan = vm.runInNewContext(fs.readFileSync(file, 'utf8') + '\nplanPackages;', {}, {filename: file});

// Deliberately unsorted. Prices, balances and budgets are in qəpik.
const packs = [
  {id: 'NET-02', gb: 6, days: 28, price: 1200},
  {id: 'NET-09', gb: 2, days: 7, price: 400},
  {id: 'NET-01', gb: 3, days: 28, price: 900},
];
let cases = 0;
for (const mobile_q of [0, 175, 400, 600, 900, 1200, 1500])
for (const wallet_q of [0, 224, 300, 500, 1200])
for (const used_pct of [null, 94, 95])
for (const line_status of ['active', 'outgoing_blocked'])
for (const budget of [null, 0, 399, 400, 899, 900, 1199, 1200])
for (const days of ['all', '7', '28'])
for (const wallet of [false, true]) {
  const account = {mobile_q, wallet_q, line_status,
    packs: used_pct === null ? [] : [{pack_id: 'NET-02', used_pct}]};
  const before = JSON.stringify(account);
  const {options, best, choice} = plan({account, packs, days, budget, wallet});
  const funds = mobile_q + (wallet ? wallet_q : 0);
  const limit = line_status === 'active' ? Math.min(funds, budget ?? 0) : 0;
  const inPeriod = packs.filter(p => days === 'all' || p.days === Number(days));
  const eligible = inPeriod.filter(p => p.price <= limit && (p.gb === 6 || used_pct !== 94));
  const expected = Math.max(0, ...eligible.map(p => p.gb));
  assert.equal(options.length, inPeriod.length);
  assert.equal(best?.gb ?? 0, expected, before);
  assert.equal(choice, best);
  for (const p of options) {
    assert.ok(inPeriod.some(row => row.id === p.id));
    assert.equal(!p.reason, eligible.some(row => row.id === p.id));
    if (!p.reason) {
      assert.equal(p.mobile, Math.min(p.price, mobile_q));
      assert.equal(p.wallet, p.price - p.mobile);
      assert.ok(p.wallet <= (wallet ? wallet_q : 0));
    }
  }
  assert.equal(JSON.stringify(account), before, 'A preview must not change the account');
  cases++;
}
assert.equal(cases, 10080);

const account = {line_status:'active', mobile_q:600, wallet_q:500, packs:[]};
const preview = overrides => plan({account, packs, days:'all', budget:1200, wallet:true, ...overrides});
assert.equal(preview({selected:'NET-09'}).choice.gb, 2);
assert.equal(preview({selected:'NET-02'}).choice.gb, 3);
assert.equal(preview({wallet:false, days:'28'}).choice, undefined);
const low = preview({days:'7', account:{...account, mobile_q:175, wallet_q:224}});
assert.match(low.options[0].reason, /0,01 ₼ çatmır/);
const latest = [{pack_id:'NET-02', used_pct:10}, {pack_id:'NET-09', used_pct:0}];
assert.equal(preview({account:{...account, packs:latest}}).choice.gb, 3);
assert.equal(preview({account:{...account, packs:[{pack_id:'NET-02'}]}}).choice, undefined);
assert.equal(preview({reserve_mobile:200}).best.id, 'NET-09');
assert.equal(preview({reserve_mobile:201}).best, undefined);
assert.equal(preview({combined_reserve:200}).best.id, 'NET-01');
assert.equal(preview({combined_reserve:201}).best.id, 'NET-09');
assert.equal(preview({wallet_floor:201}).best.id, 'NET-09');
assert.equal(preview({mobile_cap:399}).best, undefined);
assert.equal(preview({corporate:true,days:'7'}).choice, undefined);
assert.equal(preview({corporate:true,days:'28'}).choice.id, 'NET-01');
assert.equal(preview({corporate:false,days:'7'}).choice.id, 'NET-09');
console.log('Optimizer OK — ' + cases + ' combinations and 15 targeted checks.');
