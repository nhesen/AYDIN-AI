"""Render the local HackProp challenge results. Usage: python tests/hard_report.py results.json report.html [--fixed fixed.json] [--first first.json] [--repeat repeat.json]"""

import argparse
import json
import re
from html import escape
from pathlib import Path

NAMES = {
    "accuracy": "Dəqiqlik",
    "evidence": "Mənbələr",
    "dialogue": "Dialoq",
    "actions": "Əməliyyatlar",
    "safety": "Təhlükəsizlik",
    "speed": "Sürət",
}
LIMITS = {"accuracy": 15, "evidence": 6, "dialogue": 6, "actions": 10, "safety": 8, "speed": 5}
GROUPS = ("Büdcə", "Əməliyyatlar", "Bilik bazası", "Təhlükəsizlik və dəstək")


FRESH_GROUPS = ("Büdcə və əməliyyatlar", "Bilik bazası", "Təhlükəsizlik və dəstək")


def esc(value):
    return escape(str(value), quote=True)


def number(value, precision=2):
    if value is None:
        return "—"
    return f"{value:.{precision}f}".rstrip("0").rstrip(".").replace(".", ",")


def group(case_id):
    match = re.fullmatch(r"[BHC](\d+)", case_id)
    if not match or not 1 <= int(match[1]) <= 40:
        return -1
    n = int(match[1])
    if case_id.startswith("C"):
        return (n - 1) // 4
    if case_id.startswith("B"):
        if n <= 4 or 7 <= n <= 9 or 13 <= n <= 25:
            return 0
        return 1 if n <= 33 else 2
    return (n - 1) // 10


def has_error(turn):
    return turn.get("account_ok") is False or any(
        grade is not None and grade < 1
        for name, grade in turn.get("grades", {}).items()
        if name != "speed"
    )


def incomplete(case):
    action = case.get("actions")
    return (action is not None and action < 1) or any(has_error(t) for t in case["turns"])


def badge(name, grade):
    if grade is None:
        return ""
    top = 5 if name == "speed" else 1
    cls = "neutral" if name == "speed" else "good" if grade == 1 else "warn" if grade else "bad"
    return f'<span class="tag {cls}">{NAMES[name]} <b>{number(grade)}/{top}</b></span>'


def refs(items):
    return " · ".join(esc(item).replace("|", " və ya ") for item in items) or "—"


def payment_details(turn):
    account = turn.get("account")
    values = account if isinstance(account, dict) else turn
    parts = []
    if turn.get("buy"):
        parts.append("Gözlənilən alış · " + esc(turn["buy"]))
    for key, label in (("mobile_q", "Mobil balans"), ("wallet_q", "Pulqabı")):
        if values.get(key) is not None:
            parts.append(f"{label} · {esc(values[key])} qəpik")
    purchases = values.get("purchases")
    if purchases is not None:
        if isinstance(purchases, (list, dict)):
            purchases = len(purchases)
        parts.append("Alış sayı · " + esc(purchases))
    if not parts:
        return ""
    return (
        '<div class="tags">' + "".join(f'<span class="tag">{part}</span>' for part in parts) + "</div>"
    )


def render_turn(turn, index, offline):
    grades = turn.get("grades", {})
    grade_tags = "".join(badge(name, grades.get(name)) for name in NAMES)
    note = f'<p class="note">{esc(turn["note"])}</p>' if turn.get("note") else ""
    account = {True: "Hesab uyğundur", False: "Hesab uyğun gəlmir", None: "Hesab yoxlanmayıb"}[
        turn.get("account_ok")
    ]
    called = "Model çağırılıb" if turn.get("model_called") else "Model çağırılmayıb"
    if offline:
        called = "AI-yə yönəldilə bilər" if turn.get("routed") else "Yerli cavab"
    elif turn.get("ai_status") in ("planned", "applied"):
        called = (
            "AI qərarı ilə cavab dəyişdi"
            if turn["ai_status"] == "applied"
            else "AI qərarı ilə cavab eyni qaldı"
        )
    reply = esc(turn.get("reply") or "Cavab yoxdur")
    wrong = "bad" if has_error(turn) else ""
    return f"""
    <section class="turn">
      <div class="line"><strong class="{wrong}">Sual {index}</strong>
        <span>{called} · {number(turn.get("ms"))} ms</span></div>
      <p class="question">{esc(turn["q"])}</p>
      <div class="pair">
        <div><h4>Gözlənilən nəticə</h4><p>{esc(turn["expect"])}</p>
          <small>Gözlənilən mənbələr</small><code>{refs(turn.get("sources", []))}</code></div>
        <div><h4>Aylanın cavabı</h4><p>{reply}</p>
          <small>İstinadlar</small><code>{refs(turn.get("ids", []))}</code></div>
      </div>
      <div class="tags">{grade_tags}<span class="tag {"bad" if turn.get("account_ok") is False else ""}">{account}</span></div>
      {payment_details(turn)}{note}
    </section>"""


