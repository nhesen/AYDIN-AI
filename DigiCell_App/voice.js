/* OpenAI dictation is an editable draft, never a chat submission or payment. */
(() => {
  'use strict';
  const RATE = 16000, PART = RATE * 60;
  function encodePCM(samples) {
    const bytes = new ArrayBuffer(44 + samples.length * 2), view = new DataView(bytes);
    const label = (offset, value) => [...value].forEach((c,i) => view.setUint8(offset+i,c.charCodeAt(0)));
    label(0,'RIFF'); view.setUint32(4,bytes.byteLength-8,true); label(8,'WAVE');
    label(12,'fmt '); view.setUint32(16,16,true); view.setUint16(20,1,true); view.setUint16(22,1,true);
    view.setUint32(24,RATE,true); view.setUint32(28,RATE*2,true); view.setUint16(32,2,true);
    view.setUint16(34,16,true); label(36,'data'); view.setUint32(40,samples.length*2,true);
    samples.forEach((sample,i) => {
      const s = Number.isFinite(sample) ? Math.max(-1,Math.min(1,sample)) : 0;
      view.setInt16(44+i*2,Math.round(s*(s<0?32768:32767)),true);
    });
    return bytes;
  }
  async function wav(file) {
    const Offline = window.OfflineAudioContext || window.webkitOfflineAudioContext;
    if (!Offline) throw new Error('Bu brauzer səsi emal etmir. Brauzeri yeniləyin və ya mətni yazın.');
    const decoder = new Offline(1,1,RATE);
    let decoded;
    try { decoded=await decoder.decodeAudioData(await file.arrayBuffer()); }
    catch { throw new Error('Səs oxunmadı. MP3, M4A və ya WAV faylı seçin.'); }
    if (decoded.duration < .3)throw new Error('Ən az 0,3 saniyəlik səs yazısı seçin.');
    const renderer = new Offline(1,Math.ceil(decoded.duration*RATE),RATE);
    const source = renderer.createBufferSource();
    source.buffer = decoded; source.connect(renderer.destination); source.start();
    const result = await renderer.startRendering();
    return result.getChannelData(0);
  }
  // Prefer a quiet boundary in the final five seconds, with no dropped samples.
  function partEnd(samples,start) {
    if(samples.length-start<=PART)return samples.length;
    let end=start+PART, best=Infinity;
    const width=RATE/50;
    for(let i=end-RATE*5;i<=start+PART;i+=width) {
      let energy=0;
      for(let j=i-width;j<i;j++)energy+=samples[j]*samples[j];
      if(energy<=best && samples.length-i>=RATE*.3){best=energy;end=i;}
    }
    return end;
  }
  function audioPart(samples) {
    let lo=1,hi=-1;
    for(const sample of samples) {
      lo=Math.min(lo,sample);hi=Math.max(hi,sample);
      if(hi-lo>=8/32768)break;
    }
    if(hi-lo<8/32768)return null;
    const bytes = new Uint8Array(encodePCM(samples));
    let data = '';
    for (let i=0;i<bytes.length;i+=8192) data += String.fromCharCode(...bytes.subarray(i,i+8192));
    return btoa(data);
  }
  function open({root, session, valid, onDraft}) {
    root.insertAdjacentHTML('beforeend',
      '<div class="digicell-voice-panel"><p>Azərbaycan dilində danış. Səs yalnız “Mətnə çevir” düyməsi ilə OpenAI-yə göndərilir. Şəxsi kod və parol demə.</p>' +
      '<p>Uzun yazılar hissə-hissə emal olunur. Məbləğləri, paket adını və “istəmirəm” kimi sözləri göndərməzdən əvvəl yoxla.</p>' +
      '<div class="stack"><button type="button" class="solid" data-voice="record">Səs yaz</button>' +
      '<label class="solid">Audio faylı seç<input class="sr-only" type="file" id="digicell-audio" accept="audio/*,.m4a,.mp3,.wav,.ogg,.webm"></label></div>' +
      '<p id="dictation" role="status" aria-live="polite">Mikrofon və ya audio faylı ilə başla.</p>' +
      '<audio id="voice-preview" controls hidden></audio>' +
      '<button type="button" class="solid" data-voice="transcribe" hidden>Mətnə çevir</button>' +
      '<div id="voice-review" hidden><label for="voice-text">Tanınan mətn — yoxla və düzəlt</label>' +
      '<textarea id="voice-text" rows="4"></textarea>' +
      '<button type="button" class="solid" data-voice="add">Çata əlavə et</button></div></div>');
    const $ = s => root.querySelector(s);
    const status = $('#dictation'), record = $('[data-voice=record]'), convert = $('[data-voice=transcribe]');
    const input = $('#digicell-audio'), preview = $('#voice-preview'), review = $('#voice-review');
    const listeners = new AbortController();
    let offset=0, parts=[];
    let alive=true, stream=null, recorder=null, blob=null, url=null, timer=null, request=null, busy=false, revision=0;
    const current = () => alive && root.open && valid(session);
    const tracksOff = () => { stream?.getTracks().forEach(track=>track.stop()); stream=null; };
    const locked = state => {
      busy=state; input.disabled=state; record.disabled=state; convert.disabled=state;
    };
    const clearPreview = () => {
      preview.pause(); preview.removeAttribute('src'); preview.load(); preview.hidden=true;
      if (url) URL.revokeObjectURL(url);
      url=null; blob=null;offset=0;parts=[]; convert.hidden=true; review.hidden=true; $('#voice-text').value='';
    };
    async function select(file) {
      const mine=++revision;
      clearPreview();
      if (!file || !current()) return;
      if (!file.size) {status.textContent='Audio faylı boşdur.';return;}
      locked(true); status.textContent='Səs hazırlanır…';
      url=URL.createObjectURL(file); preview.src=url;
      try {
        await new Promise((resolve,reject)=>{
          const finish = action => {clearTimeout(wait); preview.onloadedmetadata=null;preview.onerror=null;action();};
          const wait=setTimeout(()=>finish(()=>reject(new Error())),5000);
          preview.onloadedmetadata=()=>finish(resolve);
          preview.onerror=()=>finish(()=>reject(new Error()));
          preview.load();
        });
        if (!current() || mine!==revision) return;
        if(Number.isFinite(preview.duration) && preview.duration<.3)
          throw new Error('Ən az 0,3 saniyəlik səs yazısı seçin.');
        blob=file; preview.hidden=false; convert.hidden=false;
        status.textContent='Səs hazırdır. Dinləyə və sonra mətnə çevirə bilərsən.';
      } catch(error) {
        if (current() && mine===revision) { clearPreview();status.textContent=error.message || 'Audio oxunmadı. MP3, M4A və ya WAV faylı seçin.'; }
      } finally { if(current() && mine===revision) locked(false); }
    }
    async function capture() {
      if (recorder) {
        record.disabled=true; clearInterval(timer); timer=null;
        recorder.stop(); tracksOff(); return;
      }
      if (busy || !current()) return;
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
        status.textContent='Mikrofon üçün HTTPS və ya localhost, həmçinin müasir brauzer lazımdır. Audio faylı seçə bilərsən.';return;
      }
      locked(true);clearPreview();status.textContent='Mikrofon icazəsi gözlənilir…';
      try {
        const acquired=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true}});
        if (!current()) {acquired.getTracks().forEach(track=>track.stop());return;}
        stream=acquired;
        const mime=['audio/webm;codecs=opus','audio/mp4','audio/webm'].find(type=>MediaRecorder.isTypeSupported(type));
        recorder=new MediaRecorder(stream,mime?{mimeType:mime}:{});
        const recording=recorder, chunks=[];
        recording.ondataavailable=event=>{if(event.data.size)chunks.push(event.data);};
        recording.onerror=()=>{recording.onstop=null;recording.ondataavailable=null;if(current()) status.textContent='Yazı alınmadı. Audio faylı seç və ya yenidən yoxla.';tracksOff();clearInterval(timer);recorder=null;if(current()){locked(false);record.textContent='Səs yaz';} };
        recording.onstop=()=>{
          const type=recording.mimeType; recorder=null;tracksOff();clearInterval(timer);timer=null;
          if(!current())return;
          record.textContent='Səs yaz';locked(false);
          void select(new Blob(chunks,{type}));
        };
        recording.start(1000);
        record.disabled=false;record.textContent='Yazını bitir';
        const started=Date.now();
        status.textContent='Yazılır · 0 saniyə';
        timer=setInterval(()=>{
          if(!current())return;
          const seconds=Math.floor((Date.now()-started)/1000);
          status.textContent='Yazılır · '+seconds+' saniyə';
        },250);
      } catch(error) {
        tracksOff();recorder=null;
        if(current()){locked(false);record.textContent='Səs yaz';status.textContent=error.name==='NotAllowedError'
          ? 'Mikrofon icazəsi verilmədi. Brauzerdə icazəni aç və ya audio faylı seç.'
          : 'Mikrofon açılmadı. İcazəni yoxla və ya audio faylı seç.';}
      }
    }
    async function transcribe() {
      if(busy || !blob || !current())return;
      locked(true);review.hidden=true;status.textContent='Azərbaycan dilində mətnə çevrilir…';
      const mine=revision, controller=new AbortController(); request=controller;
      let timeout;
      try {
        const samples=await wav(blob);
        while(offset<samples.length) {
          if(!current() || mine!==revision || controller.signal.aborted)return;
          const end=partEnd(samples,offset);
          const audio=audioPart(samples.subarray(offset,end));
          if(!audio){offset=end;continue;}
          status.textContent='Mətnə çevrilir · '+Math.floor(offset/samples.length*100)+'%';
          timeout=setTimeout(()=>controller.abort(),35000);
          const client_id=Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');
          const response=await fetch('/ui/transcribe',{method:'POST',cache:'no-store',credentials:'same-origin',redirect:'error',
            headers:{'Content-Type':'application/json'},body:JSON.stringify({session,client_id,audio}),signal:controller.signal});
          const result=await response.json().catch(()=>null);
          if(!result)throw new Error('Serverdən cavab alınmadı. Səs yazısı hazırdır, yenidən cəhd edə bilərsən.');
          if(!current() || mine!==revision)return;
          if(response.status===429)throw new Error('Səs xidməti məşğuldur. Bir qədər sonra yenidən cəhd et.');
          if(!response.ok)throw new Error(typeof result.detail==='string'?result.detail:'Səs çevrilmədi.');
          if(typeof result.text!=='string'||!result.text.trim()||result.text.length>4096)throw new Error('Danışıq tanınmadı.');
          clearTimeout(timeout);
          parts.push(result.text.trim());
          offset=end;
        }
        if(!parts.length)throw new Error('Səs eşidilmir. Mikrofona yaxın danışıb yenidən yazın.');
        $('#voice-text').value=parts.join(' ');review.hidden=false;convert.hidden=true;
        status.textContent='Mətni yoxla. Çata əlavə edilməsi mesajı göndərmir.';$('#voice-text').focus();
      } catch(error) {
        if(current() && mine===revision) {
          if(controller.signal.aborted)status.textContent='Vaxt bitdi. Mətni yaz və ya yenidən yoxla.';
          else if(error instanceof TypeError)status.textContent='Bağlantı kəsildi. Səs yazısı hazırdır. İnterneti yoxlayıb yenidən cəhd et.';
          else status.textContent=error.message||'Səs çevrilmədi.';
        }
      } finally {
        clearTimeout(timeout);if(request===controller)request=null;
        if(current() && mine===revision)locked(false);
      }
    }
    root.addEventListener('click',event=>{
      const action=event.target.closest('[data-voice]')?.dataset.voice;
      if(action==='record')void capture();
      if(action==='transcribe')void transcribe();
      if(action==='add' && !busy && current() && !review.hidden){
        const text=$('#voice-text').value.trim(); if(text.length>4096){
          status.textContent='Mətn hazırdır. Çata əlavə etmək üçün 4096 simvola qədər qısalt və ya hissə-hissə köçür.';
          return;
        }
        if(text)onDraft(text);
        else {status.textContent='Əlavə etmək üçün əvvəlcə mətni yaz.';$('#voice-text').focus();}
      }
    },{signal:listeners.signal});
    input.addEventListener('change',()=>{if(!busy)void select(input.files[0]);input.value='';},{signal:listeners.signal});
    return {stop(){
      alive=false;revision++;listeners.abort();request?.abort();clearInterval(timer);
      if(recorder){recorder.onstop=null;recorder.ondataavailable=null;recorder.onerror=null;if(recorder.state!=='inactive')recorder.stop();}
      recorder=null;tracksOff();clearPreview();
    }};
  }
  window.DigiCellVoice = {open,encodePCM};
})();

