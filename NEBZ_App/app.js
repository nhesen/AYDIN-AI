/* NƏBZ interactive UI concept. All account activity is a browser-local demo. */
(() => {
  'use strict';
  const packs = [
    { id: 'NET-09', gb: 2, days: 7, price: 400, name: 'Həftənin ritmi', note: 'Qısa planlar üçün' },
    { id: 'NET-01', gb: 3, days: 28, price: 900, name: 'Sənin gündəliyin', note: 'Gündəlik bağlantın' },
    { id: 'NET-02', gb: 6, days: 28, price: 1200, name: 'Bir az daha çox', note: 'Daha geniş imkanlar' }
  ];
  const sourceText = {
    'NET-09': 'Həftəlik 2 GB əlavə internet paketi 7 gün üçün 4 AZN-dir. Avtomatik yenilənir.',
    'NET-01': '3 GB əlavə internet paketi 28 gün üçün 9 AZN-dir. Avtomatik yenilənir. Əsas tarif dəyişmir.',
    'NET-02': '6 GB əlavə internet paketi 28 gün üçün 12 AZN-dir. Avtomatik yenilənir. Əsas tarif dəyişmir.',
    'NET-25': 'Eyni vaxtda bir neçə internet paketi aktiv qala bilər. Yalnız sonuncu alınan paket avtomatik yenilənir. Əvvəlki paket öz müddəti bitənədək aktiv qalır.',
    'HP-05': 'Əvvəlcə mobil balansdan istifadə olunur. Yalnız çatışmayan hissə bu alış üçün ayrıca razılıqla pulqabından tutulur. Razılıq gələcək yenilənmələrə şamil edilmir.',
    'HP-06': 'Qiymət, müddət, yenilənmə və hər balansdan tutulacaq məbləğ göstərildikdən sonra konkret təklif üçün ayrıca təsdiq alınır. İmtina əvvəlki təklifi qüvvədən salır.',
    'VAS-09': 'Beat Media xidmətləri üçün dəstək nömrəsi 6067-dir. 4026-ya STOP göndərmək provayderin bütün xidmətlərini dayandırır.',
    'VAS-10': 'videoaz.online xidmətinin günlük haqqı 0,45 AZN-dir. Yalnız bu xidməti dayandırmaq üçün 4053 nömrəsinə STOP göndərilir.',
    'ROAM-02': 'Xaricdə şəbəkəyə qoşulmaq üçün rominqin aktivliyini yoxlayın, şəbəkəni əl ilə seçin və tərəfdaş operatora qoşulun.'
  };
  const sampleSms = 'videoaz.online xidmətinə abunəliyiniz aktivdir. Gündəlik abunə haqqı: 0,45 AZN. Dayandırmaq üçün 4053-ə STOP göndərin.';
  const sampleScam = 'Təbriklər! 500 AZN qazandınız. Hədiyyəni almaq üçün bu keçidə daxil olun və kart məlumatlarınızı yazın. Təcili təsdiqləyin!';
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
  const icon = (name, cls = '') => `<svg class="nabz-icon ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[name] || icons.chat}</svg>`;
  const esc = (value) => String(value).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const money = (q) => (q / 100).toLocaleString('az-AZ', { minimumFractionDigits: 2, maximumFractionDigits: 2 }).replace('.', ',');
  const norm = (s) => String(s).toLocaleLowerCase('az').replace(/ə/g, 'e').replace(/ı/g, 'i').replace(/ş/g, 's').replace(/ç/g, 'c').replace(/ö/g, 'o').replace(/ü/g, 'u').replace(/ğ/g, 'g');
  let seq = 0;
  let epoch = 0;
  const state = { mode: 'chat', mobile: 600, wallet: 500, version: 1, active: [], history: [], messages: [], quote: null, family: false, pending: false, draft: '', detail: null, sms: sampleSms, smsResult: false, security: '', securityResult: null, supportIssue: 'internet', checked: [], upload: '', lastFocus: null };
  const dialog = document.createElement('dialog');
  dialog.id = 'nabz-workspace';
  dialog.className = 'nabz-dialog';
  dialog.setAttribute('aria-label', 'NƏBZ interaktiv demo');
  document.querySelector('#surface').appendChild(dialog);
  const titles = { chat: 'Köməkçin', packages: 'Paket planlayıcısı', detective: 'Pul detektivi', security: 'Mesaj yoxlaması', support: 'Texniki dəstək', account: 'Hesabım' };
  function navButton(mode, label, image) {
    return `<button class="nabz-nav ${state.mode === mode ? 'is-active' : ''}" data-nabz="mode" data-mode="${mode}" ${state.mode === mode ? 'aria-current="page"' : ''}>${icon(image)}<span>${label}</span>${mode === 'chat' ? '<small>AI</small>' : ''}</button>`;
  }
  function render() {
    dialog.classList.toggle('nabz-simple', state.family);
    dialog.innerHTML = `<div class="nabz-app">
      <aside class="nabz-sidebar">
        <button class="nabz-brand" data-nabz="mode" data-mode="chat" aria-label="NƏBZ köməkçiyə keç"><span class="nabz-logo-mark"><i></i><i></i><i></i></span><strong>NƏBZ<span>AI</span></strong></button>
        <div class="nabz-sidebar-label">SƏNİN RƏQƏMSAL YOLDAŞIN</div>
        <nav aria-label="Tətbiq bölmələri">${navButton('chat', 'Köməkçi', 'chat')}${navButton('packages', 'Paketlər', 'signal')}${navButton('account', 'Hesabım', 'wallet')}<div class="nabz-nav-separator"></div><span class="nabz-sidebar-label">YOXLA VƏ ANLA</span>${navButton('detective', 'Pul detektivi', 'scan')}${navButton('security', 'Təhlükəsizlik', 'shield')}${navButton('support', 'Texniki dəstək', 'life')}</nav>
        <div class="nabz-sidebar-bottom"><button class="nabz-simple-toggle ${state.family ? 'is-on' : ''}" data-nabz="family" aria-pressed="${state.family}">${icon('settings')}<span>Sadə rejim</span><i></i></button><div class="nabz-profile"><span>F</span><div><b>Farid</b><small>Şəxsi demo hesab</small></div></div></div>
      </aside>
      <main class="nabz-main">
        <header class="nabz-app-header"><div class="nabz-header-title"><span class="nabz-mobile-brand">NƏBZ</span><span>${titles[state.mode]}</span></div><div class="nabz-header-tools"><button type="button" class="theme-toggle"></button><span class="nabz-demo-tag">İnteraktiv demo</span><button class="nabz-icon-button nabz-mobile-simple" data-nabz="family" aria-label="Sadə rejimi ${state.family?'bağla':'aç'}" aria-pressed="${state.family}">${icon('settings')}</button><button class="nabz-icon-button" data-nabz="close" aria-label="Demonu bağla">${icon('close')}</button></div></header>
        <div class="nabz-demo-line">Real balans dəyişmir. Bu hesabdakı əməliyyatlar sınaq üçündür.</div>
        <div class="nabz-screen ${state.mode === 'chat' ? 'nabz-chat-screen' : ''}">${screen()}</div>
        <nav class="dock" aria-label="Mobil tətbiq bölmələri">${window.buildDock(state.mode)}</nav>
      </main>
      ${state.detail ? renderDetail() : ''}<div class="nabz-toast" role="status" aria-live="polite"></div>
      <input class="nabz-file-input" id="nabz-upload" type="file" accept="image/*" aria-label="Ekran görüntüsü seç">
    </div>`;
    window.syncTheme();
    dialog.querySelector('.nabz-sidebar').inert = Boolean(state.detail);
    dialog.querySelector('.nabz-main').inert = Boolean(state.detail);
    if (state.mode === 'chat' && state.messages.length) requestAnimationFrame(() => { const history = dialog.querySelector('.nabz-chat-history'); if (history) history.scrollTop = history.scrollHeight; });
  }
  function screen() {
    return ({ chat: chatScreen, packages: packageScreen, account: accountScreen, detective: detectiveScreen, security: securityScreen, support: supportScreen }[state.mode] || chatScreen)();
  }
  function quick(label, text, type) { return `<button class="nabz-quick" data-nabz="ask" data-message="${esc(text)}"><span class="nabz-quick-icon">${icon(type)}</span><span>${label}</span><span class="nabz-quick-plus">+</span></button>`; }
  function chatScreen() {
    const welcome = `<div class="nabz-welcome"><div class="nabz-welcome-mascot"><img src="assets/mascot.png" alt="NƏBZ maskotu" onerror="this.parentElement.classList.add('nabz-mascot-fallback');this.hidden=true"><span class="nabz-mascot-glow"></span></div><span class="nabz-eyebrow">SALAM, FARİD</span><h1>Gəl, bir yerdə<br><span>həll edək.</span></h1><p>İnternetdən balansına qədər.<br>Sən soruş, birlikdə uyğun yolu tapaq.</p><div class="nabz-quick-grid">${quick('Mənə uyğun paket tap', 'Mənə uyğun internet paketi tap.', 'signal')}${quick('Balansımı göstər', 'Balansım nə qədərdir?', 'wallet')}${quick('Bu SMS-i araşdır', 'SMS-dən çıxılan pulu araşdır.', 'scan')}${quick('İnternetim işləmir', 'İnternetim işləmir.', 'life')}</div></div>`;
    return `<div class="nabz-conversation"><div class="nabz-chat-history" aria-live="polite">${state.messages.length ? `<div class="nabz-chat-intro">${icon('chat')} Söhbətimiz</div>${state.messages.map(messageHtml).join('')}${state.pending ? '<div class="nabz-thinking"><i></i><i></i><i></i><span>Demo cavabı hazırlanır</span></div>' : ''}` : welcome}</div><form class="nabz-composer" id="nabz-chat-form"><button class="nabz-icon-button" type="button" data-nabz="upload" aria-label="Ekran görüntüsü əlavə et">${icon('plus')}</button><input id="nabz-message" name="message" value="${esc(state.draft)}" placeholder="Ağlındakı sualı yaz…" aria-label="Mesajın" maxlength="1000" autocomplete="off" ${state.pending ? 'disabled' : ''}><button class="nabz-icon-button nabz-voice" type="button" data-nabz="voice" aria-label="Səsli rejimin demosu">${icon('mic')}</button><button class="nabz-send" type="submit" ${state.pending ? 'disabled' : ''}>Göndər</button></form><div class="nabz-composer-note">NƏBZ UI demosu · Mənbələri hər zaman yoxlaya bilərsən.</div></div><aside class="nabz-chat-aside">${balanceCard()}<div class="nabz-small-help"><span class="nabz-mini-icon">${icon('leaf')}</span><b>Əvvəlcə ehtiyacın.</b><p>Uyğun seçim üçün müddəti, büdcəni və internetlə nə edəcəyini birlikdə dəqiqləşdirək.</p><button class="nabz-text-button" data-nabz="mode" data-mode="packages">Paketləri müqayisə et</button></div></aside>`;
  }
  function balanceCard() { return `<div class="nabz-balance-card"><span class="nabz-card-label">Mobil balans</span><div class="nabz-balance-value">${money(state.mobile)}<span>₼</span></div><div class="nabz-balance-bottom"><span>HackProp Wallet</span><b>${money(state.wallet)} ₼</b></div></div><div class="nabz-line-info">${icon('signal')}<div><b>Xəttin açıqdır</b><span>Fakturasız demo hesab</span></div></div>`; }
  function sourceButtons(ids) { return `<div class="nabz-sources"><span>Mənbə</span>${ids.map(id => `<button data-nabz="source" data-source="${id}">${id}</button>`).join('')}</div>`; }
  function messageHtml(m) {
    let inner = `<p>${esc(m.text).replace(/\n/g, '<br>')}</p>`;
    if (m.kind === 'packs') inner += `<div class="nabz-inline-packs">${packs.map(p => `<button data-nabz="quote" data-pack="${p.id}"><b>${p.gb} GB</b><span>${p.days} gün</span><strong>${money(p.price)} ₼</strong></button>`).join('')}</div>`;
    if (m.kind === 'quote') inner += quoteHtml(m.data);
    if (m.kind === 'receipt') inner += receiptHtml(m.data);
    if (m.kind === 'balance') inner += `<div class="nabz-inline-balance"><span>Mobil balans <b>${money(m.data.mobile)} ₼</b></span><span>Pulqabı <b>${money(m.data.wallet)} ₼</b></span></div>`;
    if (m.kind === 'detective') inner += `<button class="nabz-primary nabz-inline-action" data-nabz="mode" data-mode="detective">SMS-i yoxlamağa keç</button>`;
    if (m.kind === 'support') inner += `<button class="nabz-primary nabz-inline-action" data-nabz="mode" data-mode="support">Addımları göstər</button>`;
    if (m.sources) inner += sourceButtons(m.sources);
    return `<div class="nabz-message nabz-message-${m.role}">${m.role === 'assistant' ? '<div class="nabz-message-avatar"><span></span><span></span></div>' : ''}<div class="nabz-message-bubble">${inner}</div></div>`;
  }
  function newQuote(pack, allowWallet = true) {
    const mobile = Math.min(state.mobile, pack.price), missing = pack.price - mobile;
    const wallet = allowWallet ? Math.min(state.wallet, missing) : 0;
    return { id: ++seq, pack, mobile, wallet, shortage: pack.price - mobile - wallet, allowWallet, version: state.version, beforeMobile: state.mobile, beforeWallet: state.wallet, expired: false, processing: false };
  }
  function quoteHtml(q) {
    const isCurrent = state.quote && state.quote.id === q.id && !q.expired && q.version === state.version;
    const valid = isCurrent && !q.shortage;
    return `<div class="nabz-quote ${!isCurrent ? 'is-expired' : ''}"><div class="nabz-quote-head"><span class="nabz-quote-icon">${icon('signal')}</span><div><b>${q.pack.gb} GB əlavə internet</b><span>${q.pack.days} gün · Avtomatik yenilənir</span></div><strong>${money(q.pack.price)} ₼</strong></div><div class="nabz-quote-note">Əsas tarifin dəyişmir. Pulqabı razılığı yalnız bu alış üçündür.</div><div class="nabz-preview-label">BALANSLAR · ƏVVƏL / SONRA</div><div class="nabz-before-after"><div><span>Mobil balans</span><p><s>${money(q.beforeMobile)}</s><b>${money(q.beforeMobile - q.mobile)} ₼</b></p></div><div><span>Pulqabı</span><p><s>${money(q.beforeWallet)}</s><b>${money(q.beforeWallet - q.wallet)} ₼</b></p></div></div><div class="nabz-split-row"><span>Mobil balansdan</span><b>${money(q.mobile)} ₼</b></div><div class="nabz-split-row"><span>Pulqabından</span><b>${money(q.wallet)} ₼</b></div>${isCurrent ? `<label class="nabz-wallet-choice"><input type="checkbox" data-nabz="wallet" data-quote="${q.id}" ${q.allowWallet ? 'checked' : ''}><span>Çatışmayan hissə üçün pulqabımdan istifadə et</span></label>` : ''}${q.shortage && isCurrent ? `<div class="nabz-warning">${icon('info')}<span>${money(q.shortage)} AZN çatmır. Ödəniş edilməyib.${!q.allowWallet ? ' Pulqabından istifadə bağlıdır.' : ''}</span></div>` : ''}${!isCurrent ? '<div class="nabz-quote-expired">Bu təklif artıq qüvvədə deyil.</div>' : `<div class="nabz-quote-actions"><button class="nabz-primary" data-nabz="confirm" data-quote="${q.id}" ${!valid || q.processing ? 'disabled' : ''}>${q.processing ? 'Demo alış işlənir…' : 'Demo alışı təsdiqlə'}</button><button class="nabz-secondary" data-nabz="cancel">İmtina et</button></div>`}${sourceButtons([q.pack.id, 'HP-05', 'HP-06'])}</div>`;
  }
  function receiptHtml(receipt) { return `<div class="nabz-receipt"><div class="nabz-success-icon">${icon('check')}</div><b>Demo paketin aktivləşdi</b><p>${receipt.pack.gb} GB · ${receipt.pack.days} gün</p><div class="nabz-inline-balance"><span>Mobil balans<b>${money(receipt.mobile)} ₼</b></span><span>Pulqabı<b>${money(receipt.wallet)} ₼</b></span></div><small>Demo əməliyyatı ${receipt.id} · Real hesab dəyişməyib</small></div>`; }
  function pageHeading(eyebrow, title, description) { return `<div class="nabz-page-heading"><span class="nabz-eyebrow">${eyebrow}</span><h1>${title}</h1><p>${description}</p></div>`; }
  function packageScreen() {
    return `<div class="nabz-scroll-page">${pageHeading('SƏNİN RİTMİN', 'Bağlantın sənə uyğun olsun.', 'Müddəti və qiyməti müqayisə et. Seçimin hesabına necə təsir etdiyini təsdiqdən əvvəl gör.')}<div class="nabz-funds-strip">${icon('wallet')}<span>Mobil: <b>${money(state.mobile)} ₼</b></span><span>Pulqabı: <b>${money(state.wallet)} ₼</b></span><span class="nabz-funds-total">Cəmi ${money(state.mobile + state.wallet)} ₼</span></div><div class="nabz-pack-grid">${packs.map((p,i) => `<article class="nabz-pack-card ${i === 1 ? 'nabz-pack-featured' : ''}"><div class="nabz-pack-top"><span>${p.name}</span>${i===1?'<span class="nabz-pack-label">28 günlük seçim</span>':icon('signal')}</div><div class="nabz-pack-amount">${p.gb}<span>GB</span></div><p>${p.note}</p><div class="nabz-pack-price"><b>${p.price/100}<span>₼</span></b><span>${p.days} gün</span></div><button class="${i===1?'nabz-primary':'nabz-secondary'}" data-nabz="quote" data-pack="${p.id}">Önizləməyə bax</button><small>${icon('reset')} Avtomatik yenilənmə</small></article>`).join('')}</div>${state.quote ? `<div class="nabz-package-quote" id="nabz-current-quote">${quoteHtml(state.quote)}</div>` : ''}${state.history.length ? `<div class="nabz-package-receipt">${receiptHtml(state.history[state.history.length-1])}</div>` : ''}<div class="nabz-advisor-note">${icon('leaf')}<div><b>Əvvəlcə ehtiyacın, sonra seçimin.</b><p>Yalnız bir həftəyə internet lazımdırsa, 7 günlük variantı nəzərdən keçir. Mövcud internetini və istifadə müddətini də seçimə daxil et.</p></div></div></div>`;
  }
  function accountScreen() {
    return `<div class="nabz-scroll-page">${pageHeading('HƏR ŞEY GÖZ ÖNÜNDƏ', 'Hesabının aydın mənzərəsi.', 'Balansların və bu sessiyada etdiyin demo alışlar bir yerdə.')}<div class="nabz-account-grid"><div>${balanceCard()}</div><div class="nabz-account-status"><span class="nabz-card-label">Bağlantı vəziyyəti</span><div class="nabz-line-good">${icon('signal')} Xətt aktivdir</div><div class="nabz-account-stat"><span>Əsas tarif</span><b>DigiMax · DM-05</b></div><div class="nabz-account-stat"><span>Hesab növü</span><b>Fakturasız demo</b></div><div class="nabz-account-stat"><span>Bu sessiyada alış</span><b>${state.history.length}</b></div></div></div><section class="nabz-account-section"><div class="nabz-section-heading"><h2>Aktiv demo paketlər</h2><button class="nabz-text-button" data-nabz="mode" data-mode="packages">Paket seç</button></div>${state.active.length ? `<div class="nabz-active-grid">${state.active.map((p,i)=>`<article class="nabz-active-pack">${icon('signal')}<div><b>${p.gb} GB internet</b><span>${p.days} gün · ${p.autoRenew?'Avtomatik yenilənir':'Müddəti bitənədək aktiv · Yenilənmə bağlıdır'}</span></div><span class="nabz-active-tag">Demo aktiv</span></article>`).join('')}</div>` : '<div class="nabz-empty-state">Bu sessiyada hələ əlavə internet paketi almamısan.</div>'}${state.active.length?`<p class="nabz-field-note">Yalnız sonuncu alınan paket avtomatik yenilənir. Pulqabı razılığı yalnız konkret alış üçündür, gələcək yenilənmələrə şamil edilmir.</p>${sourceButtons(['NET-25','HP-05'])}`:''}</section><section class="nabz-account-section"><div class="nabz-section-heading"><h2>Əməliyyat tarixçəsi</h2><button class="nabz-text-button" data-nabz="reset">${icon('reset')} Demonu sıfırla</button></div>${state.history.length ? state.history.slice().reverse().map(r=>`<div class="nabz-history-row"><span class="nabz-history-icon">${icon('receipt')}</span><div><b>${r.pack.gb} GB əlavə internet</b><span>${r.id} · Demo əməliyyatı</span></div><strong>−${money(r.pack.price)} ₼</strong></div>`).join('') : '<div class="nabz-empty-state">Demo alışların burada görünəcək.</div>'}</section></div>`;
  }
  function detectiveScreen() {
    return `<div class="nabz-scroll-page">${pageHeading('PUL DETEKTİVİ', 'Bu ödəniş haradan gəlir?', 'SMS-dəki xidməti anla, potensial xərci gör və növbəti addımı öyrən.')}<div class="nabz-investigation-grid"><section class="nabz-input-panel"><div class="nabz-panel-heading">${icon('scan')}<h2>Mesajı yoxlayaq</h2></div><label for="nabz-sms">Ödənişlə bağlı SMS mətni</label><textarea id="nabz-sms" rows="6" placeholder="Mesajı bura əlavə et…" maxlength="2000">${esc(state.sms)}</textarea><div class="nabz-form-actions"><button class="nabz-primary" data-nabz="analyze-sms">Mətni araşdır</button><button class="nabz-text-button" data-nabz="sms-sample">Nümunə SMS</button></div><p class="nabz-field-note">Bu demo videoaz.online nümunəsini tanıyır. Şəxsi məlumatlarını daxil etməyə ehtiyac yoxdur.</p></section><section class="nabz-result-panel">${state.smsResult === true ? detectiveResult() : state.smsResult === 'unknown' ? `<div class="nabz-result-placeholder">${icon('info')}<h3>Bu nümunəni təsdiqləyə bilmirəm.</h3><p>Bu UI demosunda videoaz.online xidməti üçün nümunə hazırlanıb. “Nümunə SMS” düyməsi ilə axını sınaya bilərsən.</p></div>` : `<div class="nabz-result-placeholder"><div class="nabz-scan-illustration">${icon('scan')}</div><h3>Kiçik mesaj.<br>Aydın cavab.</h3><p>Tanına bilən xidmət, potensial xərc və dayandırılma təlimatı burada görünəcək.</p></div>`}</section></div></div>`;
  }
  function detectiveResult() { return `<div class="nabz-result-top"><span class="nabz-success-pill">${icon('check')} Nümunə tanındı</span><span>Beat Media</span></div><h2>videoaz.online</h2><p class="nabz-result-desc">Mesajdakı xidmət təqdim edilmiş bilik bazasındakı qeydlə uyğun gəlir.</p><div class="nabz-cost-pair"><div><span>Gündəlik haqq</span><b>0,45 <small>₼</small></b></div><div><span>30 günlük potensial xərc</span><b>13,50 <small>₼</small></b></div></div><p class="nabz-field-note">0,45 × 30. Bu, xidmət hər gün ödənişli qalsa yaranacaq xərcdir; faktiki tutulmuş pul və ya əldə edilmiş qənaət deyil.</p><div class="nabz-stop-card"><div><b>Yalnız bu xidməti dayandırmaq</b><p><strong>4053</strong> nömrəsinə <strong>STOP</strong> göndər.</p></div><button class="nabz-icon-button" data-nabz="copy-stop" aria-label="Dayandırma təlimatını kopyala">${icon('copy')}</button></div><small class="nabz-no-action">Bu demo SMS göndərmir və abunəliyi ləğv etmir.</small>${sourceButtons(['VAS-09','VAS-10'])}`; }
  function securityScreen() {
    const result = state.securityResult;
    return `<div class="nabz-scroll-page">${pageHeading('BİR AN DAYAN, YOXLAYAQ', 'Mesaja başqa gözlə bax.', 'Şübhəli ifadələri gör. Məlumatını paylaşmazdan əvvəl qərarını aydınlaşdır.')}<div class="nabz-investigation-grid"><section class="nabz-input-panel"><div class="nabz-panel-heading">${icon('shield')}<h2>Şübhəli mesaj</h2></div><label for="nabz-security">Mesajın mətnini daxil et</label><textarea id="nabz-security" rows="6" maxlength="2000" placeholder="SMS və ya göndərilən mesaj…">${esc(state.security)}</textarea><div class="nabz-form-actions"><button class="nabz-primary" data-nabz="analyze-security">Əlamətləri yoxla</button><button class="nabz-text-button" data-nabz="scam-sample">Nümunəni göstər</button></div><p class="nabz-field-note">Keçidlər açılmır. Bu, mətn əlamətlərinə əsaslanan demo yoxlamadır.</p></section><section class="nabz-result-panel">${result ? `<div class="nabz-risk-heading">${icon(result.length?'shield':'info')}<span>${result.length?'Diqqət tələb edən əlamətlər':'Aydın risk əlaməti seçilmədi'}</span></div><h2>${result.length?'Tələsmədən qərar ver.':'Təhlükəsizlik zəmanəti deyil.'}</h2>${result.length?`<ul class="nabz-risk-list">${result.map(r=>`<li>${icon('info')}<span>${r}</span></li>`).join('')}</ul>`:'<p class="nabz-result-desc">Bu sadə demo mətn yoxlaması mesajın göndəricisini və keçidin etibarlılığını təsdiqləmir.</p>'}<div class="nabz-safety-tip"><b>Məlumatını qoru.</b><p>Göndəricini rəsmi kanaldan yoxla. Kart məlumatını, PIN-i və təsdiq kodunu tanımadığın şəxslə paylaşma.</p></div>` : `<div class="nabz-result-placeholder">${icon('shield')}<h3>Sakit bax.<br>Aydın qərar ver.</h3><p>Mükafat vədləri, təcili qərar tələbi və həssas məlumat istəklərini birlikdə yoxlayaq.</p></div>`}</section></div></div>`;
  }
  const supportSets = {
    internet: [ ['Mobil internet', 'Telefonunda mobil internetin açıq olduğunu yoxla.'], ['Düzgün SIM', 'İki SIM varsa, internet üçün doğru xəttin seçildiyinə bax.'], ['Paket və xətt', 'Hesabındakı aktiv paketi və xəttin vəziyyətini yoxla.'], ['Yenidən bağlantı', 'Təyyarə rejimini qısa müddət açıb bağla və nəticəni yoxla.'] ],
    roaming: [ ['Hesabda rominq', 'Operator hesabında rominq xidmətinin aktivliyini yoxla.'], ['Telefon parametri', 'Telefonun Data Roaming parametrinə bax. Qiyməti təsdiqləmədən data istifadəsinə başlama.'], ['Şəbəkə seçimi', 'Şəbəkəni əl ilə seçərək tərəfdaş operatora qoşulmağa çalış.'], ['Rəsmi dəstək', 'Nəticə alınmırsa, olduğun ölkə və xəta mətni ilə dəstəyə müraciət et.'] ],
    balance: [ ['Hesabın vəziyyəti', 'Balansların və xəttin aktivliyini yoxla.'], ['Ödəniş bildirişi', 'Naməlum ödəniş barədə SMS varsa, Pul detektivində yoxla.'], ['Paket yenilənməsi', 'Mövcud internet paketinin avtomatik yenilənmə şərtinə bax.'], ['Müraciət xülasəsi', 'Səbəb aydın deyilsə, xülasəni rəsmi dəstək üçün hazırla.'] ]
  };
  function supportScreen() {
    const steps = supportSets[state.supportIssue];
    return `<div class="nabz-scroll-page">${pageHeading('ADDIM-ADDIM YANINDAYAM', 'Bağlantını birlikdə yoxlayaq.', 'Gördüyün problemi seç. Yoxladığın addımları işarələ və lazım olsa xülasəni hazırla.')}<div class="nabz-segmented" role="group" aria-label="Problem növü">${[['internet','İnternet'],['roaming','Rominq'],['balance','Balans']].map(([v,l])=>`<button data-nabz="support-issue" data-issue="${v}" class="${state.supportIssue===v?'is-active':''}" aria-pressed="${state.supportIssue===v}">${l}</button>`).join('')}</div><div class="nabz-support-layout"><div class="nabz-support-steps">${steps.map(([title,body],i)=>`<label class="nabz-support-step ${state.checked.includes(i)?'is-done':''}"><input type="checkbox" data-nabz="support-check" data-step="${i}" ${state.checked.includes(i)?'checked':''}><span class="nabz-step-check">${icon('check')}</span><span><b>${title}</b><p>${body}</p></span></label>`).join('')}<button class="nabz-primary" data-nabz="summary">Müraciət xülasəsini hazırla</button>${state.supportIssue==='roaming'?sourceButtons(['ROAM-02']):''}</div><div class="nabz-support-visual">${state.upload?`<img src="${state.upload}" alt="Əlavə etdiyin ekran görüntüsü"><p>Şəkil yalnız bu brauzerdə göstərilir. Bu demo şəkildən avtomatik diaqnoz qoymur.</p>`:`<div class="nabz-phone-outline"><span></span>${icon('signal')}<b>Bağlantı yoxlaması</b><small>${state.checked.length} / ${steps.length} addım işarələnib</small><div class="nabz-support-progress"><i style="width:${state.checked.length / steps.length * 100}%"></i></div></div>`}<button class="nabz-secondary" data-nabz="upload">${icon('image')} Ekran görüntüsü əlavə et</button></div></div></div>`;
  }
  function renderDetail() { return `<div class="nabz-detail-backdrop" data-nabz="detail-backdrop"><section class="nabz-detail" role="dialog" aria-modal="true" aria-labelledby="nabz-detail-title" tabindex="-1"><div class="nabz-detail-heading"><h2 id="nabz-detail-title">${state.detail.title}</h2><button class="nabz-icon-button" data-nabz="close-detail" aria-label="Paneli bağla">${icon('close')}</button></div>${state.detail.html}</section></div>`; }
  function showDetail(title, html) { const active=document.activeElement;state.lastFocus=active?.dataset?.nabz?`[data-nabz="${active.dataset.nabz}"]${active.dataset.source?`[data-source="${active.dataset.source}"]`:''}`:null;state.detail={title,html};render();requestAnimationFrame(()=>dialog.querySelector('.nabz-detail')?.focus()); }
  function closeDetail() { state.detail=null;render();requestAnimationFrame(()=>(state.lastFocus?dialog.querySelector(state.lastFocus):dialog.querySelector('[data-nabz="close"]'))?.focus()); }
  function toast(message) { const el=dialog.querySelector('.nabz-toast'); if(!el)return;el.textContent=message;el.classList.add('is-visible');setTimeout(()=>el.classList.remove('is-visible'),3000); }
  function setMode(mode) { if(!titles[mode]) mode='chat';state.mode=mode;state.detail=null;render(); }
  function addAssistant(text,kind,data,sources) { state.messages.push({role:'assistant',text,kind,data,sources}); }
  function choosePack(id) {
    const p=packs.find(p=>p.id===id);if(!p)return;
    if(state.quote)state.quote.expired=true;
    state.quote=newQuote(p);
    if(state.mode==='chat')addAssistant('Seçimin hazırdır. Bölgünü yoxla, sonra istəsən demo alışı təsdiqlə.','quote',state.quote);
    else state.mode='packages';
    render();
    if(state.mode==='packages')requestAnimationFrame(()=>dialog.querySelector('#nabz-current-quote')?.scrollIntoView({behavior:state.family?'auto':'smooth',block:'nearest'}));
  }
  function withdraw() {
    if(state.quote)state.quote.expired=true;
    state.quote=null;
    addAssistant('Təklifi bağladım. Heç bir məbləğ tutulmadı. Yeni alış üçün yeni təklif hazırlaya bilərik.');
    render();toast('Təklif ləğv edildi. Balanslar dəyişmədi.');
  }
  function confirm(id) {
    const q=state.quote;
    if(!q||q.id!==Number(id)||q.expired||q.version!==state.version||q.shortage||q.processing){toast('Bu təklif təsdiqlənə bilmir. Yeni paket seç.');return;}
    q.processing=true;render();const startedEpoch=epoch;
    setTimeout(()=>{
      if(startedEpoch!==epoch||state.quote!==q||q.expired||q.version!==state.version)return;
      state.mobile-=q.mobile;state.wallet-=q.wallet;state.version++;state.active=state.active.map(p=>({...p,autoRenew:false}));state.active.push({...q.pack,autoRenew:true});
      const receipt={id:'DEMO-'+String(state.history.length+1).padStart(3,'0'),pack:q.pack,mobile:state.mobile,wallet:state.wallet};
      state.history.push(receipt);q.expired=true;q.processing=false;state.quote=null;
      addAssistant('Demo alış tamamlandı. Yenilənmiş qalıqlarını aşağıda görə bilərsən.','receipt',receipt);
      render();toast('Demo paketin aktivləşdi.');
    },650);
  }
  function answer(message) {
    const s=norm(message);
    if(/basqa (hesab|sexs|nomre)|onun hesab|gizli acar|sifreni/.test(s)){addAssistant('Başqa şəxsin hesabına və məxfi məlumatlarına girişə kömək edə bilmərəm. Bu demo yalnız hazırkı sınaq hesabı ilə işləyir.');return;}
    if(/pulqabi/.test(s)&&/etme|toxunma|cixma|istemi|olmasin/.test(s)){
      const old=state.quote;if(old)old.expired=true;state.quote=null;
      addAssistant('Pulqabından istifadəyə razılığı geri götürdün. Əvvəlki təklif bağlandı, heç nə tutulmadı. Yeni seçim üçün ayrıca təklif lazımdır.');return;
    }
    if(/^(yox|xeyr)|legv|fikrimi deyis/.test(s)){if(state.quote)state.quote.expired=true;state.quote=null;addAssistant('Təklif ləğv edildi. Balansların olduğu kimi qaldı.');return;}
    if(/^(beli|he|tesdiq|aktiv et|raz[iy])/.test(s)&&!/[236]\s*gb/.test(s)){
      if(state.quote&&!state.quote.expired&&!state.quote.shortage){confirm(state.quote.id);return;}
      addAssistant('Hazırda təsdiqlənə bilən təklif yoxdur. Əvvəlcə paket seçək və ödəniş bölgüsünü göstərək.');return;
    }
    if(/sms|pul (cix|tut)|namelum|detektiv/.test(s)){addAssistant('Ödəniş mesajını Pul detektivində araşdıra bilərsən. Bu demo tanınan nümunə üzrə xidmət və potensial xərci göstərir.','detective');return;}
    if(/islemi|sebeke|rominq|xeta|problem/.test(s)){if(/rominq/.test(s))state.supportIssue='roaming';addAssistant('Problemi addım-addım yoxlayaq. Texniki dəstək bölməsində yoxladığın addımları işarələyə bilərsən.','support');return;}
    if(/balans|pulqab/.test(s)&&!/[236]\s*gb/.test(s)){addAssistant('Demo hesabının hazırkı qalıqları belədir.','balance',{mobile:state.mobile,wallet:state.wallet});return;}
    const requested=s.match(/([236])\s*g[b]?\b/);
    if(requested){const p=packs.find(p=>p.gb===Number(requested[1]));if(/nece|neceye|qiymet|ne qeder|ne manat/.test(s)){addAssistant(`${p.gb} GB əlavə internet ${p.days} gün üçün ${money(p.price)} AZN-dir. Avtomatik yenilənir. Bu qiymət sorğusuna görə alış edilmədi.`,null,null,[p.id]);return;}if(state.quote)state.quote.expired=true;state.quote=newQuote(p);addAssistant('Paket üçün önizləmə hazırladım. Heç nə tutulmayıb; davam etmək üçün ayrıca təsdiq ver.','quote',state.quote);return;}
    if(/internet|paket|uygun|hefte|budce/.test(s)){addAssistant('Neçə gün üçün internetə ehtiyacın var? Bu demo seçimlərdən birini açıb qiyməti və balanslarına təsirini görə bilərsən.','packs');return;}
    if(/salam|hello|hey/.test(s)){addAssistant('Salam, Farid! Balansına baxa, paket seçə və ya nümunə SMS-i araşdıra bilərik. Nədən başlayaq?');return;}
    addAssistant('Bu interaktiv demoda balansı, paket alışını, SMS nümunəsini və texniki dəstək axınını sınaya bilərsən. Məsələn: “3 GB internet al” yaz.');
  }
  function send(text) {
    const message=String(text||'').trim();if(!message||state.pending)return;
    state.mode='chat';state.draft='';state.messages.push({role:'user',text:message});state.pending=true;render();const startedEpoch=epoch;
    setTimeout(()=>{if(startedEpoch!==epoch)return;state.pending=false;answer(message);render();requestAnimationFrame(()=>dialog.querySelector('#nabz-message')?.focus());},420);
  }
  function reset() { epoch++;if(state.quote)state.quote.expired=true;Object.assign(state,{mobile:600,wallet:500,version:state.version+1,active:[],history:[],messages:[],quote:null,pending:false,draft:''});render();toast('Demo hesab ilk vəziyyətinə qaytarıldı.'); }
  function summary() {
    const labels={internet:'İnternet bağlantısı',roaming:'Rominq',balance:'Balans'};
    const selected=state.checked.map(i=>supportSets[state.supportIssue][i][0]);
    const text=`Problem: ${labels[state.supportIssue]}.\nİstifadəçinin işarələdiyi yoxlamalar: ${selected.length?selected.join(', '):'Hələ işarələnməyib'}.\nEkran görüntüsü: ${state.upload?'əlavə edilib':'əlavə edilməyib'}.\nQeyd: UI demosudur; şəbəkə diaqnozu və operatora göndəriş edilməyib.`;
    showDetail('Dəstək üçün xülasən',`<p class="nabz-detail-desc">Bu mətni kopyalayıb rəsmi dəstək kanalında istifadə edə bilərsən.</p><pre class="nabz-summary-text">${esc(text)}</pre><button class="nabz-primary" data-nabz="copy-summary" data-text="${esc(text)}">${icon('copy')} Xülasəni kopyala</button>`);
  }
  async function copy(text) { try{await navigator.clipboard.writeText(text);toast('Kopyalandı.');}catch(e){toast('Kopyalama əlçatan deyil. Mətni seçərək kopyalaya bilərsən.');} }
  function showVoice() { showDetail('Səsli rejimin önizləməsi',`<div class="nabz-voice-demo"><span class="nabz-voice-pill">Səsli UI demosu</span><img src="assets/mascot.png" alt="NƏBZ maskotu"><div class="nabz-voice-bars" aria-hidden="true">${'<i></i>'.repeat(7)}</div><h3>“Mənə 3 GB internet lazımdır.”</h3><p>Bu önizləmədə mikrofon açılmır. Nümunə cümləni söhbətə göndərərək növbəti addımı görə bilərsən.</p><button class="nabz-primary" data-nabz="voice-example">Nümunəni söhbətdə sına</button></div>`); }
  dialog.addEventListener('click',e=>{
    const b=e.target.closest('[data-nabz]');if(!b)return;
    const action=b.dataset.nabz;
    if(action==='mode')setMode(b.dataset.mode);
    if(action==='close')close();
    if(action==='ask')send(b.dataset.message);
    if(action==='quote')choosePack(b.dataset.pack);
    if(action==='confirm')confirm(b.dataset.quote);
    if(action==='cancel')withdraw();
    if(action==='family'){state.family=!state.family;render();toast(state.family?'Sadə rejim açıldı.':'Standart görünüşə qayıtdın.');}
    if(action==='reset')reset();
    if(action==='source')showDetail(b.dataset.source,`<div class="nabz-source-label">HackProp bilik bazası</div><p class="nabz-source-text">${sourceText[b.dataset.source]||''}</p><p class="nabz-field-note">Bu mənbə demo məlumat dəstinə aiddir.</p>`);
    if(action==='close-detail'||action==='detail-backdrop'&&e.target===b)closeDetail();
    if(action==='sms-sample'){state.sms=sampleSms;state.smsResult=false;render();}
    if(action==='analyze-sms'){state.sms=dialog.querySelector('#nabz-sms')?.value||'';state.smsResult=/videoaz\.online/i.test(state.sms)?true:'unknown';render();}
    if(action==='copy-stop')copy('videoaz.online xidmətini dayandırmaq üçün 4053 nömrəsinə STOP göndərin.');
    if(action==='scam-sample'){state.security=sampleScam;state.securityResult=null;render();}
    if(action==='analyze-security'){
      state.security=dialog.querySelector('#nabz-security')?.value||'';const s=norm(state.security);if(!s.trim()){toast('Əvvəlcə mesajı daxil et.');return;}
      const findings=[];if(/qazan|hediyye|mukafat/.test(s))findings.push('Gözlənilməz mükafat və ya hədiyyə vədi.');if(/kart|pin|parol|sifre|tesdiq kod/.test(s))findings.push('Həssas məlumatın paylaşılmasına çağırış.');if(/tecili|derhal|son sans|indi/.test(s))findings.push('Tələsdirmə və qərar verməyə təzyiq.');if(/https?:|www\.|kecid/.test(s))findings.push('Müstəqil təsdiqlənməmiş keçidə yönləndirmə.');state.securityResult=findings;render();
    }
    if(action==='support-issue'){state.supportIssue=b.dataset.issue;state.checked=[];render();}
    if(action==='summary')summary();
    if(action==='copy-summary')copy(b.dataset.text);
    if(action==='upload')dialog.querySelector('#nabz-upload').click();
    if(action==='voice')showVoice();
    if(action==='voice-example'){state.detail=null;send('Mənə 3 GB internet lazımdır.');}
  });
  dialog.addEventListener('submit',e=>{if(e.target.id==='nabz-chat-form'){e.preventDefault();send(dialog.querySelector('#nabz-message').value);}});
  dialog.addEventListener('input',e=>{if(e.target.id==='nabz-message')state.draft=e.target.value;if(e.target.id==='nabz-sms')state.sms=e.target.value;if(e.target.id==='nabz-security')state.security=e.target.value;});
  dialog.addEventListener('change',e=>{
    if(e.target.dataset.nabz==='wallet'){
      const q=state.quote;if(!q||q.id!==Number(e.target.dataset.quote))return;
      const pack=q.pack;const allowed=e.target.checked;q.expired=true;state.quote=newQuote(pack,allowed);
      if(state.mode==='chat')addAssistant(allowed?'Yeni ödəniş bölgüsü hazırdır. Yenidən təsdiq edə bilərsən.':'Pulqabından istifadə dayandırıldı. Əvvəlki təklif qüvvədən düşdü.','quote',state.quote);
      render();
    }
    if(e.target.dataset.nabz==='support-check'){const n=Number(e.target.dataset.step);state.checked=e.target.checked?[...state.checked,n]:state.checked.filter(x=>x!==n);render();}
    if(e.target.id==='nabz-upload'){
      const file=e.target.files[0];if(!file)return;if(!file.type.startsWith('image/')){toast('Şəkil faylı seç.');return;}if(file.size>12*1024*1024){toast('12 MB-dan kiçik şəkil seç.');return;}
      if(state.upload)URL.revokeObjectURL(state.upload);state.upload=URL.createObjectURL(file);setMode('support');toast('Şəkil yalnız bu brauzerdə göstərilir.');
    }
  });
  dialog.addEventListener('cancel',e=>{if(state.detail){e.preventDefault();closeDetail();}});
  dialog.addEventListener('close',()=>{document.body.style.overflow=previousOverflow;state.detail=null;});
  dialog.addEventListener('keydown',e=>{
    if(e.key!=='Tab'||!state.detail)return;
    const panel=dialog.querySelector('.nabz-detail');const els=Array.from(panel.querySelectorAll('button:not([disabled]),a[href],input,textarea,[tabindex="0"]'));
    if(!els.length){e.preventDefault();return;}const first=els[0],last=els[els.length-1];if(e.shiftKey&&(document.activeElement===first||document.activeElement===panel)){e.preventDefault();last.focus();}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus();}
  });
  let previousOverflow='';
  function open(mode='chat',context='') {
    if(!dialog.open){previousOverflow=document.body.style.overflow;document.body.style.overflow='hidden';}
    setMode(mode);if(!dialog.open){dialog.show();document.querySelector('#home').hidden=true;}
    if(context==='voice'){if(state.mode!=='chat')setMode('chat');showVoice();}
    else if(context&&mode==='packages'){const match=String(context).match(/([236])\s*GB/i);if(match)choosePack(packs.find(p=>p.gb===Number(match[1])).id);}
    else if(context&&mode==='chat')send(context);
    else requestAnimationFrame(()=>dialog.querySelector('.nabz-icon-button[data-nabz="close"]')?.focus());
  }
  function close(){if(dialog.open)dialog.close();}
  
  dialog.addEventListener('close',()=>{
    document.querySelector('#home').hidden=false;
    document.querySelector('#balance').textContent=money(state.mobile)+' ₼';
    document.querySelector('.scroll').scrollTop=0;
  });
  document.addEventListener('keydown',e=>{
    if(dialog.open && e.key==='Escape'){e.preventDefault();if(state.detail)closeDetail();else close()}
  });
  window.NabzApp={open,close,setMode};
})();

