'use strict';
// Run against an offline local practice server. Microphone audio is generated
// in-browser, and every transcription request is intercepted before the server.
const assert=require('node:assert/strict');
const {chromium}=require('playwright');
const {assertUnpaid}=require('./ui_recovery.cjs');
const origin='http://127.0.0.1:'+Number(process.env.UI_PORT||8080);
(async()=>{
  assertUnpaid(await (await fetch(origin+'/health')).json());
  const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_BIN||undefined});
  try {
    const ctx=await browser.newContext({viewport:{width:390,height:844},serviceWorkers:'block'});
    await ctx.addInitScript(()=>{
      navigator.mediaDevices.getUserMedia=async()=>{
        const source=new AudioContext();
        const oscillator=source.createOscillator(), destination=source.createMediaStreamDestination();
        oscillator.connect(destination);oscillator.start();await source.resume();
        window.generatedVoice=destination.stream;
        window.voiceAudioContext=source;
        return destination.stream;
      };
    });
    let calls=0, messages=0;
    await ctx.route('**/ui/transcribe',async route=>{
      calls++;
      const body=route.request().postDataJSON(),wav=Buffer.from(body.audio,'base64');
      assert.deepEqual(Object.keys(body).sort(),['audio','client_id','session']);
      assert.equal(wav.toString('ascii',0,4),'RIFF');
      assert.equal(wav.readUInt32LE(24),16000);
      assert.equal(wav.readUInt16LE(22),1);
      assert.equal(wav.readUInt16LE(34),16);
      assert.ok(wav.length>9644 && wav.length<=1920044);
      await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({text:'Bəli, təsdiq edirəm.'})});
    });
    const page=await ctx.newPage();
    page.on('request',req=>{if(req.url().endsWith('/ui/message'))messages++;});
    await page.goto(origin+'/static/index.html');
    await page.locator('#home').waitFor();
    await page.route('**/ui/transcribe',route=>route.abort('internetdisconnected'),{times:1});
    await page.getByRole('button',{name:'Danış',exact:true}).click();
    const record=page.getByRole('button',{name:'Səs yaz',exact:true});
    await page.evaluate(()=>{
      window.allowMic=navigator.mediaDevices.getUserMedia;
      navigator.mediaDevices.getUserMedia=async()=>{throw new DOMException('Denied','NotAllowedError');};
    });
    await record.click();
    await page.getByText(/Mikrofon icazəsi verilmədi/).waitFor();
    await page.evaluate(()=>{navigator.mediaDevices.getUserMedia=window.allowMic;});
    const silent=await page.evaluate(()=>Array.from(new Uint8Array(window.DigiCellVoice.encodePCM(new Float32Array(16000)))));
    await page.locator('#digicell-audio').setInputFiles({name:'silent.wav',mimeType:'audio/wav',buffer:Buffer.from(silent)});
    await page.getByRole('button',{name:'Mətnə çevir',exact:true}).click();
    await page.getByText(/Səs eşidilmir/).waitFor();
    assert.equal(calls,0);
    await record.click();
    await page.getByText('Yazılır · 1 saniyə',{exact:true}).waitFor();
    await page.getByRole('button',{name:'Yazını bitir',exact:true}).click();
    await page.getByRole('button',{name:'Mətnə çevir',exact:true}).waitFor();
    assert.equal(calls,0);
    assert.equal(await page.evaluate(()=>window.generatedVoice.getTracks().every(t=>t.readyState==='ended')),true);
    await page.getByRole('button',{name:'Mətnə çevir',exact:true}).click();
    await page.getByText(/Bağlantı kəsildi/).waitFor();
    assert.equal(messages,0);
    await page.getByRole('button',{name:'Mətnə çevir',exact:true}).click();
    await page.locator('#voice-review').waitFor();
    assert.equal(calls,1);
    assert.equal(messages,0);
    assert.equal(await page.locator('#input').inputValue(),'');
    // User correction must be retained verbatim; neither transcript confirms.
    await page.locator('#voice-text').fill('Xeyr, paketi alma. Balansımda 3 manat saxla.');
    await page.getByRole('button',{name:'Çata əlavə et',exact:true}).click();
    assert.equal(await page.locator('#input').inputValue(),'Xeyr, paketi alma. Balansımda 3 manat saxla.');
    assert.equal(messages,0);
    const persisted=await page.evaluate(()=>JSON.stringify({...sessionStorage,...localStorage}));
    assert.ok(!persisted.includes('paketi alma'));
    assert.ok(!persisted.includes('təsdiq edirəm'));
    await page.evaluate(()=>window.voiceAudioContext.close());
    // 62 seconds of stereo PCM exceeds both former limits (8 MiB and 60 s).
    // Start a fresh session so the reload cannot send an account recovery turn.
    await page.evaluate(()=>sessionStorage.clear());
    await page.reload();
    await page.locator('#home').waitFor();
    await page.getByRole('button',{name:'Danış',exact:true}).click();
    const size=62*48000*4,wave=Buffer.alloc(size+44);
    wave.write('RIFF');wave.writeUInt32LE(size+36,4);wave.write('WAVEfmt ',8);
    wave.writeUInt32LE(16,16);wave.writeUInt16LE(1,20);wave.writeUInt16LE(2,22);
    wave.writeUInt32LE(48000,24);wave.writeUInt32LE(192000,28);
    wave.writeUInt16LE(4,32);wave.writeUInt16LE(16,34);wave.write('data',36);wave.writeUInt32LE(size,40);
    for(let i=44;i<wave.length;i+=2)wave.writeInt16LE(i%256<128?900:-900,i);
    const lengths=[];
    await page.route('**/ui/transcribe',async route=>{
      const wav=Buffer.from(route.request().postDataJSON().audio,'base64');
      lengths.push((wav.length-44)/2);
      if(lengths.length===2)return route.abort('internetdisconnected');
      await route.fulfill({json:{text:lengths.length===1?'Birinci hissə.':'İkinci hissə.'}});
    });
    await page.locator('#digicell-audio').setInputFiles({name:'long.wav',mimeType:'audio/wav',buffer:wave});
    const convert=page.getByRole('button',{name:'Mətnə çevir',exact:true});
    await convert.click();
    await page.getByText(/Bağlantı kəsildi/).waitFor();
    await convert.click();
    await page.locator('#voice-review').waitFor();
    assert.equal(await page.locator('#voice-text').inputValue(),'Birinci hissə. İkinci hissə.');
    assert.equal(lengths.length,3);
    assert.equal(lengths[1],lengths[2]);
    assert.ok(lengths.every(n=>n<=60*16000));
    assert.equal(lengths[0]+lengths[1],62*16000);
    assert.equal(messages,0);
    await ctx.close();
    console.log('Voice recording, track cleanup, WAV upload, explicit transcription, corrected draft and no payment: passed');
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});

