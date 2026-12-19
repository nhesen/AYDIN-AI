'use strict';
// node tests/ui.cjs — exercise the real browser scripts and local run.py with no Node dependencies.
const assert = require('node:assert/strict');
const {spawn} = require('node:child_process');
const {once} = require('node:events');
const {createServer} = require('node:net');
const {setTimeout: pause} = require('node:timers/promises');
const vm = require('node:vm');

async function until(ok, description) {
  for (let i = 0; i < 500; i++) {
    if (ok()) return;
    await pause(20);
  }
  assert.fail('Timeout: ' + description);
}

async function localApp(run) {
  const ports = [createServer(), createServer()];
  const [web, service] = await Promise.all(ports.map(async server => {
    server.listen(0, '127.0.0.1');
    await once(server, 'listening');
    return server.address().port;
  }));
  ports.forEach(server => server.close());
  const env = {...process.env, AYDIN_PROVIDER:'qwen', AYDIN_OLLAMA:'off', AYDIN_PRACTICE:'1', PYTHONDONTWRITEBYTECODE:'1'};
  for (const key of ['OPENAI_API_KEY','HP_URL','HP_KIT','AYDIN_STATE_DIR','REDIS_URL']) delete env[key];
  const proc = spawn(env.PYTHON || 'python', ['run.py','--no-browser','--port',web,'--service-port',service],
    {cwd:__dirname + '/..', env, stdio:['ignore','pipe','inherit']});
  let log = '';
  proc.stdout.on('data', chunk => {log += chunk});
  const closed = once(proc, 'close');
  try {
    const url = 'http://127.0.0.1:' + web;
    await until(() => log.includes('AYDIN AI ' + url + '/') || proc.exitCode !== null, 'run.py');
    assert.equal(proc.exitCode, null, log);
    await run(url);
  } finally {
    proc.kill();
    await closed;
  }
}

// A small DOM adapter for event delegation, forms, dialogs and text, with no layout engine.
function makeDom() {
  const nodes = new Map();
  function $(id) {
    if (!nodes.has(id)) nodes.set(id, {
      id, dataset:{}, style:{}, value:'', innerHTML:'', handlers:{}, attributes:{},
      classList:{add(){}, remove(){}}, focus(){}, blur(){}, showModal(){this.open=true}, close(){this.open=false},
      append(child){child.parentNode = this},
      getAttribute(key){return key === 'src' ? '/static/ayla.webp' : this.attributes[key]},
      setAttribute(key, value){this.attributes[key] = value}, removeAttribute(key){delete this.attributes[key]},
      addEventListener(event, fn){this.handlers[event] = fn},
      insertAdjacentHTML(where, html){this.innerHTML += html},
      querySelector:$, querySelectorAll(selector){return selector.includes(',') ? selector.split(',').map($) : []},
    });
    return nodes.get(id);
  }
  const document = $('document');
  document.body = $('body');
  return {document, $};
}

