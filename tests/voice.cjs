'use strict';
// Pure PCM encoder checks. No browser, network, API key or paid requests.
const assert=require('node:assert/strict'), fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const window={};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../DigiCell_App/voice.js'),'utf8'),{window,ArrayBuffer,DataView,Math,Number});
const data=Buffer.from(window.DigiCellVoice.encodePCM(new Float32Array([-2,-1,-.5,0,.5,1,2,NaN])));
assert.equal(data.toString('ascii',0,4),'RIFF');
assert.equal(data.toString('ascii',8,12),'WAVE');
assert.equal(data.readUInt32LE(4),data.length-8);
assert.equal(data.readUInt16LE(20),1);
assert.equal(data.readUInt16LE(22),1);
assert.equal(data.readUInt32LE(24),16000);
assert.equal(data.readUInt32LE(28),32000);
assert.equal(data.readUInt16LE(34),16);
assert.equal(data.readUInt32LE(40),16);
assert.deepEqual(Array.from({length:8},(_,i)=>data.readInt16LE(44+i*2)),[-32768,-32768,-16384,0,16384,32767,32767,0]);
console.log('Voice PCM format, clipping and non-finite input: 10 assertions passed');

