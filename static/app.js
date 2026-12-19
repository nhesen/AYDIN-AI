(() => {
  'use strict';
  const $ = selector => document.querySelector(selector);
  const panel = $('#workspace'), detail = $('#detail'), gate = $('#gateway');
  const key = 'ayla.practice.v1';
  const titles = {chat:'Ayla', packages:'Paketlər', account:'Hesabım', support:'Dəstək',
    history:'Tarixçə', detective:'Xərc hesablayıcısı', security:'SMS yoxlaması'};
  const balance = 'Balansımı göstər';
  const approve = 'Bəli, təsdiq edirəm.';
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c =>
    ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
  // A draft is never serialized. Redact private text before rendering a turn,
  // copying a summary or putting a server-provided suggestion into an attribute.
  const redact = text => String(text ?? '')
    .replace(/\b(?:sk-[\w-]{8,}|eyJ[\w-]+\.[\w-]+\.[\w-]+)\b/gi, '••••')
    .replace(/(?:api[_ -]?key|account[_ -]?token|bearer)\s*["':= ]+\S+/gi, '••••')
    .replace(/[^\s@]+@[^\s@]+\.[^\s@]+/gu, '••••')
    .replace(/(?:\+?994|0)[\s(.-]*\d{2}[)\s.-]*\d{3}[\s.-]*\d{2}[\s.-]*\d{2}\b/g, '••••')
    .replace(/((?:otp|p[iıİ]n|parol|şifrə|(?:təsdiq |sınaq )?kod(?:u|um|udur)?|code)[\s:=-]*)(?:\d[ -]?){3,}\d/giu, '$1••••');
  const mask = text => redact(text)
    .replace(/(?<![\p{L}\d])(?:\d[ -]?){3,}\d(?![\p{L}\d])/gu, '••••')
    .replace(/((?:otp|p[iıİ]n|parol|şifrə|(?:təsdiq |sınaq )?kod(?:u|um|udur)?|code)[\s:=-]+)([\p{L}\d-]*\d[\p{L}\d-]*)/giu, '$1••••');
  const price = q => (q / 100).toFixed(2).replace('.', ',') + ' ₼';
  const integer = n => Number.isSafeInteger(n) && n >= 0;
  const id = () => Array.from(crypto.getRandomValues(new Uint8Array(16)),
    n => n.toString(16).padStart(2, '0')).join('');
  const icon = name => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;
  const button = (act, label, cls = 'secondary') =>
    `<button class="${cls}" data-act="${act}">${esc(label)}</button>`;
  const ask = (msg, label = msg) => `<button class="chip" data-ask="${esc(msg)}">${esc(label)}</button>`;
  const row = (label, value) => `<div class="row"><span>${esc(label)}</span><b>${esc(value)}</b></div>`;
  const findPack = pack => config.packs.find(p => p.id === pack?.pack_id);
  let config, ticket, account, plan, edits, view, busy = false, draft = '', messages = [];
  const currentQuote = () => messages.at(-1)?.kind === 'quote' && !messages.at(-1).closed;

  const topics = {
    balance:'Balans sorğusu', packages:'Paketlərin müqayisəsi', tariff:'Tarif məlumatı',
    quote:'Paket təklifi', order:'Sınaq alışı', decline:'Təklifdən imtina',
    support:'Dəstək', chat:'Ayla ilə söhbət'
  };
  // Store only allowlisted topic codes. The API does not provide a transcript.
  // No server response, free text, balance, chosen package or consent can be replayed.
  const trailKey = key + '.topics';
  function rememberTopic(m) {
    const topic = m.user === 'İmtina edirəm' ? 'decline' : m.kind === 'success' ? 'order' :
      m.user === 'Tarifim nədir?' ? 'tariff' : Object.hasOwn(topics, m.kind) ? m.kind : 'chat';
    try {
      const list = [...readTopics(), topic].slice(-12);
      sessionStorage.setItem(trailKey, JSON.stringify(list));
    } catch { /* A history hint must not affect the receipt. */ }
  }
  function readTopics() {
    try {
      const parsed = JSON.parse(sessionStorage.getItem(trailKey) || '[]');
      return Array.isArray(parsed) ? parsed.filter(k => typeof k === 'string' && Object.hasOwn(topics,k)) : [];
    } catch { return []; }
  }
  let previous = [], privateBalance = false;
  function restoredTopics() {
    if (!previous.length) return '';
    return `<details class="card past"><summary>Əvvəlki söhbət · ${previous.length} mövzu</summary>
      <small>Məxfilik üçün yalnız mövzular saxlanılıb. Əvvəlki təkliflər bağlanıb.</small>
      <ol>${previous.map(k => `<li>${topics[k]}</li>`).join('')}</ol></details>`;
  }

  // Only opaque handles live across a reload. Neither account snapshots, drafts,
  // planner edits nor the text needed to replay a confirmation go into storage.
  function save(next) {
    sessionStorage.setItem(key, JSON.stringify(next));
    ticket = next;
  }
  function restore() {
    const raw = sessionStorage.getItem(key);
    let stored;
    try { stored = JSON.parse(raw || 'null'); }
    catch { throw Object.assign(Error('Invalid session'), {status:410}); }
    if (!stored) return null;
    if (!validHandle(stored.session) || ![stored.pending, stored.check].every(
      value => value === undefined || /^[a-f0-9]{32}$/.test(value))) {
      throw Object.assign(Error('Invalid session'), {status:410});
    }
    return stored;
  }
  const validHandle = s => typeof s === 'string' && /^[\w-]{1,128}$/.test(s);
  async function api(path, data) {
    const controller = new AbortController();
    const slow = setTimeout(() => {
      const status = $('#waiting');
      if (!status) return;
      status.textContent = 'Cavab gecikir. Sorğunu təkrar göndərmədən gözlə.';
      $('#announcement').textContent = status.textContent;
    }, 3500);
    const timeout = setTimeout(() => controller.abort(), 23000);
    try {
      const options = {cache:'no-store', credentials:'same-origin', redirect:'error',
        signal:controller.signal, headers:{Accept:'application/json'}};
      if (data) {
        options.method = 'POST';
        options.headers['Content-Type'] = 'application/json';
        options.body = JSON.stringify(data);
      }
      const res = await fetch('/ui/' + path, options);
      if (!res.ok) throw Object.assign(Error('Practice request failed'), {status:res.status});
      return await res.json();
    } finally { clearTimeout(slow); clearTimeout(timeout); }
  }
  function checkAccount(a) {
    if (!a || ![a.mobile_q, a.wallet_q, a.version].every(integer) ||
        !['active','outgoing_blocked'].includes(a.line_status) || typeof a.tariff !== 'string' ||
        typeof a.roaming_active !== 'boolean' || !Array.isArray(a.packs) ||
        !a.packs.every(p => findPack(p) && integer(p.used_pct) && p.used_pct <= 100 &&
          typeof p.auto_renew === 'boolean')) throw Error('Invalid account');
  }
  function updateAccount(a, result = {}) {
    account = a;
    plan = {days:plan?.days || 'all', wallet:result.wallet_allowed ?? true,
      wallet_limit:result.wallet_limit ?? null,
      budget:result.budget ?? Math.min(Math.max(...config.packs.map(p => p.price)), a.mobile_q + a.wallet_q)};
    edits = undefined;
  }
  function validate(r) {
    checkAccount(r?.account);
    if (typeof r.reply !== 'string' || !r.reply.trim() || typeof r.kind !== 'string' ||
        !Array.isArray(r.source_ids) || !r.source_ids.every(s => typeof s === 'string') ||
        typeof r.wallet_allowed !== 'boolean' || r.pending !== (r.kind === 'quote') ||
        ![r.budget, r.wallet_limit].every(n => n === null || integer(n))) throw Error('Invalid result');
    if (r.account_stale) throw Error('Unverified account');
    if (r.kind !== 'quote' && r.kind !== 'success') return;
    const success = r.kind === 'success', a = success ? account : r.account, o = r.offer;
    const {choice} = planPackages({account:a, packs:config.packs, days:'all', budget:r.budget ?? o.price,
      wallet:r.wallet_allowed, wallet_limit:r.wallet_limit, selected:o.id});
    const fields = ['id','days','gb','price','mobile','wallet'];
    if (!choice || !fields.every(k => choice[k] === o[k])) throw Error('Invalid offer');
    if (success && (!currentQuote() || !fields.every(k => messages.at(-1).offer[k] === o[k]) ||
        r.account.version !== a.version + 1 || r.account.mobile_q !== a.mobile_q - o.mobile ||
        r.account.wallet_q !== a.wallet_q - o.wallet || r.account.packs.length !== a.packs.length + 1 ||
        r.account.packs.at(-1).pack_id !== o.id)) throw Error('Invalid receipt');
  }
  function showGate(text, controls = '') {
    detail.close();
    panel.close();
    panel.innerHTML = '';
    $('#home').hidden = true;
    $('#summary').replaceChildren();
    $('#catalogue').replaceChildren();
    $('.dock').hidden = true;
    $('.brand').disabled = true;
    gate.hidden = false;
    gate.innerHTML = `<img src="assets/mascot.png" alt=""><h2>Ayla · Sınaq rejimi</h2><p id="waiting">${esc(text)}</p>${controls}`;
    gate.querySelector('button')?.focus();
  }
  function failure(err) {
    if (err.status === 410 || (ticket && [401,403,404].includes(err.status))) {
      showGate('Sınaq sessiyasının vaxtı bitib. Əvvəlki əməliyyatı təkrarlamadan yeni hesab aça bilərsən.',
        button('new','Yeni sınaq hesabı aç','solid'));
    } else if (err.status === 409) {
      showGate('Sorğu əvvəlki əməliyyatla uyğun gəlmir. Təhlükəsizlik üçün təsdiq dayandırıldı.',
        button('new','Yeni sınaq hesabı aç','solid'));
    } else {
      const reason = !navigator.onLine ? 'İnternet bağlantısı kəsilib. Şəbəkəni yoxla.' :
        err.name === 'AbortError' ? 'Server vaxtında cavab vermədi.' :
        err.name === 'SecurityError' || err.name === 'QuotaExceededError' ? 'Sessiya yaddaşı əlçatan deyil.' :
        err.status >= 500 ? 'Server müvəqqəti əlçatan deyil.' :
        err.status === 404 ? 'Bu serverdə sınaq rejimi açıq deyil.' : 'Xidmətə qoşulmaq alınmadı.';
      if (ticket) showGate(reason + (ticket.pending ? ' Son sorğunun nəticəsi məlum deyil.' : '') +
        ' Yalnız balans və aktiv paketlər yoxlanacaq.',
        button('check','Nəticəni yoxla','solid') + button('reset','Yeni sınağa keç'));
      else showGate(reason, button('connect','Yenidən qoşul','solid'));
    }
  }
  async function start(fixture = 'split') {
    const data = await api('start', {fixture});
    if (!validHandle(data.session)) throw Error('Invalid session');
    checkAccount(data.account);
    save({session:data.session});
    sessionStorage.removeItem(trailKey);
    previous = [];
    privateBalance = false;
    plan = undefined;
    messages = [];
    draft = '';
    $('#announcement').textContent = '';
    updateAccount(data.account);
    open('home');
  }
  // A balance read is a distinct, non-purchasing turn. An empty planner also
  // invalidates any quote that might still be awaiting consent on the server.
  // If the read itself is interrupted, keep its own ID across reloads.
  async function reconcile() {
    const uncertain = Boolean(ticket.pending);
    if (!ticket.check) save({...ticket, check:id()});
    const r = await api('message', {session:ticket.session, client_id:ticket.check, message:balance, planner:{}});
    try {
      if (r.kind !== 'balance') throw Error('Balance unavailable');
      validate(r);
    } catch (e) {
      // A completed but stale read is cached server-side. The next check
      // must read fresh state, while the original operation stays locked.
      save({session:ticket.session, pending:ticket.pending});
      throw e;
    }
    save({session:ticket.session});
    updateAccount(r.account, r);
    if (currentQuote()) messages.at(-1).closed = true;
    messages.push({kind:'balance', user:balance, source_ids:r.source_ids, account,
      reply:uncertain ? 'Son sorğunun cavabı alınmadı. Təsdiq təkrar göndərilmədi. Cari balans və aktiv paketləri yoxla.'
        : 'Sınaq sessiyan bərpa olundu. Cari balans və aktiv paketlərin aşağıdadır.', recovered:true});
    open(uncertain || previous.length ? 'chat' : 'home');
  }
  async function connect(fixture, fresh = false) {
    if (busy) return;
    busy = true;
    showGate('Hesab yoxlanılır…');
    try {
      if (!navigator.onLine) throw Error('Offline');
      if (!config) {
        const c = await api('config');
        if (!c?.sources || !c.tariffs || !c.fixtures?.split || !Array.isArray(c.packs) ||
            !c.packs.length || !c.packs.every(p => typeof p?.id === 'string' &&
              [p.gb,p.days,p.price].every(n => integer(n) && n > 0))) throw Error('Invalid config');
        config = c;
      }
      if (!fresh) {
        ticket = restore();
        if (ticket && !messages.length) previous = readTopics();
      }
      if (ticket && !fresh) await reconcile();
      else await start(fixture);
    } catch (e) { failure(e); }
    finally { busy = false; }
  }

  async function send(raw) {
    const text = redact(raw.trim());
    if (busy || !text || ticket.pending || ticket.check) return;
    if (!navigator.onLine) {
      $('#announcement').textContent = 'İnternet bağlantısı kəsilib. Sorğu göndərilmədi.';
      return;
    }
    busy = true;
    draft = '';
    const checkingApproval = currentQuote();
    const pending = id();
    try {
      save({session:ticket.session, pending});
      open('chat', mask(text));
      $('#announcement').textContent = 'Ayla cavab hazırlayır…';
      const r = await api('message', {session:ticket.session, client_id:pending, message:text, planner:edits});
      validate(r);
      const item = {kind:r.kind, user:mask(text), reply:mask(r.reply), summary:mask(r.summary),
        source_ids:r.source_ids, offer:r.offer, account:r.account,
        suggestions:Array.isArray(r.suggestions) ? r.suggestions.filter(s => typeof s === 'string').map(mask) : []};
      save({session:ticket.session});
      if (currentQuote()) messages.at(-1).closed = true;
      messages.push(item);
      rememberTopic(item);
      updateAccount(r.account, r);
      open('chat');
      $('#announcement').textContent = item.reply;
    } catch (e) {
      // One read-only check after a lost approval. Never send the approval again.
      if (checkingApproval && navigator.onLine && ticket.pending && ![401,403,404,409,410].includes(e.status)) {
        showGate('Təsdiqin cavabı alınmadı. Balans və aktiv paketlər yoxlanılır…');
        try { await reconcile(); } catch (readError) { failure(readError); }
      } else failure(e);
    } finally { busy = false; }
  }

  function sources(ids) {
    const links = [...new Set(ids)].filter(k => Object.hasOwn(config.sources,k))
      .map(k => `<button data-source="${esc(k)}">${esc(k)}</button>`).join('');
    return links ? `<div class="refs">Mənbələr ${links}</div>` : '';
  }
  function sheet(title, body) {
    detail.innerHTML = `<div class="bar"><h2 id="detail-title">${esc(title)}</h2>${button('close','Bağla')}</div>${body}`;
    if (!detail.open) detail.showModal();
    detail.scrollTop = 0;
  }
  function accountSummary() {
    const tariff = config.tariffs[account.tariff] || account.tariff;
    return `<div class="bar"><h2>Hesabım</h2>
      <button class="privacy" data-act="privacy" aria-label="${privateBalance?'Məbləğləri göstər':'Məbləğləri gizlət'}"
       aria-pressed="${privateBalance}">${icon(privateBalance?'hide':'eye')}</button></div>
      <div class="amounts">
        <button data-open="account"><span>Mobil balans</span><strong>${privateBalance?'••••':price(account.mobile_q)}</strong></button>
        <button data-open="account"><span>Pulqabı</span><strong>${privateBalance?'••••':price(account.wallet_q)}</strong></button>
      </div>
      <button data-act="tariff" class="tariff">${icon('sim')}<span><small>Cari tarif</small><b>${esc(tariff)}</b></span>${icon('next')}</button>`;
  }
  function catalogue() {
    return config.packs.map(p =>
      `<button class="package" data-plan="${esc(p.id)}">
        <span class="pack-icon">${icon('globe')}</span>
        <span class="volume"><b>${p.gb} GB</b><small>${p.days} gün</small></span>
        <strong>${price(p.price)}</strong>${icon('next')}
      </button>`).join('');
  }
  function balances(a) {
    return `<div class="funds">
      <div>Mobil balans<b data-mobile>${price(a.mobile_q)}</b></div>
      <div>Pulqabı<b data-wallet>${price(a.wallet_q)}</b></div></div>`;
  }
  function active(a) {
    return `<h2 class="section-title">Aktiv paketlər</h2>` + (a.packs.length ? a.packs.map(p => {
      const pack = findPack(p);
      return `<div class="card active-pack">${row(pack.gb + ' GB · ' + pack.days + ' gün', p.used_pct + '% istifadə edilib')}
        <progress aria-label="İstifadə" max="100" value="${p.used_pct}"></progress>
        <small>Avtomatik yenilənmə ${p.auto_renew ? 'aktivdir' : 'dayandırılıb'}</small>
        ${sources([pack.id])}</div>`;
    }).join('') : '<p>Aktiv əlavə paket yoxdur.</p>');
  }
  function accountPage() {
    return `${balances(account)}
      <div class="card">${row('Tarif', config.tariffs[account.tariff] || account.tariff)}
        ${row('Xətt', account.line_status === 'active' ? 'Aktiv' : 'Birtərəfli bağlı')}
        ${row('Rouminq', account.roaming_active ? 'Aktiv' : 'Deaktiv')}${sources([account.tariff])}</div>
      ${active(account)}<div class="stack">
        ${ask(balance, 'Balansı yenilə')}${button('packages','Paketlərə bax','solid')}
        ${button('fixtures','Sınaq hesabını dəyiş')}${button('history','Söhbət tarixçəsi')}</div>`;
  }
  function split(a, p) {
    return `<div class="split"><div style="width:${100 * p.mobile / p.price}%"></div></div>
      ${row('Mobil balansdan', price(p.mobile))}${row('Pulqabından', price(p.wallet))}
      <p class="note">Qalacaq məbləğ · mobil ${price(a.mobile_q - p.mobile)}, pulqabı ${price(a.wallet_q - p.wallet)}</p>`;
  }
  function quote(m, live) {
    const p = m.offer;
    return `<section class="card proposal" aria-label="Sınaq təklifi" tabindex="-1">
      <span class="kicker">Sınaq təklifi · Real ödəniş edilmir</span><h2>${p.gb} GB · ${p.days} gün</h2>
      ${row('Cəmi', price(p.price))}${split(m.account,p)}
      <p><strong>Avtomatik yenilənir.</strong> Tarif dəyişmir. ${p.wallet ? 'Pulqabı razılığı yalnız bu alış üçündür.' : ''}</p>
      <details><summary>Təklifin tam mətni</summary><p>${esc(m.reply)}</p></details>
      ${live ? `<div class="stack">${button('confirm','Təsdiq edirəm','solid')}
        ${button('decline','İmtina edirəm')}${p.wallet ? button('mobile','Pulqabımdan istifadə etmə','link') : ''}</div>`
        : '<small>Təklif bağlanıb</small>'}</section>`;
  }
  function turn(m, i, isLast) {
    const live = isLast && !m.closed;
    let content = m.kind === 'quote' ? quote(m, live) : `<p>${esc(m.reply)}</p>`;
    if (m.kind === 'success') content = `<h2 class="ok">${icon('check')} Sınaq paketi aktivləşdi</h2>` + content;
    if (['success','balance'].includes(m.kind)) content += balances(m.account);
    if (m.recovered) content += active(m.account);
    if (m.kind === 'packages' && live) content += button('packages','Büdcəmə uyğun paket tap','solid');
    if (m.summary) content += `<div class="card"><b>Operator üçün xülasə</b><p>${esc(m.summary)}</p>
      <button class="secondary" data-copy="${i}">Kopyala</button></div>`;
    return `<article class="turn"><p class="mine">${esc(m.user)}</p>
      <div class="reply"><b class="by">${icon('pulse')} Ayla</b>${content}${sources(m.source_ids)}</div>
      ${live && m.kind !== 'quote' ? shortcuts(m.suggestions || []) : ''}</article>`;
  }
  function shortcuts(items) {
    return `<div class="chips">${items.map(msg => ask(msg)).join('')}</div>`;
  }
  function chat(sending) {
    let thread = messages.map((m,i) => turn(m,i,!sending && i === messages.length-1)).join('');
    if (sending) thread += `<article class="turn"><p class="mine">${esc(sending)}</p>
      <div class="typing" role="status"><span aria-hidden="true"><i></i><i></i><i></i></span>
      <p id="waiting">${currentQuote() ? 'Sorğu yoxlanılır…' : 'Ayla cavab hazırlayır…'}</p></div></article>`;
    if (previous.length) thread = restoredTopics() + thread;
    if (!thread) thread = `<div class="welcome"><img src="assets/mascot.png" alt="">
      <h2>Salam, mən Aylayam!</h2><p>Balans, tarif və internet paketləri barədə sual ver.</p>
      ${shortcuts([balance, 'Tarifim nədir?', 'Aktiv paketlərim', 'Paketləri müqayisə et'])}</div>`;
    return `<div class="scrolling" id="thread" tabindex="0" aria-label="Söhbət" aria-busy="${Boolean(sending)}">${thread}</div>
      ${sending ? '' : `<form id="composer" autocomplete="off">
        <textarea id="input" rows="1" aria-label="Aylaya yaz" placeholder="Aylaya yaz…" maxlength="1200"
          autocomplete="off" spellcheck="false" required>${esc(draft)}</textarea>
        <button aria-label="Göndər" class="send"><svg class="icon" viewBox="0 0 24 24">
          <path d="M12 20V4M5 11l7-7 7 7"/></svg></button></form>`}`;
  }
  function historyPage() {
    return restoredTopics() + '<p class="note">Mesajlar yalnız səhifə açıq olduğu müddətdə görünür.</p>' +
      (messages.length ? messages.map((m,i) => `<button class="card record" data-jump="${i}">
        <b>${esc(m.user)}</b><span>${esc(m.reply.slice(0,110))}</span></button>`).reverse().join('') :
      '<p>Hələ mesaj yoxdur.</p>') + button('chat','Söhbətə qayıt','solid');
  }
  function planNow() {
    return planPackages({account, packs:config.packs, ...plan});
  }
  function packages() {
    const filters = ['all',...new Set(config.packs.map(p => String(p.days)))];
    return `<div class="bar"><h2>Paket seç</h2>${icon('globe')}</div>
      <p class="note">Büdcənə uyğun ən çox interneti tap.</p>
      <div class="filters">${filters.map(f => `<button data-days="${f}" aria-pressed="${plan.days === f}">
        ${f === 'all' ? 'Hamısı' : f + ' gün'}</button>`).join('')}</div>
      <div class="card options"><label>Büdcə, ₼ <input id="budget" type="text" autocomplete="off" maxlength="7"
        inputmode="decimal" aria-invalid="${plan.budget === null}" value="${plan.budget === null ? '' : String(plan.budget/100).replace('.', ',')}"></label>
      <label>Qalanı pulqabından<input type="checkbox" id="wallet" role="switch" ${plan.wallet ? 'checked' : ''}></label></div>
      <div id="forecast" aria-live="polite"></div><div id="choices"></div>
      <p class="note">Avtomatik yenilənir. Tarif dəyişmir. Alış üçün ayrıca təsdiq lazımdır.</p>
      ${sources([...config.packs.map(p => p.id),'GEN-01','HP-05','NET-24'])}`;
  }
  function forecast() {
    const {options, best, choice} = planNow();
    $('#forecast').innerHTML = choice ? `<section class="card best">
      <span class="kicker">${choice === best ? 'Ən çox internet' : 'Seçdiyin paket'}</span>
      <div class="bar"><h2>${choice.gb} GB · ${choice.days} gün</h2><b>${price(choice.price)}</b></div>
      ${split(account, choice)}${button('offer','Təklif al','solid')}</section>` :
      `<p class="card">${plan.budget === null ? 'Düzgün büdcə daxil et.' : 'Bu şərtlərə uyğun paket yoxdur.'}</p>`;
    $('#choices').innerHTML = options.map(p => `<div class="card choice" data-selected="${choice === p}">
      <div><b>${p.gb} GB</b> · ${p.days} gün<br><small>${price(p.price)}</small></div>
      <button class="secondary" data-preview="${esc(p.id)}" aria-label="Önizləməyə bax · ${p.gb} GB">Önizləməyə bax</button>
      ${p.reason ? `<small>${esc(p.reason)}</small>` : ''}</div>`).join('');
  }
  function edit(change = {}) {
    edits = {...edits, ...change};
    plan.selected = undefined;
    if (currentQuote()) {
      messages.at(-1).closed = true;
      $('#announcement').textContent = 'Seçim dəyişdi. Yenidən təklif al.';
    }
  }
  function preview(packId) {
    const p = planNow().options.find(x => x.id === packId);
    if (!p) return;
    sheet(p.gb + ' GB · ' + p.days + ' gün',
      `${row('Qiymət',price(p.price))}${p.reason ? `<p>${esc(p.reason)}</p>` : split(account,p)}
      ${sources([p.id,'HP-05'])}${p.reason ? '' : `<button class="solid" data-select="${esc(p.id)}">Bu paketi seç</button>`}`);
  }

  function inspector() {
    const cost = view === 'detective';
    return `<h2>${cost ? 'Xərc haradan gəlir?' : 'SMS-ə etibar etmək olar?'}</h2>
      <p>${cost ? 'Abunə bildirişində gündəlik haqqı və valyutanı göstər. 30 günlük xərci cihazda hesablayırıq.' :
        'Yalnız mətnin risk əlamətləri cihazda yoxlanır. Kod, PIN və şəxsi məlumat yazma.'}</p>
      <form id="inspect" autocomplete="off" class="stack">
      <textarea id="sample" rows="4" maxlength="1200" aria-label="Bildiriş mətni" required
        spellcheck="false" autocomplete="off" placeholder="Şəxsi məlumatları silib mətni daxil et…"></textarea>
      <button class="solid">Mətni araşdır</button></form><div id="analysis" aria-live="polite"></div>`;
  }
  function analyze() {
    const text = $('#sample').value.trim();
    if (!text) {
      $('#analysis').textContent = 'Bildiriş mətnini daxil et.';
      return;
    }
    const match = text.match(/(?:gündəlik|günlük|gündə)[^\d]{0,40}(\d{1,4}(?:[.,]\d{1,2})?)\s*(?:₼|azn|manat)/iu);
    $('#sample').value = mask(text);
    const value = match ? Math.round(Number(match[1].replace(',', '.')) * 100) : null;
    const risk = /https?:|www\.|şifrə|kod|otp|p[iıİ]n\b|kart|pul köçür/iu.test(text);
    const body = view === 'detective' ? (value === null ?
      '<p>Gündəlik haqq tapılmadı. Məbləği və valyutanı yoxla.</p>' :
      row('Gündəlik haqq', price(value)) + row('30 günlük ehtimal',price(value * 30)) +
      '<p>Hesablama yalnız yazdığın mətnə əsaslanır. Abunənin aktiv olduğunu göstərmir.</p>') :
      `<p>${risk ? 'Mətn şübhəli ola bilər. Keçidi açma və məlumatlarını paylaşma.' :
        'Mesajın təhlükəsiz olduğunu təsdiqləmək olmur. Göndərəni rəsmi kanaldan yoxla.'}</p>`;
    $('#analysis').innerHTML = `<div class="card">${body}${/videoaz\.online/i.test(text) ?
      sources(['VAS-10','VAS-09']) : ''}${button('support','Dəstək al')}</div>`;
  }
  function support() {
    return `<h2>Sənə necə kömək edim?</h2><p>Aylaya mövzu üzrə sual göndər.</p>
      <div class="stack">${ask('Xəttim aktivdir?')}${ask('Xaricdə şəbəkəyə qoşula bilmirəm.')}
      ${ask('Paket yenilənməsin, amma qalan internetimi itirmək istəmirəm.','Avtomatik yenilənməni necə dayandırım?')}
      ${ask('Operatorla danışmaq istəyirəm')}${button('security','Şübhəli SMS-i yoxla')}</div>${sources(['SUP-02'])}`;
  }
  function open(mode, sending = '') {
    detail.close();
    gate.hidden = true;
    gate.replaceChildren();
    view = mode;
    $('.dock').hidden = false;
    $('.dock').inert = Boolean(sending);
    $('.brand').disabled = Boolean(sending);
    for (const b of document.querySelectorAll('.dock button')) {
      if (b.dataset.open === mode) b.setAttribute('aria-current','page');
      else b.removeAttribute('aria-current');
    }
    $('#home').hidden = mode !== 'home';
    $('#summary').replaceChildren();
    $('#catalogue').replaceChildren();
    if (mode === 'home') {
      panel.close();
      panel.innerHTML = '';
      $('#summary').innerHTML = accountSummary();
      $('#catalogue').innerHTML = catalogue();
      $('#cta').textContent = currentQuote() ? 'Təklifə qayıt' : 'Söhbətə başlayaq';
      $('#home').scrollTop = 0;
      $('#home').focus({preventScroll:true});
      return;
    }
    const pages = {account:accountPage, history:historyPage, packages, support, security:inspector, detective:inspector};
    panel.dataset.page = mode;
    panel.innerHTML = `<div class="pane">
      <header class="panel-head"><div class="bar">
        <div class="title"><button data-open="home" aria-label="Ana səhifəyə qayıt">${icon('back')}</button>
        <h1 id="heading" tabindex="-1">${titles[mode]}</h1></div>
        ${mode === 'chat' ? button('history','Tarixçə','link') : button('chat','Ayla ilə söhbət','link')}</div>
        <small>Sınaq rejimi · Real ödəniş edilmir</small>
      </header>
      ${mode === 'chat' ? chat(sending) : `<section class="scrolling" tabindex="0" aria-label="${titles[mode]}">${pages[mode]()}</section>`}
      </div>${mode === 'account' || sending ? '' :
        `<aside><section class="summary">${accountSummary()}</section>
          <div class="side-links">${button('support','Dəstək') + button('security','SMS yoxla')}</div></aside>`}`;
    if (!panel.open) panel.show();
    panel.inert = Boolean(sending);
    if (mode === 'packages') forecast();
    if (!navigator.onLine) connection();
    if (mode === 'chat' && (messages.length || sending)) {
      const last = $('#thread').lastElementChild;
      const target = last.querySelector('.proposal') || last;
      target.scrollIntoView({block:'start'});
      if (!sending && currentQuote()) target.focus({preventScroll:true});
      else if (!sending && matchMedia('(pointer:fine)').matches) $('#input').focus({preventScroll:true});
    } else $('#heading').focus({preventScroll:true});
  }
  window.NabzApp = {
    open(mode) { if (!busy && gate.hidden && (mode === 'home' || Object.hasOwn(titles,mode))) open(mode); },
    close() { if (!busy && gate.hidden) open('home'); }
  };

  document.addEventListener('click', async event => {
    const b = event.target.closest('button');
    if (!b || busy || !b.isConnected) return;
    const {act, ask:question, source, days, select, preview:packId, fixture, copy, jump} = b.dataset;
    if (act === 'privacy') {
      privateBalance = !privateBalance;
      const summary = b.closest('.summary');
      summary.innerHTML = accountSummary();
      summary.querySelector('.privacy').focus({preventScroll:true});
    } else if (act === 'tariff') {
      const ref = config.sources[account.tariff];
      if (ref) sheet(ref.title, `<p>${esc(ref.text)}</p>${ask('Tarifim nədir?', 'Ayladan soruş')}`);
      else send('Tarifim nədir?');
    } else if (b.dataset.plan) {
      const pack = config.packs.find(p => p.id === b.dataset.plan);
      if (!pack) return;
      edit();
      plan.days = 'all';
      open('packages');
      preview(pack.id);
    } else if (source) {
      const ref = config.sources[source];
      if (ref) sheet('Mənbə · ' + source, `<h3>${esc(ref.title)}</h3><p>${esc(ref.text)}</p>`);
    } else if (question) send(question);
    else if (fixture) connect(fixture, true);
    else if (packId) preview(packId);
    else if (select) {
      edit();
      plan.selected = select;
      detail.close();
      forecast();
      $('[data-act=offer]').focus();
    } else if (days) {
      if (days === plan.days) return;
      edit();
      plan.days = days;
      for (const el of panel.querySelectorAll('[data-days]')) el.setAttribute('aria-pressed', String(el === b));
      forecast();
    } else if (jump !== undefined) {
      open('chat');
      const target = panel.querySelectorAll('.turn')[Number(jump)];
      target.tabIndex = -1;
      target.focus();
      target.scrollIntoView({block:'start'});
    } else if (copy !== undefined) {
      try { await navigator.clipboard.writeText(messages[Number(copy)].summary); b.textContent = 'Kopyalandı'; }
      catch { b.textContent = 'Əl ilə kopyala'; window.getSelection().selectAllChildren(b.previousElementSibling); }
    } else if (act && Object.hasOwn(titles,act)) open(act);
    else if (act === 'offer') {
      const p = planNow().choice;
      if (p) send(p.gb + ' GB əlavə internet paketi al.');
    } else if (act === 'confirm' && currentQuote() && event.detail < 2) send(approve);
    else if (act === 'decline' && currentQuote()) send('İmtina edirəm');
    else if (act === 'mobile' && currentQuote()) send('Pulqabımdan istifadə etmə');
    else if (act === 'close') detail.close();
    else if (act === 'check' || act === 'connect') connect();
    else if (act === 'new') connect('split', true);
    else if (act === 'reset') sheet('Yeni sınağa keçilsin?',
      '<p>Əvvəlki əməliyyatın nəticəsi məlum deyil. Bu sessiyaya qayıda bilməyəcəksən.</p>' +
      button('new','Yeni sınaq hesabı aç','solid'));
    else if (act === 'fixtures') sheet('Sınaq hesabları',
      `<p>Seçim yeni sessiya açır və cari söhbəti bağlayır.</p><div class="stack">${
        Object.entries(config.fixtures).map(([k,name]) =>
          `<button class="secondary" data-fixture="${esc(k)}">${esc(name)}</button>`).join('')}</div>`);
  });
  document.addEventListener('input', ({target}) => {
    if (target.id === 'input') {
      draft = target.value;
      target.style.height = 'auto';
      target.style.height = Math.min(target.scrollHeight + 2,128) + 'px';
    }
    if (target.id === 'sample') $('#analysis').replaceChildren();
    if (target.id === 'budget') {
      const raw = target.value.trim().replace(',', '.');
      const ok = /^\d{1,4}(?:\.\d{1,2})?$/.test(raw);
      target.setAttribute('aria-invalid', String(!ok));
      plan.budget = ok ? Math.round(Number(raw)*100) : null;
      edit({budget:plan.budget});
      forecast();
    }
    if (target.id === 'wallet') {
      plan.wallet = target.checked;
      edit({wallet:plan.wallet});
      forecast();
    }
  });
  document.addEventListener('submit', e => {
    e.preventDefault();
    if (e.target.id === 'composer') {
      if ($('#input').value.trim()) send($('#input').value);
      else $('#input').focus();
    }
    if (e.target.id === 'inspect') analyze();
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && !detail.open && panel.open) window.NabzApp.close();
    if (e.target.id === 'input' && e.key === 'Enter' && !e.shiftKey && !e.isComposing && !e.repeat) {
      e.preventDefault();
      send(e.target.value);
    }
  });
  // New windows can inherit sessionStorage. A duplicated tab can even look
  // like a reload. Claim a random tab ID, never the session, as a Web Lock.
  async function init() {
    try {
      const tabKey = key + '.tab';
      let tab = sessionStorage.getItem(tabKey);
      const fresh = () => {
        sessionStorage.removeItem(key);
        sessionStorage.removeItem(trailKey);
        tab = id();
        sessionStorage.setItem(tabKey, tab);
      };
      if (performance.getEntriesByType('navigation')[0]?.type === 'navigate') fresh();
      if (!navigator.locks) return connect();
      if (!tab) {
        tab = id();
        sessionStorage.setItem(tabKey, tab);
      }
      const claim = () => navigator.locks.request('ayla:' + tab, {ifAvailable:true}, lock => {
        if (!lock) {
          fresh();
          return claim();
        }
        connect();
        return new Promise(resolve => window.addEventListener('pagehide', resolve, {once:true}));
      });
      await claim();
    } catch (err) { failure(err); }
  }
  window.addEventListener('pageshow', e => { if (e.persisted) location.reload(); });
  function connection() {
    const notice = $('#network');
    notice.hidden = navigator.onLine;
    notice.textContent = navigator.onLine ? '' : 'İnternet bağlantısı kəsilib. Şəbəkəni yoxla.';
    // Keep drafts in this document. Reconnecting must not submit anything.
    document.querySelectorAll('#composer button, [data-ask], [data-act=confirm], [data-act=offer], [data-act=mobile], [data-act=decline]')
      .forEach(b => { b.disabled = !navigator.onLine; });
  }
  window.addEventListener('online', connection);
  window.addEventListener('offline', connection);
  connection();
  document.addEventListener('DOMContentLoaded', init);
})();
