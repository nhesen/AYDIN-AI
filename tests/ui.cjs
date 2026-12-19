'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '../NEBZ_App');
const read = file => fs.readFileSync(path.join(root, file), 'utf8');
const html = read('index.html');
assert.match(html, /<title>NƏBZ App/);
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
  if (file === './') continue;
  assert.ok(fs.statSync(path.join(root, file)).size, file);
  if (file.endsWith('.js')) new vm.Script(read(file), {filename: file});
}
console.log('NƏBZ assets, cache and scripts OK');