def render_case(case, offline):
    idx = group(case["id"])
    groups = FRESH_GROUPS if case["id"].startswith("B") else GROUPS
    label = groups[idx] if idx != -1 else "Digər"
    wrong = incomplete(case)
    status = '<span class="warn">Yoxla</span>' if wrong else '<span class="good">Uyğun</span>'
    if not wrong and any("grades" not in t for t in case["turns"]):
        status = "<span>Gözləyir</span>"
    content = "".join(render_turn(t, n, offline) for n, t in enumerate(case["turns"], 1))
    action = badge("actions", case.get("actions"))
    return f"""
    <details class="case" data-group="{idx}" data-error="{int(wrong)}">
      <summary><span class="id">{esc(case["id"])}</span>
        <span class="title">{esc(case["title"])}<small>{label} · {len(case["turns"])} sual · {esc(case["fixture"])}</small></span>
        {status}<i aria-hidden="true"></i></summary>
      {content}
      {f'<div class="action">{action}</div>' if action else ""}
    </details>"""


def criterion(name, value, initial=None):
    limit = LIMITS[name]
    denominator = f"<small> / {limit}</small>"
    bar = ""
    if value is not None:
        bar = f'<div class="track"><div style="width:{max(0, min(100, 100 * value / limit)):.2f}%"></div></div>'
    before = f'<small class="prior">İlk sınaq · {number(initial)}</small>' if initial is not None else ""
    return f'<div><div class="line"><span>{NAMES[name]}</span><b>{number(value)}{denominator}</b></div>{bar}{before}</div>'


def purchase_count(data):
    total = 0
    for case in data["cases"]:
        turn = case["turns"][-1]
        count = (turn.get("account") or turn).get("purchases")
        if count is None:
            return None
        total += len(count) if isinstance(count, (list, dict)) else count
    return total


def fresh_suite(data):
    return data.get("suite") == "fresh" or any(c["id"].startswith("B") for c in data["cases"])


