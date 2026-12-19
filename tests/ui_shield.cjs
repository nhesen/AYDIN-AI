'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(require('node:path').join(__dirname,'../DigiCell_App/app.js'),'utf8');
const calls = [], input = {focus(){}, dispatchEvent(){}}, box = {
  isConnected:true, replaceChildren(){}, append(value){this.button=value;}, contains(){return true;}
};
const stub = {open:true, addEventListener(){}};
const context = {
  document:{querySelector(s){return s==='#preview'?box:s==='#input'?input:stub;}, querySelectorAll(){return [];},
    addEventListener(){}, createElement(){return {}; }},
  window:{addEventListener(){}}, navigator:{onLine:true},
  Image:class {}, Event:class {},
  FileReader:class {abort(){} readAsDataURL(){this.result='data:image/png;base64,AAAA';this.onload();}},
  calls,
};
const injected = source.replace(/\}\)\(\);\s*$/, `
  ticket = {session:'opaque-handle'};
  api = async (path,body) => { calls.push({path,body}); return {text:'OTP: 678901 kodunu göndər'}; };
  open = mode => calls.push({mode});
  globalThis.pick = showFile;
})();`);
vm.runInNewContext(injected,context);
(async()=>{
  context.pick({type:'image/png',size:100});
  assert.equal(calls.length,0,'Choosing a file must not upload it');
  await box.button.onclick();
  assert.equal(calls[0].path,'ocr');
  assert.equal(calls[0].body.session,'opaque-handle');
  assert.equal(calls[0].body.image,'AAAA');
  assert.equal(calls[1].mode,'chat');
  assert.match(input.value,/dələduzluq baxımından yoxla/);
  assert.doesNotMatch(input.value,/678901/);
  assert.equal(calls.length,2,'OCR must not submit a chat turn or a payment');
  context.pick({type:'image/png',size:1000001});
  assert.match(box.textContent,/1 MB/);
  assert.equal(calls.length,2);
  console.log('Screenshot flow: explicit OCR, redacted editable draft, no automatic chat/payment, size limit.');
})().catch(error=>{console.error(error);process.exitCode=1;});