localApp(async url => {
  const {document, $} = makeDom();
  const calls = [], fixtures = new Set();
  let interrupt = 'offline';
  async function request(path, options) {
    assert.match(path, /^\/ui\/(config|start|message)$/);
    const effect = interrupt;
    interrupt = null;
    if (effect === 'offline') return new Response(null,{status:404});
    if (path === '/ui/start') fixtures.add(JSON.parse(options.body).fixture);
    if (path === '/ui/message') calls.push(JSON.parse(options.body));
    if (typeof effect === 'number') return new Response(null,{status:effect});
    const res = await fetch(url + path, options);
    if (effect === 'lost') {await res.text(); throw Error('Response lost after server finished')}
    if (typeof effect === 'function') {
      const data = await res.json();
      effect(data);
      return Response.json(data);
    }
    return res;
  }
  const context = vm.createContext({document, window:{scrollTo(){}}, innerWidth:375, fetch:request,
    setTimeout:(...args) => setTimeout(...args).unref(), clearTimeout, AbortController,
    crypto:require('node:crypto').webcrypto});
  const html = await (await fetch(url + '/')).text();
  for (const file of ['optimizer.js','app.js']) {
    assert.ok(html.includes('/static/' + file));
    const js = await (await fetch(url + '/static/' + file)).text();
    vm.runInContext(js, context, {filename:file});
  }
  const idle = () => until(() => $('#stream').getAttribute('aria-busy') === 'false', 'UI unlock');
  const press = dataset => document.handlers.click({target:{closest:()=>({dataset})}});
  const click = async dataset => {await press(dataset); await idle()};
  const act = name => click({act:name});
  const stream = () => $('#stream').innerHTML;
  const submit = async text => {
    $('#input').value = text;
    $('#input').handlers.input();
    $('#composer').handlers.submit({preventDefault(){}});
    await idle();
  };
  const ask = async (html, pattern) => {
    const q = [...html.matchAll(/data-q="([^"]+)"/g)].map(m => m[1]).find(s => pattern.test(s));
    assert.ok(q, 'Missing action ' + pattern);
    await click({q});
  };
  const budget = value => {
    $('#budget').value = value;
    $('#budget').handlers.input();
  };

  await until(() => $('#gateway').innerHTML.includes('əlçatan deyil'), 'offline notice');
  // Simulate an OpenAI demo configuration. The real local service stays offline.
  interrupt = data => Object.assign(data, {
    provider:'openai', ai_model:'gpt-6.2-astra', ai_mode:'ultrafast', ai_effort:'medium',
  });
  await act('reconnect');
  assert.equal(document.body.dataset.view, 'home');
  await act('demo');
  assert.match($('#drawbody').innerHTML, /gpt-6\.2-astra · Ultrafast · medium/);
  await act('close');
  await act('packs');
  assert.match($('#forecast').innerHTML, /3 GB · 9 ₼/);
  $('#wallet').checked = true;
  budget('8,99');
  assert.match($('#forecast').innerHTML, /2 GB · 4 ₼/);
  await click({filter:'28'});
  assert.match($('#forecast').innerHTML, /Uyğun paket tapılmadı/);
  budget('9.00');
  $('#wallet').checked = false;
  $('#wallet').handlers.change();
  assert.match($('#forecast').innerHTML, /Uyğun paket tapılmadı/);
  $('#wallet').checked = true;
  $('#wallet').handlers.change();
  assert.equal(calls.length, 0, 'Previews must not send chat requests');
  await ask($('#forecast').innerHTML, /^3 GB/);
  assert.match(stream(), /Təsdiq edirəm/);
  await act('home');
  assert.equal($('#awaitingOffer').hidden, false);
  assert.match($('#awaitingOffer').textContent, /3 GB · 9 ₼/);
  await act('chat');
  await click({source:'NET-01'});
  assert.match($('#drawbody').innerHTML, /3 GB/);
  await act('close');
  interrupt = 'lost';
  await ask(stream(), /^Bəli/);
  assert.match(stream(), /Eyni sorğunu yoxla/);
  assert.equal($('#dock').hidden, true);
  await act('account');
  assert.doesNotMatch($('#drawbody').innerHTML, /6,00 ₼/, 'An uncertain balance must not be shown as current');
  await act('packs');
  assert.equal(document.body.dataset.view, 'thread');
  await Promise.all([act('retry'),act('retry')]);
  assert.equal(calls.length, 3);
  assert.deepEqual(calls[1], calls[2]);
  assert.match(stream(), /Paket aktivləşdi/);
  await submit('Balansımı göstər');
  await act('account');
  assert.match($('#drawbody').innerHTML, /2,00 ₼/);
  assert.equal($('#drawbody').innerHTML.match(/<progress /g).length, 1);

  await click({fix:'low'});
  await act('packs');
  assert.match($('#choices').innerHTML, /0,01 ₼ çatmır/);
  await click({fix:'used94'});
  await act('packs');
  assert.match($('#choices').innerHTML, /95% tələb olunur/);
  await click({fix:'used95'});
  await act('packs');
  assert.doesNotMatch($('#choices').innerHTML, /95% tələb olunur/);
  await click({fix:'blocked'});
  await submit('İnternet paketlərini müqayisə et');
  assert.match(stream(), /Xətt bağlıdır/);
  assert.doesNotMatch(stream(), /data-q="\d GB/, 'Blocked packs must not initiate a purchase');

  await click({fix:'split'});
  interrupt = 'lost';
  await submit('<b>Salam</b>');
  await act('history');
  assert.match($('#drawbody').innerHTML, /&lt;b&gt;Salam/);
  const id = $('#drawbody').innerHTML.match(/data-load="(\d+)"/)[1];
  await act('new');
  await act('history');
  await click({load:id});
  await act('retry');
  assert.match(stream(), /&lt;b&gt;Salam/);
  await submit('İnternet paketlərini müqayisə et');
  await ask(stream(), /^3 GB/);
  assert.doesNotMatch(stream(), /data-q="\d GB/, 'Stale cards must no longer offer purchases');
  await ask(stream(), /^Pulqabımdan istifadə etmə/);
  assert.doesNotMatch(stream(), /data-q="Bəli/);
  await act('packs');
  assert.doesNotMatch($('#page').innerHTML, /id="wallet"[^>]*checked/);
  assert.match($('#forecast').innerHTML, /2 GB · 4 ₼/);
  await act('chat');
  await submit('3 GB al');
  assert.doesNotMatch(stream(), /data-q="Bəli/);

  await act('new');
  await submit('Büdcəm 8,99 manatdır');
  await act('packs');
  assert.match($('#page').innerHTML, /id="budget"[^>]*value="8,99"/);
  assert.match($('#forecast').innerHTML, /2 GB · 4 ₼/);
  await ask($('#forecast').innerHTML, /^2 GB/);
  assert.doesNotMatch(calls.at(-1).message, /Büdcəm/);
  await submit('İmtina edirəm');
  await submit('3 GB al');
  assert.match(stream(), /8,99 AZN büdcənizi/);
  assert.doesNotMatch(stream(), /class="payactions"/);
  await submit('Büdcəm 9 manatdır, pulqabımdan ən çox 2,99 manat götür.');
  await submit('İnternet paketlərini müqayisə et');
  assert.doesNotMatch(stream(), /data-q="3 GB/);
  await act('packs');
  assert.match($('#page').innerHTML, /id="budget"[^>]*value="9"/);
  assert.match($('#choices').innerHTML, /Pulqabı limiti 2,99 ₼/);
  assert.match($('#forecast').innerHTML, /2 GB · 4 ₼/);
  budget('10');
  await click({filter:'28'});
  $('#wallet').checked = false;
  $('#wallet').handlers.change();
  assert.doesNotMatch($('#forecast').innerHTML, /Pulqabını da seçsəniz/);
  $('#wallet').checked = true;
  $('#wallet').handlers.change();
  assert.doesNotMatch($('#forecast').innerHTML, /data-q=/);
  await submit('Balansımı göstər');
  await act('packs');
  assert.match($('#page').innerHTML, /id="budget"[^>]*value="10"/);
  assert.doesNotMatch($('#forecast').innerHTML, /data-q=/);
  await submit('Pulqabımdan ən çox 3 manat götür.');
  await act('packs');
  await ask($('#forecast').innerHTML, /^3 GB/);
  assert.match(stream(), /class="payactions"/);

  // A planner edit retires the card immediately and cancels it on the server
  // before the next message, even after leaving the conversation or a retry.
  for (const edit of ['wallet','budget','days','pack']) {
    await act('new');
    await submit('3 GB al');
    assert.match(stream(), /data-q="Bəli/);
    await act('packs');
    const count = calls.length;
    if (edit === 'wallet') {
      $('#wallet').checked = false;
      $('#wallet').handlers.change();
    } else if (edit === 'budget') budget('4');
    else if (edit === 'days') await click({filter:'7'});
    else await click({select:'NET-09'});
    await act('home');
    assert.equal($('#awaitingOffer').hidden, true);
    await act('new');
    await act('history');
    await click({load:$('#drawbody').innerHTML.match(/data-load="(\d+)"/)[1]});
    assert.equal(calls.length, count, 'Edits must not send messages');
    assert.doesNotMatch(stream(), /data-q="Bəli|class="payactions"/);
    assert.match(stream(), /təklif qüvvədən düşdü/);
    if (edit === 'wallet') {
      interrupt = 400;
      await submit('Bəli');
      assert.doesNotMatch(stream(), /class="payactions"/);
      interrupt = 'lost';
    }
    await submit('Bəli');
    if (edit === 'wallet') {
      await act('retry');
      assert.deepEqual(calls.at(-2), calls.at(-1));
      assert.equal(calls.at(-1).planner.wallet, false);
      const collision = await fetch(url + '/ui/message', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({...calls.at(-1), planner:{wallet:true}}),
      });
      assert.equal(collision.status, 409);
    }
    assert.match(stream(), /Təsdiq gözləyən qüvvədə olan təklif yoxdur/, edit);
    assert.doesNotMatch(stream(), /Paket aktivləşdi|class="payactions"/, edit);
    await act('account');
    assert.match($('#drawbody').innerHTML, /6,00 ₼/);
    assert.match($('#drawbody').innerHTML, /5,00 ₼/);
    await act('close');
    if (edit === 'wallet' || edit === 'budget') {
      await submit('3 GB al');
      assert.doesNotMatch(stream(), /data-q="Bəli/, edit);
    }
  }

  await act('new');
  interrupt = data => {data.offer.mobile--; data.offer.wallet++};
  await submit('3 GB əlavə internet paketi al');
  assert.doesNotMatch(stream(), /data-q="Bəli/);
  await act('retry');
  assert.match(stream(), /data-q="Bəli/);
  interrupt = 410;
  await ask(stream(), /^Bəli/);
  assert.match(stream(), /sessiyası bitib/);
  assert.doesNotMatch(stream(), /data-act="retry"/);

  await act('new');
  interrupt = 400;
  await submit('Salam');
  assert.equal($('#input').value, 'Salam');
  assert.equal($('#dock').hidden, false);
  await submit('Salam');
  assert.match(stream(), /Ayla/);
  await act('packs');
  budget('9,');
  assert.equal($('#budget').getAttribute('aria-invalid'), 'true');
  assert.doesNotMatch($('#forecast').innerHTML, /data-q=/);
  for (const [fix, gb, result] of [
    ['standard', 6, '3,00 ₼'], ['exact', 2, '0,00 ₼'], ['wallet', 6, '0,00 ₼'],
    ['weekly', 3, '0,00 ₼'], ['reject_once', 3, 'Alış rədd edildi'], ['lost_once', 3, '2,00 ₼'],
  ]) {
    await click({fix});
    await act('packs');
    await ask($('#forecast').innerHTML, new RegExp('^' + gb + ' GB'));
    if (fix === 'weekly') assert.match(stream(), /Yalnız son paket avtomatik yenilənəcək/);
    await ask(stream(), /^Bəli/);
    assert.ok(stream().includes(result), fix);
    assert.equal(stream().includes('Paket aktivləşdi'), fix !== 'reject_once', fix);
    assert.doesNotMatch(stream(), /data-q="Bəli/);
  }
  await click({fix:'offline'});
  $('#input').value = 'Mənim qaralamam';
  $('#input').handlers.input();
  await act('support');
  await ask($('#page').innerHTML, /^Xaricdəyəm/);
  assert.match(stream(), /rominq/i);
  assert.equal($('#input').value, 'Mənim qaralamam');
  await act('support');
  await ask($('#page').innerHTML, /^Operatorla/);
  assert.match(stream(), /Operator üçün xülasə/);
  // The charge completes, but the adapter cannot verify it and only has the earlier snapshot.
  await click({fix:'split'});
  await submit('Balansımı göstər');
  await submit('3 GB əlavə internet paketi al');
  interrupt = data => Object.assign(data, {
    kind:'support', account_stale:true, source_ids:['HP-07'], reply:'Ödənişin nəticəsini təsdiqləyə bilmədim.',
    summary:'Sifarişi yoxlayın.', suggestions:['3 GB əlavə internet paketi al'],
    account:{...data.account, mobile_q:600, wallet_q:500, packs:[], version:1},
  });
  await ask(stream(), /^Bəli/);
  assert.match(stream(), /Ödənişin nəticəsini təsdiqləyə bilmədim/);
  assert.match(stream(), /Operator üçün xülasə/);
  assert.doesNotMatch(stream(), /class="money"|data-q="[23] GB|data-q="Bəli/);
  assert.equal($('#dock').hidden, true);
  await act('account');
  assert.doesNotMatch($('#drawbody').innerHTML, /6,00 ₼|5,00 ₼/);
  assert.match($('#drawbody').innerHTML, /Balansımı göstər/);
  const before = calls.length;
  await act('packs');
  assert.equal(document.body.dataset.view, 'thread');
  await click({q:'3 GB əlavə internet paketi al'});
  assert.equal(calls.length, before);
  interrupt = 'lost';
  await ask(stream(), /^Balansımı göstər$/);
  assert.equal($('#dock').hidden, true);
  assert.match(stream(), /Sifarişi yoxlayın/);
  await act('retry');
  assert.deepEqual(calls.at(-2), calls.at(-1));
  assert.equal(calls.at(-1).message, 'Balansımı göstər');
  assert.match(stream(), /2,00 ₼/);
  assert.equal($('#dock').hidden, false);
  await act('packs');
  assert.equal(document.body.dataset.view, 'packs');
  assert.match($('#forecast').innerHTML, /Uyğun paket tapılmadı/);
  assert.equal(fixtures.size, 12);
  await act('new');
  // Display actual service tier from the response even when it differs from the requested one.
  interrupt = data => Object.assign(data, {ai_status:'planned', ai_tier:'default', ai_ms:950});
  await submit('DigiMax tarifini yeniləmək istəyirəm');
  assert.match(stream(), /OpenAI sualı təhlil etdi · Standard · 950 ms/);
  interrupt = data => Object.assign(data, {ai_status:'applied', ai_tier:'ultrafast', ai_ms:430});
  await submit('Bəs 3 GB?');
  assert.match(stream(), /Ayla OpenAI-nin şərhindən istifadə etdi · Ultrafast · 430 ms/);
  console.log('UI OK — ' + fixtures.size + ' fixtures, reconnect, planner, sources, lost confirmation, retry, history, validation, stale balance and session recovery.');
}).catch(err => {console.error(err); process.exitCode = 1});