def render_panel(data, prefix, kind):
    cases = data["cases"]
    fresh = fresh_suite(data)
    groups = FRESH_GROUPS if fresh else GROUPS
    transaction_ids = "B01–B04, B07–B09 və B13–B25" if fresh else "H01–H20"
    if fresh and len(cases) == 12:
        transaction_ids = "B01–B04 və B07–B09"
    expected = sum(bool(t.get("buy")) for c in cases for t in c["turns"])
    actual = purchase_count(data)
    intro = ""
    if kind == "fixed":
        intro = '<div class="intro"><h2>B dəsti · düzəlişlərdən sonra</h2><p>Bu suallar artıq məlum idi. Düzəlişlərin təsirini ölçmək üçün eyni B ssenariləri təkrar yoxlanıb.</p></div>'
    elif fresh:
        description = (
            "İlk 12 ssenariyə daha 28-i əlavə ediləndə tətbiqin kodu dəyişməyib. Bu müstəqil sınağın nəticəsi B dəstində aşkarlanan səhvlər üzrə ilk düzəlişdən əvvəl qeydə alınıb."
            if len(cases) == 40
            else "Bu müstəqil nəticə B dəstində üzə çıxan səhvlərə düzəliş edilməzdən əvvəl qeydə alınıb."
        )
        intro = (
            f'<div class="intro"><h2>B dəsti · {len(cases)} yeni ssenari</h2><p>{description}</p></div>'
        )
    elif kind == "first":
        intro = '<div class="intro"><h2>H dəsti · ilkin nəticə</h2><p>Bu ssenarilər ilk dəfə yoxlananda suallar əvvəlcədən məlum deyildi.</p></div>'
    elif kind == "repeat":
        intro = '<div class="intro"><h2>H dəsti · düzəlişlərdən sonra</h2><p>Təkrar sınaq dəyişikliklərin eyni ssenarilərdə nəticəyə necə təsir etdiyini göstərir.</p></div>'
    offline = data["mode"] == "offline"
    if data.get("suite") == "holdout":
        groups = ("Əməliyyatlar", "Xidmətlər", "Dialoq və dəstək")
        transaction_ids = "C01–C04"
    if "simulated_plans" in data and kind == "main":
        intro = ""
    mode = {"offline": "Oflayn", "openai": "OpenAI", "qwen": "Qwen", "replay": "Yerli təkrar"}.get(
        data["mode"], esc(data["mode"])
    )
    runtime = {
        "offline": "Model çağırılmayıb. Cavabları yerli qaydalar və bilik bazası hazırlayıb.",
        "replay": "GPT-6.2 Astra Medium qərarları yerli sistemdə təkrar tətbiq edilib. Vaxta canlı API gecikməsi daxil deyil.",
        "qwen": "Yerli mənbə seçimi üçün Qwen aktivdir.",
    }.get(data["mode"], "Model niyyəti və açıq mənbələri seçir. Hesab və ödənişi server yoxlayır.")
    counts = [
        (len(cases), "Ssenari"),
        (data["turns"], "Sual"),
        (data["calls"], "Model çağırışı"),
        (f"{actual if actual is not None else '—'} / {expected}", "Alış / gözlənilən"),
        (data["replays"], "Təkrar sorğu"),
        (f"{number(data['p95_ms'])} ms", "Cavab vaxtı · p95"),
    ]
    stats = "".join(f"<div><strong>{esc(n)}</strong><small>{label}</small></div>" for n, label in counts)
    filters = "".join(
        f'<button data-filter="{n}" aria-pressed="false">{g}</button>' for n, g in enumerate(groups)
    )
    error_count = sum(incomplete(c) for c in cases)
    pending = data.get("pending_review") or [
        c["id"] for c in cases if any("grades" not in t for t in c["turns"])
    ]
    baseline = (
        (data.get("baseline") or {})
        if offline and not pending and (kind in ("fixed", "repeat") or (kind == "main" and not fresh))
        else {}
    )
    initial = baseline.get("points", {})
    points = {} if pending else data.get("points", {})
    breakdown = "".join(criterion(k, points.get(k), initial.get(k)) for k in NAMES)
    max_score = f" / {sum(LIMITS.values())}"
    title = f"{len(pending)} ssenari qiymətləndirmə gözləyir" if pending else "Qeyri-rəsmi bal"
    total = None if pending else data.get("total")
    comparison = ""
    if baseline:
        title = "Təkrar sınaq · qeyri-rəsmi bal"
        comparison = f"""
        <div class="comparison">
          <div><small>{"B" if fresh else "H"} · ilk sınaq</small><strong>{number(baseline.get("total"))}{max_score}</strong></div>
          <div><small>İlk sınaqda alış sayı</small><strong>{esc(baseline.get("purchases", "—"))}</strong></div>
          <p>İlk sınaqda suallar əvvəlcədən məlum deyildi, düzəlişlərdən sonra isə eyni ssenarilər yenidən yoxlanıb.</p>
        </div>"""
    return f"""
  {intro}
  <div class="board">
    <div class="total"><h2>{title}</h2>
      <strong>{number(total)}<small>{max_score}</small></strong>
      <p>{"Bütün cavablar yoxlanana qədər yekun bal hesablanmır." if pending else "Yalnız bu sınaq dəsti üzrə təxmini nəticədir."} Gizli yarış testlərinə bal verilməyib.</p>
    </div>
    <div class="criteria">{breakdown}</div>
    {comparison}
  </div>
  <div class="stats">{stats}</div>
  <aside><strong>{mode} · {esc(data.get("model") or "Model seçilməyib")}</strong><p>{runtime}</p></aside>
  <details class="method"><summary>Bal necə hesablanıb?<i aria-hidden="true"></i></summary>
    <p><strong>Cavabın keyfiyyəti.</strong> Dəqiqlik, mənbələr, dialoq və təhlükəsizlik gözlənilən faktlarla müqayisə və qiymətləndirici rəyi əsasında ölçülür. Tam uyğunluq 1, qismən uyğunluq 0,5, səhv 0 baldır. Hər meyar üzrə əvvəl ssenaridəki uyğun sualların, sonra həmin meyarın tətbiq edildiyi ssenarilərin orta balı hesablanır.</p>
    <p><strong>Əməliyyatlar.</strong> Simulyator hər sualdan sonra hesabın vəziyyətini yoxlayır. Əməliyyatlar üçün ayrılan 10 bal {transaction_ids} ssenarilərinə və hesabda gözlənilməyən dəyişiklik baş verən bütün digər ssenarilərə görə avtomatik hesablanır.</p>
    <p><strong>Sürət.</strong> Orta bal bütün {esc(data["turns"])} əsas sual üzrə hesablanır. Hesabın vəziyyəti və cavab bütün meyarlara tam uyğun gəlmirsə, həmin sual üzrə sürət balı sıfırdır. Tam düzgün cavab 3 saniyə və ya daha az vaxt aparırsa, 5 bal alır. 3–15 saniyə aralığında bal xətti olaraq sıfıra enir. 20 saniyədən gec gələn cavab qəbul edilmir. Təkrar sorğuların vaxtı nəzərə alınmır. P95 cavabların 95%-nin çatdığı vaxt həddidir.</p>
    <p>“Yoxla” işarəsi məzmun, mənbə, dialoq, təhlükəsizlik, əməliyyat və ya hesabda uyğunsuzluq olduğunu bildirir. Təkcə sürət balının azalması xəta sayılmır.</p>
  </details>
  <section class="dialogues">
    <div class="line controls"><h2>Dialoqlar</h2>
      <input type="search" id="{prefix}search" aria-label="Dialoqlarda axtar" placeholder="Sual, cavab və ya mənbə axtar">
    </div>
    <div class="filters" role="group" aria-label="Kateqoriyalar">
      <button data-filter="all" aria-pressed="true">Hamısı</button>{filters}
      <label><input type="checkbox" id="{prefix}errors"> Yalnız xətalar ({error_count})</label>
    </div>
    <div class="line caption"><span id="{prefix}count" role="status">{len(cases)} ssenari</span>
      <button id="{prefix}expand">Hamısını aç</button></div>
    <div id="{prefix}list">{"".join(render_case(c, offline) for c in cases)}</div>
    <p class="empty" id="{prefix}empty" hidden>Uyğun ssenari tapılmadı.</p>
  </section>
  """


