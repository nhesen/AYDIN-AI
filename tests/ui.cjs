'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..', 'DigiCell_App');
const read = file => fs.readFileSync(path.join(root, file), 'utf8');
const html = read('index.html');
assert.match(html, /<title>DigiCell App/);
assert.match(html, /class="theme-toggle"/);
assert.match(html, /id="motion-control"/);
const manifest = JSON.parse(read('manifest.webmanifest'));
const assets = new Set([...html.matchAll(/(?:src|href)="([^"#]+)"/g)].map(m => m[1]));
for (const icon of manifest.icons) assets.add(icon.src);
for (const css of ['style.css', 'motion.css', 'theme.css', 'app.css']) {
  for (const match of read(css).matchAll(/url\(['"]?(assets\/[^'")]+)/g)) assets.add(match[1]);
}
const cached = JSON.parse(read('sw.js').match(/const files\s*=\s*(\[[^;]+\])/)[1].replaceAll("'", '"'));
for (const file of assets) assert.ok(cached.includes(file), 'Missing cache entry: ' + file);
for (const file of cached) {
  assert.ok(fs.statSync(path.join(root, file)).size, file);
  if (file.endsWith('.js')) new vm.Script(read(file), {filename: file});
}
new vm.Script(read('sw.js'), {filename:'sw.js'});
const app = read('app.js');
assert.doesNotMatch(app, /account_token|OPENAI_API_KEY|localStorage|indexedDB|console\./);
assert.doesNotMatch(html + app, /Salam, Farid|videoaz\.online xidmətinin gündəlik|6,00 ₼/);
assert.match(html, /lang="az"/);
assert.ok(cached.includes('integration.css'));
assert.match(html, /class="mascot-float"/);
assert.match(html, /class="orbital-ring ring-one"/);
assert.match(read('style.css'), /@keyframes packFloat/);
assert.doesNotMatch(app, /newQuote\(|state\.mobile|state\.wallet|Demo cavabı/);
assert.ok(!fs.existsSync(path.resolve(root, '..', 'static', 'index.html')));
const ids = [...html.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1]);
assert.equal(new Set(ids).size, ids.length);
for (const m of html.matchAll(/href="#(i-[^"]+)"/g)) assert.ok(ids.includes(m[1]));
for (const name of ['config','start','message']) assert.ok(app.includes("api('" + name + "'"));
assert.ok(html.indexOf('optimizer.js') < html.indexOf('app.js'));
assert.ok(cached.includes('optimizer.js'));
assert.ok(cached.every(file => !file.startsWith('/') && !file.includes('..')));
assert.equal(new Set(cached).size, cached.length);
console.log('Practice UI assets, cache and scripts OK');
