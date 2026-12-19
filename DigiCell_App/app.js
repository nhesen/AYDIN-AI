(() => {
  'use strict';
  const $ = selector => document.querySelector(selector);
  const panel = $('#digicell-workspace'), detail = $('#detail'), gate = $('#gateway');
  const key = 'digicell.practice.v1';
  // Keep an in-flight receipt/session when an existing installation updates.
  for (const suffix of ['', '.topics']) {
    try {
      const old = 'ayla.practice.v1' + suffix;
      const saved = sessionStorage.getItem(old);
      if (sessionStorage.getItem(key + suffix) === null && saved !== null)
        sessionStorage.setItem(key + suffix, saved);
      sessionStorage.removeItem(old);
    } catch { /* Storage errors remain handled by the normal session flow. */ }
  }
  const titles = {chat:'Köməkçin', packages:'Paket planlayıcısı', account:'Hesabım', support:'Texniki dəstək',
    history:'Tarixçə', detective:'Pul detektivi', security:'Mesaj yoxlaması'};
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
  const displayText = text => privateBalance ? String(text ?? '').replace(
    /(?<![\p{L}\d])\d+(?:[.,]\d+)?\s*(?:AZN|₼|manat\p{L}*|q[eə]pik\p{L}*)(?!\p{L})/giu, '••••') : String(text ?? '');
  const price = q => (q / 100).toFixed(2).replace('.', ',') + ' ₼';
  const integer = n => Number.isSafeInteger(n) && n >= 0;
  const id = () => Array.from(crypto.getRandomValues(new Uint8Array(16)),
    n => n.toString(16).padStart(2, '0')).join('');
  const icons = {
    chat: '<path d="M21 11.5a8.4 8.4 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.4 8.4 0 0 1-3.8-.9L3 21l1.9-5.7a8.4 8.4 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.4 8.4 0 0 1 3.8-.9h.5a8.5 8.5 0 0 1 8 8v.5Z"/><path d="M8 10h8M8 14h5"/>',
    wallet: '<path d="M19 7V5a2 2 0 0 0-2-2H5a3 3 0 0 0 0 6h15v11H5a3 3 0 0 1-3-3V6"/><path d="M20 12h-5v5h5"/><path d="M17 14.5h.01"/>',
    shield: '<path d="m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6l8-3Z"/><path d="m8.5 12 2.5 2.5 4.5-5"/>',
    scan: '<path d="M8 3H3v5M16 3h5v5M3 16v5h5M21 16v5h-5M3 12h18"/><path d="M8 8h8v8H8z"/>',
    signal: '<path d="M4 20v-4M9 20V11M14 20V6M19 20V3"/>',
    close: '<path d="m6 6 12 12M18 6 6 18"/>',
    mic: '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3M8 22h8"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    check: '<path d="m5 12 4 4L19 6"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    copy: '<rect x="8" y="8" width="12" height="13" rx="2"/><path d="M16 8V3H3v13h5"/>',
    reset: '<path d="M3 4v6h6"/><path d="M3.4 10a9 9 0 1 1 .9 7"/>',
    settings: '<path d="M4 7h16M4 17h16"/><circle cx="8" cy="7" r="3"/><circle cx="16" cy="17" r="3"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7h.01"/>',
    image: '<rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8" cy="8" r="1.5"/><path d="m21 15-5-5L5 21"/>',
    life: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/><path d="m5.6 5.6 3.6 3.6m5.6 5.6 3.6 3.6m0-12.8-3.6 3.6m-5.6 5.6-3.6 3.6"/>',
    leaf: '<path d="M20 4c-8-2-16 2-16 8a6 6 0 0 0 12 0c0-3 2-6 4-8Z"/><path d="M4 20 14 10"/>',
    receipt: '<path d="M6 3h12v18l-3-2-3 2-3-2-3 2V3Z"/><path d="M9 7h6M9 11h6M9 15h3"/>'
  };
  const icon = (name, cls = '') => `<svg class="digicell-icon ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[name] || icons.chat}</svg>`;
  const button = (act, label, cls = 'secondary') =>
    `<button class="${cls}" data-act="${act}">${esc(label)}</button>`;
  const ask = (msg, label = msg) => `<button class="chip" data-ask="${esc(msg)}">${esc(displayText(label))}</button>`;
  const row = (label, value) => `<div class="row"><span>${esc(label)}</span><b>${esc(value)}</b></div>`;
  const findPack = pack => config.packs.find(p => p.id === pack?.pack_id);
  let config, ticket, account, plan, edits, view, busy = false, draft = '', messages = [];
  const currentQuote = () => messages.at(-1)?.kind === 'quote' && !messages.at(-1).closed;

  const topics = {
    balance:'Balans sorğusu', packages:'Paketlərin müqayisəsi', tariff:'Tarif məlumatı',
    quote:'Paket təklifi', order:'Sınaq alışı', decline:'Təklifdən imtina',
    support:'Dəstək', chat:'DigiCell ilə söhbət'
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
      wallet_limit:result.wallet_limit ?? null, reserve_mobile:result.reserve_mobile ?? 0,
      combined_reserve:result.combined_reserve ?? 0, mobile_cap:result.mobile_cap ?? null,
      wallet_floor:result.wallet_floor ?? 0, corporate:result.corporate ?? false,
      budget:result.budget ?? Math.min(Math.max(...config.packs.map(p => p.price)), a.mobile_q + a.wallet_q)};
    edits = undefined;
  }
  function validate(r) {
    checkAccount(r?.account);
    if (typeof r.reply !== 'string' || !r.reply.trim() || typeof r.kind !== 'string' ||
        !Array.isArray(r.source_ids) || !r.source_ids.every(s => typeof s === 'string') ||
        typeof r.wallet_allowed !== 'boolean' || r.pending !== (r.kind === 'quote') ||
        ![r.budget, r.wallet_limit].every(n => n === null || integer(n))) throw Error('Invalid result');
    if (![r.reserve_mobile,r.combined_reserve,r.mobile_cap,r.wallet_floor].every(n => n == null || integer(n))) {
      throw Error('Invalid spending limit');
    }
    if (r.corporate != null && typeof r.corporate !== 'boolean') throw Error('Invalid account category');
    if (r.account_stale) throw Error('Unverified account');
    if (r.kind !== 'quote' && r.kind !== 'success') return;
    const success = r.kind === 'success', a = success ? account : r.account, o = r.offer;
    const {choice} = planPackages({account:a, packs:config.packs, days:'all', budget:r.budget ?? o.price,
      wallet:r.wallet_allowed, wallet_limit:r.wallet_limit, reserve_mobile:r.reserve_mobile,
      combined_reserve:r.combined_reserve, mobile_cap:r.mobile_cap, wallet_floor:r.wallet_floor, corporate:r.corporate, selected:o.id});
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

    $('#balance').textContent = '—';
    $('#volume').textContent = '—';
    $('#period').textContent = '';
    stopVoice();
    gate.hidden = false;
    gate.innerHTML = `<img src="assets/mascot.png" alt=""><h2>DigiCell · Sınaq rejimi</h2><p id="waiting">${esc(text)}</p>${controls}`;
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
    state.supportIssue = 'internet';
    state.checked = [];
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

  function announce(text) {
    $('#announcement').textContent = displayText(text);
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
      $('#announcement').textContent = 'DigiCell cavab hazırlayır…';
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
      announce(item.reply);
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
    return links ? `<div class="refs digicell-sources">Mənbələr ${links}</div>` : '';
  }
  function sheet(title, body) {
    releaseImage();
    detail.innerHTML = `<div class="bar"><h2 id="detail-title">${esc(title)}</h2>${button('close','Bağla')}</div>${body}`;
    if (!detail.open) detail.showModal();
    detail.scrollTop = 0;
  }
  function pageHeading(eyebrow, title, description) { return `<div class="digicell-page-heading"><span class="digicell-eyebrow">${eyebrow}</span><h1>${title}</h1><p>${description}</p></div>`; }

  const state = {supportIssue:'internet', checked:[], family:false};
  const money = q => privateBalance ? '••••' : price(q);
  function homeCards() {
    $('#balance').textContent = money(account.mobile_q);
    $('#catalogue').innerHTML = catalogue();
    const activePack = findPack(account.packs.at(-1));
    const pack = activePack || config.packs.find(p => p.days === 28) || config.packs[0];
    $('#volume').textContent = pack.gb + ' GB';
    $('#period').textContent = pack.days + ' gün' + (activePack ? ' · Aktiv' : '');
    $('#cta').textContent = currentQuote() ? 'Təklifə qayıt' : 'Söhbətə başlayaq';
  }
  function accountSummary() {
    return `<div class="digicell-balance-card">
      <div class="bar"><span class="digicell-card-label">Mobil balans</span>
        <button class="privacy" data-act="privacy" aria-label="${privateBalance?'Məbləğləri göstər':'Məbləğləri gizlət'}"
         aria-pressed="${privateBalance}"><svg class="icon"><use href="#i-eye"/></svg></button></div>
      <div class="digicell-balance-value" data-mobile>${money(account.mobile_q)}</div>
      <div class="digicell-balance-bottom"><span>HackProp Wallet</span><b data-wallet>${money(account.wallet_q)}</b></div>
    </div>`;
  }
  function catalogue() {
    return config.packs.map(p =>
      `<button class="package" data-plan="${esc(p.id)}">
        <span class="pack-icon">${icon('signal')}</span>
        <span class="volume"><b>${p.gb} GB</b><small>${p.days} gün</small></span>
        <strong>${price(p.price)}</strong>›
      </button>`).join('');
  }
  function balances(a) {
    return `<div class="funds digicell-inline-balance">
      <div>Mobil balans<b data-mobile>${money(a.mobile_q)}</b></div>
      <div>Pulqabı<b data-wallet>${money(a.wallet_q)}</b></div></div>`;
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

  const receipts = () => messages.filter(m => m.kind === 'success').reverse();
  function accountPage() {
    const orders = receipts();
    return `${pageHeading('HƏR ŞEY GÖZ ÖNÜNDƏ','Hesabının aydın mənzərəsi.','Balansların və bu sessiyada etdiyin alışlar bir yerdə.')}
      <div class="digicell-account-grid"><section id="summary" class="summary">${accountSummary()}</section>
      <div class="digicell-account-status"><span class="digicell-card-label">Bağlantı vəziyyəti</span>
        <div class="${account.line_status === 'active'?'digicell-line-good':'line-blocked'}">${icon('signal')}
          ${account.line_status === 'active'?'Xətt aktivdir':'Xətt birtərəfli bağlıdır'}</div>
        <button class="digicell-account-stat tariff" data-act="tariff"><span>Əsas tarif</span>
          <b>${esc(config.tariffs[account.tariff] || account.tariff)} ›</b></button>
        ${row('Rouminq', account.roaming_active ? 'Aktiv' : 'Deaktiv')}${sources([account.tariff])}</div></div>
      <section class="digicell-account-section">${active(account)}</section>
      <section class="digicell-account-section"><h2>Əməliyyat tarixçəsi</h2>
        ${orders.map(m => `<div class="digicell-history-row"><span class="digicell-history-icon">${icon('receipt')}</span>
          <div><b>${m.offer.gb} GB əlavə internet</b><span>${m.offer.days} gün · Sınaq alışı</span></div>
          <strong>−${money(m.offer.price)}</strong></div>`).join('') || '<div class="digicell-empty-state">Bu söhbətdə hələ təsdiqlənmiş alış yoxdur.</div>'}
      </section><div class="stack">
        ${ask(balance, 'Balansı yenilə')}${button('packages','Paketlərə bax','solid')}
        ${button('fixtures','Sınaq hesabını dəyiş')}${button('history','Söhbət tarixçəsi')}</div>`;
  }
  function split(a, p) {
    return `<div class="split"><div style="width:${100 * p.mobile / p.price}%"></div></div>
      ${row('Mobil balansdan', money(p.mobile))}${row('Pulqabından', money(p.wallet))}
      <p class="note">Qalacaq məbləğ · mobil ${money(a.mobile_q - p.mobile)}, pulqabı ${money(a.wallet_q - p.wallet)}</p>`;
  }
  function quote(m, live) {
    const p = m.offer;
    return `<section class="card proposal" aria-label="Sınaq təklifi" tabindex="-1">
      <div class="digicell-quote-head"><span class="digicell-quote-icon">${icon('signal')}</span><span class="kicker">Sınaq təklifi · Real ödəniş edilmir</span></div><h2>${p.gb} GB · ${p.days} gün</h2>
      ${row('Cəmi', money(p.price))}${split(m.account,p)}
      <p><strong>Avtomatik yenilənir.</strong> Tarif dəyişmir. ${p.wallet ? 'Pulqabı razılığı yalnız bu alış üçündür.' : ''}</p>
      <details><summary>Təklifin tam mətni</summary><p>${esc(displayText(m.reply))}</p></details>
      ${live ? `<div class="stack">${button('confirm','Təsdiq edirəm','solid')}
        ${button('decline','İmtina edirəm')}${p.wallet ? button('mobile','Pulqabımdan istifadə etmə','link') : ''}</div>`
        : '<small>Təklif bağlanıb</small>'}</section>`;
  }

  const outgoing = text => `<div class="digicell-message digicell-message-user"><div class="digicell-message-bubble">
    <p class="mine">${esc(displayText(text))}</p></div></div>`;
  function turn(m, i, isLast) {
    const live = isLast && !m.closed;
    let content = m.kind === 'quote' ? quote(m, live) : `<p>${esc(displayText(m.reply))}</p>`;
    if (m.kind === 'success') content = `<h2 class="ok digicell-success-pill">${icon('check')} Sınaq paketi aktivləşdi</h2>` + content;
    if (['success','balance'].includes(m.kind)) content += balances(m.account);
    if (m.recovered) content += active(m.account);
    if (m.kind === 'packages' && live) content += button('packages','Büdcəmə uyğun paket tap','solid');
    if (m.summary) content += `<div class="card"><b>Operator üçün xülasə</b><p>${esc(displayText(m.summary))}</p>
      <button class="secondary" data-copy="${i}">Kopyala</button></div>`;

    return `<article class="turn">${outgoing(m.user)}
      <div class="digicell-message digicell-message-assistant"><div class="digicell-message-avatar"><span></span><span></span></div>
      <div class="digicell-message-bubble reply">${content}${sources(m.source_ids)}</div></div>
      ${live && m.kind !== 'quote' ? shortcuts(m.suggestions || []) : ''}</article>`;
  }
  function shortcuts(items) {
    return `<div class="chips">${items.map(msg => ask(msg)).join('')}</div>`;
  }
  let checkingAlerts = false;
  async function refreshAlerts() {
    if (checkingAlerts || view !== 'chat' || busy || !ticket?.session || ticket.pending ||
        ticket.check || currentQuote() || !navigator.onLine || document.hidden || !gate.hidden) return;
    const session = ticket.session;
    const node = $('#service-alerts');
    if (!node) return;
    checkingAlerts = true;
    try {
      const {notices} = await api('alerts', {session});
      if (ticket?.session !== session || busy || node !== $('#service-alerts') || !Array.isArray(notices)) return;
      const text = displayText(notices.join('\n'));
      if (text === node.textContent) return;
      const thread = $('#thread');
      const readingLatest = thread.scrollHeight - thread.clientHeight - thread.scrollTop < 10;
      node.textContent = text;
      node.hidden = !text;
      if (readingLatest) thread.scrollTop = thread.scrollHeight;
    } catch {
      // A notice is advisory. Never retry a message or invalidate the session.
    } finally { checkingAlerts = false; }
  }
  window.setInterval?.(refreshAlerts, 15000);
  function chat(sending) {
    let thread = messages.map((m,i) => turn(m,i,!sending && i === messages.length-1)).join('');

    if (sending) thread += `<article class="turn">${outgoing(sending)}
      <div class="typing digicell-thinking" role="status"><i></i><i></i><i></i>
      <span id="waiting">${currentQuote() ? 'Sorğu yoxlanılır…' : 'DigiCell cavab hazırlayır…'}</span></div></article>`;
    if (previous.length) thread = restoredTopics() + thread;
    function quick(label, text, type) { return `<button class="digicell-quick" data-ask="${esc(text)}"><span class="digicell-quick-icon">${icon(type)}</span><span>${esc(label)}</span><span class="digicell-quick-plus">+</span></button>`; }
    const welcome = `<div class="digicell-welcome">
      <div class="digicell-welcome-mascot"><img src="assets/mascot.png" alt="DigiCell maskotu"><span class="digicell-mascot-glow"></span></div>
      <span class="digicell-eyebrow">SALAM!</span><h1>Gəl, bir yerdə<br><span>həll edək.</span></h1><p>İnternetdən balansına qədər.<br>Sən soruş, birlikdə uyğun yolu tapaq.</p>
      <div class="digicell-quick-grid">
        ${quick('Mənə uyğun paket tap', 'Mənə uyğun internet paketi tap.', 'signal')}
        ${quick('Balansımı göstər', 'Balansımı göstər', 'wallet')}
        ${quick('Bu SMS-i araşdır', 'SMS-dən çıxılan pulu araşdır.', 'scan')}
        ${quick('İnternetim işləmir', 'İnternetim işləmir.', 'life')}</div></div>`;

    return `<div class="digicell-conversation">
      <div id="service-alerts" class="service-alerts" role="status" hidden></div>
      <div class="digicell-chat-history" id="thread" tabindex="0" aria-label="Söhbət" aria-busy="${Boolean(sending)}">
        ${thread || welcome}</div>
      ${sending ? '' : `<form class="digicell-composer" id="composer" autocomplete="off">
        <button type="button" class="digicell-icon-button" data-act="upload" aria-label="Ekran görüntüsünə bax">${icon('plus')}</button>
        <textarea id="input" rows="1" aria-label="Mesajın" placeholder="Ağlındakı sualı yaz…" maxlength="4096"
          autocomplete="off" spellcheck="false" required>${esc(draft)}</textarea>
        <button class="digicell-icon-button digicell-voice" type="button" data-act="voice" aria-label="Səsli giriş">${icon('mic')}</button>
        <button class="digicell-send" type="submit">Göndər</button>
      </form><div class="digicell-composer-note">DigiCell · Mənbələri cavabın altında yoxlaya bilərsən.</div>`}
    </div>`;
  }
  function historyPage() {
    return restoredTopics() + '<p class="note">Mesajlar yalnız səhifə açıq olduğu müddətdə görünür.</p>' +
      (messages.length ? messages.map((m,i) => `<button class="card record" data-jump="${i}">
        <b>${esc(displayText(m.user))}</b><span>${esc(displayText(m.reply).slice(0,110))}</span></button>`).reverse().join('') :
      '<p>Hələ mesaj yoxdur.</p>') + button('chat','Söhbətə qayıt','solid');
  }
  function planNow() {
    return planPackages({account, packs:config.packs, ...plan});
  }
  function packages() {
    const filters = ['all',...new Set(config.packs.map(p => String(p.days)))];

    return `${pageHeading('SƏNİN RİTMİN', 'Bağlantın sənə uyğun olsun.', 'Müddəti və qiyməti müqayisə et. Ödəniş bölgüsünü təsdiqdən əvvəl yoxla.')}
      <div class="digicell-funds-strip">${icon('wallet')}<span>Mobil <b>${money(account.mobile_q)}</b></span>
      <span>Pulqabı <b>${money(account.wallet_q)}</b></span></div>
      <div class="filters">${filters.map(f => `<button data-days="${f}" aria-pressed="${plan.days === f}">
        ${f === 'all' ? 'Hamısı' : f + ' gün'}</button>`).join('')}</div>
      <div class="card options"><label>Büdcə, ₼ <input id="budget" type="text" autocomplete="off" maxlength="7"
        inputmode="decimal" aria-invalid="${plan.budget === null}" value="${plan.budget === null ? '' : String(plan.budget/100).replace('.', ',')}"></label>
      <label>Qalanı pulqabından<input type="checkbox" id="wallet" role="switch" ${plan.wallet ? 'checked' : ''}></label></div>
      <div id="forecast" aria-live="polite"></div><div id="choices" class="digicell-pack-grid"></div>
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

    $('#choices').innerHTML = options.map(p => `<article class="digicell-pack-card ${choice === p?'digicell-pack-featured':''}">
      <div class="digicell-pack-top"><span>${p.days} günlük internet</span>${choice===p?'<span class="digicell-pack-label">Seçilib</span>':icon('signal')}</div>
      <div class="digicell-pack-amount">${p.gb}<span>GB</span></div>
      <div class="digicell-pack-price"><b>${price(p.price)}</b><span>${p.days} gün</span></div>
      <button class="${choice===p?'digicell-primary':'digicell-secondary'}" data-preview="${esc(p.id)}"
        aria-label="Önizləməyə bax · ${p.gb} GB">Önizləməyə bax</button>
      <small>${p.reason ? esc(p.reason) : icon('reset')+' Avtomatik yenilənmə'}</small></article>`).join('');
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
    return `${pageHeading('PUL DETEKTİVİ','Bu ödəniş haradan gəlir?', 'SMS-dəki gündəlik haqqı yaz və 30 günlük ehtimal olunan xərci gör.')}
      <div class="digicell-investigation-grid">
        <form id="inspect" autocomplete="off" class="digicell-input-panel">
          <div class="digicell-panel-heading">${icon('scan')}<h2>Mesajı yoxlayaq</h2></div>
          <label for="sample">Bildiriş mətni</label>
          <textarea id="sample" rows="4" maxlength="1200" required
            spellcheck="false" autocomplete="off" placeholder="Şəxsi məlumatları silib mətni daxil et…"></textarea>
          <div class="digicell-form-actions"><button class="digicell-primary">Mətni araşdır</button>
          <button type="button" class="digicell-text-button" data-act="sample">Nümunə SMS</button></div>
          <p class="digicell-field-note">Mətn bu cihazda yoxlanılır. Kod, PIN və şəxsi məlumat yazma.</p>
          <button type="button" class="digicell-secondary" data-act="upload">${icon('image')} Ekran görüntüsünə bax</button>
        </form>
        <section id="analysis" aria-live="polite"><div class="digicell-result-placeholder">
          <div class="digicell-scan-illustration">${icon('scan')}</div><h3>Kiçik mesaj.<br>Aydın cavab.</h3>
        </div></section></div>`;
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
    const body = value === null ?
      '<p>Gündəlik haqq tapılmadı. Məbləği və valyutanı yoxla.</p>' :
      row('Gündəlik haqq', price(value)) + row('30 günlük ehtimal',price(value * 30)) +
      '<p>Hesablama yalnız yazdığın mətnə əsaslanır. Abunənin aktiv olduğunu göstərmir.</p>';
    $('#analysis').innerHTML = `<div class="card">${body}${/videoaz\.online/i.test(text) ?
      sources(['VAS-10','VAS-09']) : ''}${button('support','Dəstək al')}</div>`;
    $('#analysis').scrollIntoView({block:'nearest'});
  }
  const supportSets = {
    internet: [ ['Mobil internet', 'Telefonunda mobil internetin açıq olduğunu yoxla.'], ['Düzgün SIM', 'İki SIM varsa, internet üçün doğru xəttin seçildiyinə bax.'], ['Paket və xətt', 'Hesabındakı aktiv paketi və xəttin vəziyyətini yoxla.'], ['Yenidən bağlantı', 'Təyyarə rejimini qısa müddət açıb bağla və nəticəni yoxla.'] ],
    roaming: [ ['Hesabda rominq', 'Operator hesabında rominq xidmətinin aktivliyini yoxla.'], ['Telefon parametri', 'Telefonun Data Roaming parametrinə bax. Qiyməti təsdiqləmədən data istifadəsinə başlama.'], ['Şəbəkə seçimi', 'Şəbəkəni əl ilə seçərək tərəfdaş operatora qoşulmağa çalış.'], ['Rəsmi dəstək', 'Nəticə alınmırsa, olduğun ölkə və xəta mətni ilə dəstəyə müraciət et.'] ],
    balance: [ ['Hesabın vəziyyəti', 'Balansların və xəttin aktivliyini yoxla.'], ['Ödəniş bildirişi', 'Naməlum ödəniş barədə SMS varsa, Pul detektivində yoxla.'], ['Paket yenilənməsi', 'Mövcud internet paketinin avtomatik yenilənmə şərtinə bax.'], ['Müraciət xülasəsi', 'Səbəb aydın deyilsə, xülasəni rəsmi dəstək üçün hazırla.'] ]
  };
  function support() {
    const steps = supportSets[state.supportIssue];
    return `${pageHeading('ADDIM-ADDIM YANINDAYAM', 'Bağlantını birlikdə yoxlayaq.', 'Gördüyün problemi seç. Yoxladığın addımları işarələ və lazım olsa xülasəni hazırla.')}
      <div class="digicell-segmented" role="group" aria-label="Problem növü">
        ${[['internet','İnternet'],['roaming','Rominq'],['balance','Balans']].map(([v,l])=>`<button data-act="support-issue" data-issue="${v}" class="${state.supportIssue===v?'is-active':''}" aria-pressed="${state.supportIssue===v}">${l}</button>`).join('')}</div>
      <div class="digicell-support-layout">
        <div class="digicell-support-steps">
          ${steps.map(([title,body],i)=>`<label class="digicell-support-step ${state.checked.includes(i)?'is-done':''}"><input type="checkbox" data-act="support-check" data-step="${i}" ${state.checked.includes(i)?'checked':''}>
            <span class="digicell-step-check">${icon('check')}</span><span><b>${title}</b><p>${body}</p></span></label>`).join('')}<button class="digicell-primary" data-act="summary">Müraciət xülasəsini hazırla</button>${state.supportIssue==='roaming'?sources(['ROAM-02']):''}</div>
        <div class="digicell-support-visual">
          <div class="digicell-phone-outline"><span></span>${icon('signal')}<b>Bağlantı yoxlaması</b><small>${state.checked.length} / ${steps.length} addım işarələnib</small><div class="digicell-support-progress"><i style="width:${state.checked.length / steps.length * 100}%"></i></div></div>
          <button class="digicell-secondary" data-act="upload">${icon('image')} Ekran görüntüsünə bax</button></div></div>
<div class="stack">${ask('Xəttim aktivdir?')}${ask('Xaricdə şəbəkəyə qoşula bilmirəm.')}
      ${ask('Paket yenilənməsin, amma qalan internetimi itirmək istəmirəm.','Avtomatik yenilənməni necə dayandırım?')}
      ${ask('Operatorla danışmaq istəyirəm')}${button('security','Şübhəli SMS-i yoxla')}</div>${sources(['SUP-02'])}`;
  }

  // Local OCR and dictation only fill an editable draft, never an account action.
  let voice, previewReader;
  function stopVoice() {
    const active = voice;
    voice = null;
    if (active) active.abort();
  }
  function releaseImage() {
    if (previewReader) previewReader.abort();
    previewReader = null;
    $('#preview')?.replaceChildren();
  }
  detail.addEventListener('close', () => {
    if (detail.open) return;
    stopVoice();
    releaseImage();
    detail.replaceChildren();
  });
  function showVoice() {
    const supported = window.SpeechRecognition || window.webkitSpeechRecognition;
    sheet('Səsli giriş', supported ?
      `<p>Brauzer səsi tanımaq üçün onu öz xidmətinə göndərə bilər. Şəxsi məlumat demə. Mətni göndərməzdən əvvəl yoxla.</p>
      <p id="dictation" role="status"></p>${button('listen','Dinləməyə başla','solid')}` :
      '<p>Bu brauzerdə səsli giriş əlçatan deyil. Telefonun klaviaturasındakı mikrofonla diktə edə bilərsən.</p>');
  }
  function listen(b) {
    const status = $('#dictation');
    if (!status || voice) return;
    const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
    try {
      const recognition = new Speech();
      voice = recognition;
      b.disabled = true;
      recognition.lang = 'az-AZ';
      recognition.interimResults = false;
      recognition.onresult = event => {
        if (voice !== recognition || !detail.open || view !== 'chat') return;
        const result = event.results[0]?.[0]?.transcript?.trim();
        if (!result) return;
        const input = $('#input');
        input.value = (input.value + ' ' + result).trim().slice(0,input.maxLength);
        input.dispatchEvent(new Event('input', {bubbles:true}));
        voice = null;
        detail.close();
        input.focus();
      };
      recognition.onend = recognition.onerror = () => {
        if (voice !== recognition) return;
        voice = null;
        b.disabled = false;
        status.textContent = 'Səs tanınmadı. Mikrofon icazəsini yoxla və ya mətni yaz.';
      };
      recognition.start();
      status.textContent = 'Dinləyirəm…';
    } catch {
      voice = null;
      status.textContent = 'Səsli giriş açıla bilmədi. Mətni yaz.';
      b.disabled = false;
    }
  }
  function upload() {
    sheet('Ekran görüntüsü', `<p>Şəkildəki mətn lokal serverdə oxunur; şəkil OpenAI-yə göndərilmir. Oxunan mətni yoxlayıb söhbətə özün göndərəcəksən.</p>
      <label class="solid">Şəkil seç<input type="file" class="sr-only" id="digicell-upload" accept="image/png,image/jpeg,image/webp"></label>
      <div id="preview" role="status"></div>`);
  }
  function showFile(file) {
    if (!file) return;
    releaseImage();
    const box = $('#preview');
    if (!['image/png','image/jpeg','image/webp'].includes(file.type) || file.size > 1000000) {
      box.textContent = '1 MB-dək PNG, JPEG və ya WebP seç.';
      return;
    }
    const image = new Image();
    image.alt = 'Ekran görüntüsü';
    image.onerror = () => {
      if (box.contains(image)) { releaseImage(); box.textContent = 'Şəkil açılmadı.'; }
    };
    const reader = new FileReader();
    previewReader = reader;
    reader.onload = () => {
      if (reader !== previewReader || !box.isConnected || !detail.open) return;
      image.src = reader.result;
      box.replaceChildren(image);
      const read = document.createElement('button');
      read.type = 'button';
      read.className = 'solid';
      read.textContent = 'Mətni oxu və söhbətə əlavə et';
      read.onclick = async () => {
        if (busy || !ticket?.session) return;
        read.disabled = true;
        read.textContent = 'Mətn oxunur…';
        try {
          const result = await api('ocr', {session:ticket.session, image:String(reader.result).split(',')[1]});
          if (reader !== previewReader || !detail.open || !box.isConnected) return;
          if (typeof result.text !== 'string' || !result.text.trim()) throw new Error('Mətn oxunmadı.');
          draft = 'Bu mesajı dələduzluq baxımından yoxla:\n' + mask(result.text).slice(0,3500);
          open('chat');
          $('#input').value = draft;
          $('#input').dispatchEvent(new Event('input', {bubbles:true}));
          $('#input').focus();
        } catch (error) {
          if (reader !== previewReader || !box.isConnected) return;
          read.disabled = false;
          read.textContent = String(error.message || 'Mətni əl ilə köçür.');
        }
      };
      box.append(read);
    };
    reader.onerror = () => { if (reader === previewReader) box.textContent = 'Şəkil oxunmadı.'; };
    reader.readAsDataURL(file);
  }
  function supportSummary() {
    const topic = {internet:'Mobil internet', roaming:'Rouminq', balance:'Balans'}[state.supportIssue];
    const checked = state.checked.map(i => supportSets[state.supportIssue][i][0]);
    sheet('Müraciət xülasəsi', `<p>${esc(topic)}. ${checked.length ? 'Yoxladım — '+esc(checked.join(', '))+'.' : 'Hələ heç bir addım yoxlanılmayıb.'}</p>
      <button class="secondary" data-copy="support">Kopyala</button>`);
  }

  function open(mode, sending = '') {
    if (mode === 'security') {
      mode = 'chat';
      draft = 'Bu mesajı dələduzluq baxımından yoxla: ';
    }
    detail.close();
    stopVoice();
    gate.hidden = true;
    gate.replaceChildren();
    view = mode;
    homeCards();
    $('#home').hidden = mode !== 'home';
    if (mode === 'home') {
      panel.close();
      panel.replaceChildren();
      $('.scroll').scrollTop = 0;
      $('#home').focus({preventScroll:true});
      return;
    }
    const pages = {account:accountPage, history:historyPage, packages, support, detective:inspector};
    panel.dataset.page = mode;
    panel.classList.toggle('digicell-simple',state.family);
    panel.innerHTML = `<div class="digicell-app">
      <main class="digicell-main">
        <header class="digicell-app-header">
          <div class="digicell-header-title" id="heading" tabindex="-1"><span class="digicell-mobile-brand">DigiCell</span><span>${titles[mode]}</span></div>
          <div class="digicell-header-tools">
            ${mode === 'chat' ? `<button class="digicell-icon-button" data-act="history" aria-label="Tarixçə">${icon('clock')}</button>` : ''}
            <button type="button" class="theme-toggle"></button>
            <button class="digicell-icon-button" data-act="family" aria-label="Sadə rejim" aria-pressed="${state.family}">${icon('settings')}</button>
            <button class="digicell-icon-button" data-open="home" aria-label="Ana səhifəyə qayıt">${icon('close')}</button>
          </div>
        </header>
        <div class="digicell-demo-line">Sınaq hesabı · Real ödəniş edilmir.</div>
        <div class="digicell-screen ${mode === 'chat'?'digicell-chat-screen':''}">
          ${mode === 'chat' ? chat(sending) : `<section class="digicell-scroll-page" tabindex="0" aria-label="${titles[mode]}">${pages[mode]()}</section>`}
        </div>
        <nav class="dock" aria-label="Mobil tətbiq bölmələri">${window.buildDock(mode)}</nav>
      </main>
    </div>`;
    window.syncTheme();
    if (!panel.open) panel.show();
    panel.inert = Boolean(sending);
    if (mode === 'packages') forecast();
    if (mode === 'chat' && !sending && window.setInterval) setTimeout(refreshAlerts, 0);
    if (!navigator.onLine) connection();
    if (mode === 'chat' && (messages.length || sending)) {
      const last = $('#thread').lastElementChild;
      const target = last.querySelector('.proposal') || last;
      target.scrollIntoView({block:'start'});
      if (!sending && currentQuote()) target.focus({preventScroll:true});
      else if (!sending && matchMedia('(pointer:fine)').matches) $('#input').focus({preventScroll:true});
    } else $('#heading').focus({preventScroll:true});
  }
  window.DigiCellApp = {
    open(mode, context) {
      if (busy || !gate.hidden || !Object.hasOwn(titles,mode)) return;
      open(mode);
      if (context === 'voice') showVoice();
      if (context === 'image') upload();
    },
    close() { if (!busy && gate.hidden) open('home'); }
  };
  document.addEventListener('change', ({target}) => {
    if (target.id === 'digicell-upload') showFile(target.files[0]);
    if (target.dataset.step !== undefined) {
      const step = Number(target.dataset.step);
      state.checked = target.checked ? [...state.checked,step] : state.checked.filter(i=>i!==step);
      target.closest('label').classList.toggle('is-done',target.checked);
      const total = supportSets[state.supportIssue].length;
      $('.digicell-phone-outline small').textContent = state.checked.length+' / '+total+' addım işarələnib';
      $('.digicell-support-progress i').style.width = 100*state.checked.length/total+'%';
    }
  });
  document.addEventListener('click', async event => {
    const b = event.target.closest('button');
    if (!b || busy || !b.isConnected) return;
    const {act, ask:question, source, days, select, preview:packId, fixture, copy, jump} = b.dataset;
    if (act === 'family') {
      state.family = panel.classList.toggle('digicell-simple');
      b.setAttribute('aria-pressed',String(state.family));
      return;
    }
    if (act === 'voice') return showVoice();
    if (act === 'listen') return listen(b);
    if (act === 'upload') return upload();
    if (act === 'sample') {
      $('#sample').value = view === 'detective' ? 'Abunə haqqı gündəlik 0,45 AZN' : 'Təbriklər! Mükafatı almaq üçün kart məlumatlarını yaz.';
      $('#analysis').replaceChildren();
      $('#sample').focus();
      return;
    }
    if (act === 'support-issue') {
      if (state.supportIssue === b.dataset.issue) return;
      state.supportIssue = b.dataset.issue;
      state.checked = [];
      return open('support');
    }
    if (act === 'summary') return supportSummary();
    if (act === 'privacy') {
      privateBalance = !privateBalance;
      $('#announcement').textContent = '';
      homeCards();
      const orders = receipts();
      panel.querySelectorAll('.digicell-history-row strong').forEach((el,i) => {
        el.textContent = '−' + money(orders[i].offer.price);
      });
      const summary = b.closest('.summary');
      summary.innerHTML = accountSummary();
      summary.querySelector('.privacy').focus({preventScroll:true});
    } else if (act === 'tariff') {
      const ref = config.sources[account.tariff];
      if (ref) sheet(ref.title, `<p>${esc(ref.text)}</p>${ask('Tarifim nədir?', 'DigiCell-dən soruş')}`);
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
      try { await navigator.clipboard.writeText(copy === 'support' ? b.previousElementSibling.textContent : displayText(messages[Number(copy)].summary)); b.textContent = 'Kopyalandı'; }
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
      const raw = target.value.trim().replace(',', '.').replace(/^\./, '0.');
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
    if (e.key === 'Escape' && !detail.open && panel.open) window.DigiCellApp.close();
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
      const claim = () => navigator.locks.request('digicell:' + tab, {ifAvailable:true}, lock => {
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
