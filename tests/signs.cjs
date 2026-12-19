'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const core=require('../DigiCell_App/sign-core.js');
const root=path.join(__dirname,'../DigiCell_App');
const data=core.validate(JSON.parse(fs.readFileSync(path.join(root,'assets/signs/azsl.json'),'utf8')));
assert.equal(data.language,'azsl');
assert.equal(data.linguistic_review,'pending');
assert.equal(data.words.length,72);
assert.equal(new Set(core.alphabet).size,32);
assert.deepEqual(new Set(Object.keys(data.letters.letters)),new Set(core.alphabet));
for(const word of data.words) {
  assert.match(word.source,/^AzSLD.*CC BY 4\.0/);
  assert.ok(word.sentence && word.video);
  const p=core.plan(word.text,data);
  assert.equal(p.steps.length,1);
  assert.equal(p.steps[0].kind,'word');
  for(const f of word.frames)assert.ok(f.b.length===9);
  assert.equal(core.frame(p.steps[0],0).b,word.frames[0].b);
  assert.equal(core.frame(p.steps[0],.999).b,word.frames.at(-1).b);
}
for(const letter of core.alphabet) {
  const p=core.plan(letter,data);
  assert.equal(p.steps[0].kind,'letter');
  assert.ok(core.frame(p.steps[0],0).R.length===21);
  assert.equal(core.frame(p.steps[0],.999).R,data.letters.letters[letter].world.at(-1));
}
const p=core.plan('BƏLİ, İNTERNET',data);
assert.equal(p.words,2);
assert.deepEqual(p.steps.filter(s=>s.kind==='word').map(s=>s.record.text),['bəli','internet']);
assert.deepEqual(core.plan('I İ',data).steps.map(s=>s.label),['ı','i']);
for(const text of [
  'Ödəniş edilmədi. Paketi almayın.',
  'Büdcəm ,30 AZN-dir, 30 AZN deyil.',
  '12,30 AZN; 012 AZN; 0,30 AZN; 12.30; −4 AZN.',
  'Balansınız ••• AZN-dir. Telefon 0501234567.',
  '<img src=x onerror=alert(1)>',
]) {
  const planned=core.plan(text,data);
  assert.equal(planned.text,text);
  const tokens=text.match(/[\p{L}\p{M}]+|\d+(?:[.,]\d+)*|[^\s]/gu);
  const reconstructed=planned.steps.filter(s=>s.kind!=='letter'||s.position===1).map(s=>s.token);
  assert.deepEqual(reconstructed,tokens,'No word, negation, number or punctuation may be dropped');
}
for(const value of ['12,30','12.30','012','0,30','999999']) {
  const s=core.plan(value,data).steps;
  assert.equal(s.length,1);assert.equal(s[0].kind,'text');assert.equal(s[0].token,value);
}
assert.equal(core.plan('ödənişəm',data).words,0,'No guessed/mistaken inflection');
assert.equal(core.plan('',data).steps.length,0);
const fast=core.compact(core.plan('Mobil balansınız 6,00 AZN deyil.',data));
assert.deepEqual(fast.steps.map(s=>s.token),['Mobil','balansınız','6,00','AZN','deyil','.']);
assert.deepEqual(fast.steps.map(s=>s.kind),['word','caption','text','caption','word','text']);
for(const token of ['mobil','ə']) {
  const step=core.plan(token,data).steps[0];
  for(const position of [-0.005,NaN,Infinity])assert.deepEqual(core.frame(step,position),core.frame(step,0));
}
assert.throws(()=>core.plan('a'.repeat(6001),data),/uzundur/);
for(const corrupt of [
  d=>d.language='asl',
  d=>d.provenance.license='unknown',
  d=>d.words[0].source='unverified generated pose',
  d=>d.words[0].frames[0].b[0][0]=NaN,
  d=>d.words[0].fps=0,
  d=>delete d.letters.letters['ə'],
]) {
  const clone=structuredClone(data);corrupt(clone);assert.throws(()=>core.validate(clone));
}
const widget=fs.readFileSync(path.join(root,'signs.js'),'utf8');
assert.doesNotMatch(widget,/localStorage|sessionStorage|console\.|\/chat|\/ui\/message|\/activate|SpeechRecognition|https?:\/\//);
assert.match(widget,/textContent=step\.token/);
assert.match(widget,/credentials:'omit'/);
assert.match(widget,/version!==generation/);
assert.match(widget,/cancelAnimationFrame/);
assert.match(widget,/visibilitychange/);
const app=fs.readFileSync(path.join(root,'app.js'),'utf8');
assert.match(app,/DigiCellSigns\?\.open\(displayText\(message\.reply\)\)/);
assert.match(app,/privateBalance = !privateBalance;\s*window\.DigiCellSigns\?\.clear\(\)/);
const sw=fs.readFileSync(path.join(root,'sw.js'),'utf8');
assert.match(sw,/onDemand=\['assets\/signs\/azsl\.json'/);
assert.match(sw,/cache\.addAll\(files\.map/);
console.log('AzSL: 72 source-attributed words, 32 letters, exact amounts/negations, invalid-data rejection, local-only privacy and lazy cache: passed');