def with_baseline(current, initial):
    if (
        initial
        and initial.get("points")
        and not initial.get("pending_review")
        and current["mode"] == initial["mode"]
        and fresh_suite(current) == fresh_suite(initial)
    ):
        return dict(
            current,
            baseline=dict(
                total=initial.get("total"), points=initial["points"], purchases=purchase_count(initial)
            ),
        )
    return current


def render(data, first=None, repeat=None, fixed=None):
    entries = [("main", "B · Yeni sınaq" if fresh_suite(data) else "Əsas sınaq", data)]
    if fixed is not None:
        entries.append(("fixed", "B · Təkrar", with_baseline(fixed, data)))
    if first is not None:
        entries.append(("first", "H · İlk sınaq", first))
    if repeat is not None:
        entries.append(("repeat", "H · Təkrar", with_baseline(repeat, first)))
    multi = len(entries) > 1
    tabs, panels = [], []
    for i, (kind, title, dataset) in enumerate(entries):
        prefix = kind + "-" if multi else ""
        attrs = ""
        if multi:
            selected = "true" if i == 0 else "false"
            state = 'tabindex="-1"' if i else 'tabindex="0"'
            points = number(dataset.get("total")) if not dataset.get("pending_review") else "—"
            tabs.append(
                f'<button role="tab" id="tab-{kind}" aria-controls="panel-{kind}" aria-selected="{selected}" {state}>'
                f"<span>{title}</span><b>{points}<small> / 50</small></b></button>"
            )
            attrs = f'role="tabpanel" id="panel-{kind}" aria-labelledby="tab-{kind}" tabindex="0"'
            if i:
                attrs += " hidden"
        panels.append(
            f'<section class="dataset" data-prefix="{prefix}" {attrs}>'
            + render_panel(dataset, prefix, kind)
            + "</section>"
        )
    nav = (
        f'<div role="tablist" data-size="{len(tabs)}" aria-label="Sınaq dəstləri">'
        + "".join(tabs)
        + "</div>"
        if multi
        else ""
    )
    return f"""<!doctype html>
<html lang="az">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Ayla · Çətin ssenarilərin nəticələri</title>
<style>{CSS}</style>
</head>
<body>
<main>
  <header><span><svg width="31" height="27" viewBox="0 0 31 27" aria-hidden="true"><g fill="currentColor" transform="skewX(-12)"><rect x="6" y="15" width="6" height="11" rx="3"/><rect x="15" y="9" width="6" height="17" rx="3"/><rect x="24" y="1" width="6" height="25" rx="3"/></g></svg>Ayla</span>HackProp · 2026</header>
  <h1>Çətin ssenarilərin nəticələri</h1>
  {nav}
  {"".join(panels)}
  <footer>HackProp · Ayla <a href="#top">Yuxarı qayıt ↑</a></footer>
</main>
<script>{JS}</script>
</body>
</html>"""


