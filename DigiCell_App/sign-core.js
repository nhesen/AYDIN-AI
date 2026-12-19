/* DigiCell AzSL: exact lexical lookup and labelled fingerspelling, not sentence translation. */
(function(root) {
  'use strict';
  const alphabet = 'abcçdeəfgğhxıijkqlmnoöprsştuüvyz';
  const lower = s => s.normalize('NFC').toLocaleLowerCase('az');
  const neutral = [[0,-.58,0],[.18,-.43,0],[-.18,-.43,0],[.27,-.24,0],[-.27,-.24,0],[.23,-.08,0],[-.23,-.08,0],[.12,0,0],[-.12,0,0]];
  const points = (v,n) => Array.isArray(v) && v.length===n && v.every(p=>Array.isArray(p)&&p.length===3&&p.every(x=>Number.isFinite(x)&&Math.abs(x)<5));
  function validate(data) {
    if (data?.version!==1 || data.language!=='azsl' || data.provenance?.license!=='CC-BY-4.0' ||
        !Array.isArray(data.words) || data.words.length>250 || !data.letters?.letters) throw Error('İşarə bazası uyğun deyil.');
    const seen = new Set();
    for (const w of data.words) {
      if (typeof w.text!=='string' || seen.has(lower(w.text)) || !w.source?.startsWith('AzSLD') ||
          !w.source.includes('CC BY 4.0') || !Number.isFinite(w.fps) || w.fps<1 || w.fps>60 ||
          !Array.isArray(w.frames) || !w.frames.length || w.frames.length>300) throw Error('Söz mənbəyi uyğun deyil.');
      seen.add(lower(w.text));
      for (const f of w.frames) {
        if (!points(f.b,9) || ['L','R'].some(h=>f[h]!==null && !points(f[h]?.w,21))) throw Error('Hərəkət məlumatı uyğun deyil.');
      }
    }
    for (const letter of alphabet) {
      const item=data.letters.letters[letter];
      if (!item || !['static','dynamic'].includes(item.type) || !Array.isArray(item.world) ||
          !item.world.length || item.world.length>120 || !item.world.every(x=>points(x,21))) throw Error('Əlifba məlumatı uyğun deyil.');
    }
    return data;
  }
  function plan(text, data) {
    if (typeof text!=='string' || !text.trim()) return {text:'',steps:[],words:0,letters:0,unavailable:0};
    if (text.length>6000) throw Error('Mətn uzundur. Daha qısa cavabı seçin.');
    const words=new Map(data.words.map(w=>[lower(w.text),w]));
    const result={text,steps:[],words:0,letters:0,unavailable:0};
    const tokens=text.match(/[\p{L}\p{M}]+|\d+(?:[.,]\d+)*|[^\s]/gu)||[];
    for (const token of tokens) {
      const normalized=lower(token), word=words.get(normalized);
      if (word) {
        result.steps.push({kind:'word',token,label:token,record:word});
        result.words++;
      } else if (/^[\p{L}\p{M}]+$/u.test(token) && [...normalized].every(c=>data.letters.letters[c])) {
        [...normalized].forEach((letter,index)=>result.steps.push({
          kind:'letter',token,label:letter,position:index+1,length:[...normalized].length,record:data.letters.letters[letter]
        }));
        result.letters++;
      } else {
        // Decimal amounts, unsupported digits, units and punctuation are retained exactly.
        // Never split 12,30 into the signs for 12 and 30 or substitute a similar word.
        result.steps.push({kind:'text',token,label:token});
        if (/[\p{L}\p{N}]/u.test(token)) result.unavailable++;
      }
    }
    return result;
  }
  // Keep each unknown word intact in captions. Never infer a sign from a stem.
  function compact(plan) {
    const steps=[];
    for(const step of plan.steps) {
      if(step.kind==='letter' && step.length>1) {
        if(step.position===1)steps.push({kind:'caption',token:step.token});
      } else steps.push(step);
    }
    return {...plan,steps};
  }
  function frame(step, position=0) {
    position=Number.isFinite(position)?Math.max(0,Math.min(1,position)):0;
    if (step?.kind==='word') {
      const f=step.record.frames[Math.min(step.record.frames.length-1,Math.floor(position*step.record.frames.length))];
      return {b:f.b,L:f.L?.w||null,R:f.R?.w||null,face:f.f||null};
    }
    if (step?.kind==='letter') {
      const frames=step.record.world, index=Math.min(frames.length-1,Math.floor(position*frames.length));
      const b=neutral.map(p=>p.slice());b[4]=[-.29,-.24,0];b[6]=[-.18,-.36,-.1];
      return {b,L:null,R:frames[index],face:null};
    }
    return {b:neutral,L:null,R:null,face:null};
  }
  function duration(step) {
    if (step.kind==='word') return Math.max(1000,step.record.frames.length/step.record.fps*1000);
    if (step.kind==='letter') return step.record.type==='dynamic'?1400:850;
    return 900;
  }
  const api={validate,plan,compact,frame,duration,alphabet};
  if (typeof module!=='undefined' && module.exports) module.exports=api;
  if (root) root.DigiCellSignCore=api;
})(typeof window==='undefined'?null:window);