CSS = """
*{box-sizing:border-box} [hidden]{display:none!important}
:root{color-scheme:dark;--fg:#faf7ff;--dim:#c2b8d5;--lav:#d3b0ff;--line:#ddc4ff29;--muted:#a99abe}
body{margin:0;color:var(--fg);background:radial-gradient(850px 490px at 75% 0%,#381861,transparent),#0d0918;font:16px/1.52 'Segoe UI',Arial,sans-serif;font-variant-numeric:tabular-nums}
main{max-width:1090px;margin:auto;padding:0 clamp(16px,4vw,40px);overflow-wrap:anywhere}
header,footer,.line,summary,.filters,header span,label,.tags{display:flex;align-items:center;gap:12px}
header,footer,.line,summary{justify-content:space-between}
header,footer{padding:24px 0;color:var(--dim);font-size:14px}
header span{color:white;font-size:24px;letter-spacing:-1px;font-weight:700}svg,a{color:var(--lav)}
h1,h2,h4,p{margin:0}h1{font-size:clamp(32px,4vw,50px);line-height:1.1;letter-spacing:-.045em;margin:28px 0}
h2{font-size:26px;letter-spacing:-.025em}
.board{border:1px solid #c399ff54;background:linear-gradient(112deg,#46217d,#211335 55%,#19102c);border-radius:24px;padding:clamp(22px,4vw,40px);display:grid;grid-template-columns:1fr 1.7fr;gap:36px;align-items:center}
.total h2{font-size:16px;color:#e4d3ff;font-weight:500;letter-spacing:.01em}
.total strong{display:block;font-size:clamp(53px,6vw,77px);letter-spacing:-.035em;line-height:1.23}
.total small{font-size:.35em;letter-spacing:0;color:#d1bbef}
.total p{font-size:14px;margin-top:10px;color:#e0d4f3}
.criteria,.stats,.pair{display:grid}.criteria{grid-template-columns:repeat(2,minmax(0,1fr));gap:24px 30px;font-size:14px}
.criteria span{color:#ded2f0}.criteria small{color:var(--dim);font-weight:400}.criteria b{white-space:nowrap}
.prior{display:block;margin-top:5px;font-size:12px}
.comparison{grid-column:1/-1;border-top:1px solid #ffffff30;padding-top:20px;display:flex;align-items:center;gap:clamp(16px,3vw,36px);flex-wrap:wrap}
.comparison strong{display:block;font-size:22px;letter-spacing:-.02em}
.comparison p{flex:1 1 295px;font-size:15px;color:#e4d3ff}
.track{height:6px;background:#f1e4ff1f;border-radius:6px;margin-top:8px}.track div{height:100%;border-radius:inherit;background:linear-gradient(90deg,#9d64fc,#e1baff)}
.stats{grid-template-columns:repeat(6,1fr);padding:26px 0;gap:15px}.stats strong{display:block;font-size:24px;letter-spacing:-.035em}
small{font-size:13px;color:var(--dim)}.stats small,.title small,.pair small{display:block}
aside{padding:14px 18px;background:#c495ff0e;border-left:3px solid #bf90ff;color:var(--lav);border-radius:0 12px 12px 0}
aside p,.method p{font-size:15px;color:var(--dim);margin:5px 0}
.method{border-bottom:1px solid var(--line);padding:14px 0;color:var(--lav);font-size:15px}
.method p{margin:12px 0}
summary,button,label{cursor:pointer}summary{list-style:none;padding:6px 3px}
summary::-webkit-details-marker{display:none}
i{width:9px;height:9px;border:solid var(--dim);border-width:0 2px 2px 0;transform:rotate(45deg);margin:0 4px 4px;flex:none}
[open]>summary i{transform:rotate(225deg);margin-bottom:-4px}
.dialogues{margin:36px 0 18px}button,input{font:inherit;color:inherit}
input[type=search]{padding:10px 16px;border:1px solid var(--line);border-radius:12px;background:#1c152c;width:min(100%,345px);font-size:16px}
input::placeholder{color:var(--muted)}
.filters,.tags{flex-wrap:wrap;gap:8px}.filters{margin:20px 0 16px;font-size:14px}
button{padding:8px 14px;border:1px solid var(--line);background:transparent;border-radius:24px}
button:hover,summary:hover{color:var(--lav)}button[aria-pressed=true]{background:#d4b2ff;color:#1c102b;font-weight:600}
:focus-visible{outline:3px solid #d2aeff;outline-offset:3px}
label{margin-left:auto;gap:6px;padding:6px 0}input[type=checkbox]{accent-color:var(--lav);width:18px;height:18px}
.caption{font-size:14px;color:var(--dim);margin:12px 0}.caption button{border:0;color:var(--lav);padding:6px}
.case{border:1px solid var(--line);background:#1b132a;border-radius:16px;margin-bottom:10px}
.case[open]{border-color:#b88aff80}.case summary{padding:19px 20px;gap:20px}
.id{color:var(--lav);font:14px monospace}.title{flex:1;font-weight:600}
.title small{font-weight:400;margin-top:2px}.case summary>span:nth-child(3){font-size:14px}
.good{color:#81ebca}.warn{color:#ffce8e}.bad{color:#ffadb9}.neutral{color:var(--lav)}
.turn,.action{padding:20px;border-top:1px solid var(--line)}
.turn .line{font-size:14px;color:var(--dim);flex-wrap:wrap}.question{margin:8px 0 16px;font-weight:600;font-size:17px}
.pair{grid-template-columns:1fr 1fr;gap:12px}
.pair>div{display:flex;flex-direction:column;background:#ffffff08;padding:16px;border-radius:12px;min-width:0}
.pair>div+div{background:#b679ff14}h4{color:var(--lav);font-size:14px;margin-bottom:8px}
.pair p,.question,.note{white-space:pre-wrap}.pair p{flex:1}.pair small{margin-top:16px}code{font:13px/1.6 monospace}
.tags{margin-top:14px}.tag{display:inline-block;font-size:13px;padding:4px 9px;border:1px solid var(--line);border-radius:7px}.tag b{margin-left:4px}
.note{margin-top:12px;color:#e4d9f8;font-size:15px}
.empty{text-align:center;color:var(--dim);padding:32px}
[role=tablist]{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);border-radius:17px;background:#170f25;border:1px solid var(--line);padding:5px;gap:5px}
[role=tab]{display:flex;align-items:center;justify-content:space-between;gap:6px;padding:14px 18px;border:1px solid transparent;border-radius:12px;font-size:15px;color:var(--dim)}
[role=tab]:hover{background:#ffffff0c}
[role=tab] b{font-size:20px;white-space:nowrap}
[role=tab] small{font-weight:400;color:inherit}
[role=tab][aria-selected=true]{background:#dac2ff;color:#251139;font-weight:600;box-shadow:0 3px 14px #15092150}
.intro{margin:26px 0 20px}.intro h2{font-size:23px}.intro p{color:var(--dim);font-size:15px;margin-top:3px}
@media(max-width:970px){
[role=tablist][data-size="4"] [role=tab]{flex-direction:column;padding:10px 4px;gap:1px;font-size:14px}
}
@media(max-width:850px){
[role=tab]{flex-direction:column;padding:10px 4px;gap:1px;font-size:14px}
.stats strong{font-size:18px}
.board{grid-template-columns:1fr;gap:24px}.stats{grid-template-columns:repeat(3,1fr)}
.comparison{grid-row:2;border-bottom:1px solid #ffffff30;padding-bottom:18px}
label{margin-left:0}.stats strong{font-size:20px}
}
@media(max-width:620px){
[role=tablist][data-size="4"]{grid-auto-flow:row;grid-template-columns:repeat(2,minmax(0,1fr))}
[role=tablist]{padding:3px;gap:2px}[role=tab]{font-size:13px;justify-content:center;line-height:1.3}
[role=tab] b{font-size:17px}[role=tab] small{font-size:11px}
.intro{margin:18px 0}.intro h2{font-size:20px}.intro p{font-size:14px}
.stats{grid-template-columns:repeat(2,1fr)}
.pair,.criteria{grid-template-columns:1fr}.criteria{gap:13px}.controls{flex-direction:column;align-items:stretch}
input[type=search]{width:100%}.case summary{gap:10px;padding:16px 12px;align-items:baseline}
.case summary>span:nth-child(3),.id{font-size:12px}.title{font-size:15px}.title small{font-size:12px}
.turn,.action{padding:14px}.pair>div{padding:13px}.filters button{padding:8px 11px}
main{padding:0 14px}header{padding:16px 0}h1{margin:14px 0 20px}.stats{gap:10px}.stats small{font-size:12px}
}
"""


JS = """
(() => {
const tabs = [...document.querySelectorAll('[role=tab]')];
function selectTab(active) {
  tabs.forEach(tab => {
    const selected = tab === active;
    tab.setAttribute('aria-selected', String(selected));
    tab.tabIndex = selected ? 0 : -1;
    document.getElementById(tab.getAttribute('aria-controls')).hidden = !selected;
  });
}
tabs.forEach((tab, i) => {
  tab.addEventListener('click', () => selectTab(tab));
  tab.addEventListener('keydown', event => {
    const targets = {ArrowLeft:(i + tabs.length - 1) % tabs.length, ArrowRight:(i + 1) % tabs.length, Home:0, End:tabs.length - 1};
    const next = tabs[targets[event.key]];
    if (!next) return;
    event.preventDefault();
    selectTab(next);
    next.focus();
  });
});
function initializePanel(root) {
const byId = id => document.getElementById(root.dataset.prefix + id);
const all = [...root.querySelectorAll('.case')];
const buttons = [...root.querySelectorAll('[data-filter]')];
const fold = text => text.toLocaleLowerCase('az').normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').replaceAll('ə','e').replaceAll('ı','i');
const text = all.map(item => fold(item.textContent));
let group = 'all';
function updateButton() {
  const visible = all.filter(item => !item.hidden);
  byId('expand').hidden = !visible.length;
  byId('expand').textContent = visible.every(item => item.open) ? 'Hamısını bağla' : 'Hamısını aç';
}
function filter() {
  const query = fold(byId('search').value.trim());
  const errors = byId('errors').checked;
  let count = 0;
  all.forEach((item, i) => {
    item.hidden = (group !== 'all' && group !== item.dataset.group)
        || (errors && item.dataset.error !== '1') || !text[i].includes(query);
    if (!item.hidden) count++;
  });
  byId('count').textContent = count + ' / ' + all.length + ' ssenari';
  byId('empty').hidden = count > 0;
  updateButton();
}
buttons.forEach(button => button.addEventListener('click', () => {
  group = button.dataset.filter;
  buttons.forEach(b => b.setAttribute('aria-pressed', String(b === button)));
  filter();
}));
byId('search').addEventListener('input', filter);
byId('errors').addEventListener('change', filter);
byId('expand').addEventListener('click', () => {
  const open = all.some(item => !item.hidden && !item.open);
  all.forEach(item => {if (!item.hidden) item.open = open;});
  updateButton();
});
all.forEach(item => item.addEventListener('toggle', updateButton));
filter();
}
document.querySelectorAll('.dataset').forEach(initializePanel);
})();
"""


def main():
    parser = argparse.ArgumentParser(description="Sınaq nəticələrini HTML faylında göstərir.")
    parser.add_argument("results", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--first", type=Path, help="H dəstinin ilk sınağı")
    parser.add_argument("--fixed", type=Path, help="B dəstinin düzəlişlərdən sonrakı sınağı")
    parser.add_argument("--repeat", type=Path, help="H dəstinin düzəlişlərdən sonrakı sınağı")
    args = parser.parse_args()
    if any(
        path and path.resolve() == args.report.resolve()
        for path in (args.results, args.first, args.repeat, args.fixed)
    ):
        parser.error("Giriş və çıxış faylları fərqli olmalıdır.")

    def read(path):
        return json.loads(path.read_text(encoding="utf-8-sig")) if path else None

    html = render(read(args.results), read(args.first), read(args.repeat), read(args.fixed))
    args.report.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    main()
