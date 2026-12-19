/* The signal is a small family of cubic splines. Each strand is projected
   into the same plane as the floating assistant. */
(()=>{
 const canvas=document.querySelector('#sky'), ctx=canvas.getContext('2d'), hero=document.querySelector('.portrait'), bloom=document.querySelector('.bloom');
 const motion=matchMedia('(prefers-reduced-motion: reduce)');
 function paint(){
  if(document.body.dataset.view!=='home')return;
  const rect=hero.getBoundingClientRect(),w=canvas.clientWidth,h=canvas.clientHeight,d=Math.min(2,window.devicePixelRatio||1.0);
  if(!w||!rect.width)return;
  canvas.width=w*d; canvas.height=h*d;ctx.scale(d,d);
  let middle=rect.top+rect.height*.58-canvas.getBoundingClientRect().top;
  bloom.style.top=middle+'px';
  const a=Math.min(285,Math.max(106,w*.17),h*.32), narrow=w<620;
  let seed=23;const rand=()=>((seed=seed*16807%2147483647)/2147483647);
  const glow=(x,y,r,color)=>{const g=ctx.createRadialGradient(x,y,0,x,y,r);g.addColorStop(0,color);g.addColorStop(1,'transparent');ctx.fillStyle=g;ctx.fillRect(x-r,y-r,2*r,2*r)};
  ctx.globalCompositeOperation='lighter';
  const grad=ctx.createLinearGradient(0,0,w,0);
  ['#5824e5','#974bff','#8236f4','#6931e2','#ad50ff','#c958fa','#6628da'].forEach((c,i)=>grad.addColorStop(i/6,c));
  function trace(k,layer){
   const p=new Path2D(), t=k-.5;
   const start=layer?-.22:.17;
   p.moveTo(-.05,start+t*.36);
   if(!layer){
    p.bezierCurveTo(.04,-.53+t*.72,.123,-.51+.74*t,.254,-.053+.36*t);
    p.bezierCurveTo(.36,.31-.12*t,.411,.03-.08*t,.495,.055+.07*t);
    p.bezierCurveTo(.69,.08+.13*t,.72,-.455-.43*t,.839,-.297-.48*t);
    p.bezierCurveTo(.945,-.16-.63*t,.978,.10+.24*t,1.07,.02+.62*t);
   }else{
    p.bezierCurveTo(.05,.26-.43*t,.124,.28-.53*t,.244,.066-.25*t);
    p.bezierCurveTo(.344,-.15+.24*t,.44,.13+.06*t,.52,.063+.086*t);
    p.bezierCurveTo(.70,-.08-.06*t,.765,.416+.37*t,.916,-.084+.32*t);
    p.bezierCurveTo(.974,-.24+.30*t,1.01,-.61+.51*t,1.08,-.61+.75*t);
   }
   const curve=new Path2D();curve.addPath(p,new DOMMatrix([w,0,0,a,0,middle]));return curve;
  }
  ctx.strokeStyle=grad;
  for(let j=0;j<2;j++){
    let n=narrow?30:66;
    for(let i=0;i<=n;i++){
     const t=i/n,peak=Math.pow((Math.cos((t-.28)*Math.PI*2)+1)*.5,4);
     ctx.globalAlpha=(j?.42:1)*(.055+.15*peak+.06*t)*(narrow?.86:1);
     ctx.lineWidth=.6+(i%11===0?.45:0);
     if(j&&i%3===1)ctx.setLineDash([1,4]);
     ctx.stroke(trace(t,j));ctx.setLineDash([]);
    }
    for(const [size,alpha] of [[66,.035],[34,.055],[16,.085],[7,.16],[2,.23],[.7,.53]]){
     ctx.lineWidth=size*(narrow?.7:1);ctx.globalAlpha=alpha*(j?.46:.83);
     ctx.stroke(trace(j?.61:.245,j));
    }
  }
  ctx.globalAlpha=1;
  for(let i=0;i<w*(narrow?.37:.39);i++){
    const x=rand()*w;
    const u=x/w;
    const y=middle+(rand()+rand()+rand()-1.5)*a*1.12-a*.18;
    if(y<88||y>middle+a*.82||Math.abs(u-.5)<.055)continue;
    const intensity=rand()**3;
    const r=rand()*1.02+.14;
    ctx.globalAlpha=intensity*.84;
    if(intensity>.6)glow(x,y,r*5,'#ab69ff');
    ctx.fillStyle=i%4?'#bf8aff':'#dac8ff';ctx.beginPath();ctx.arc(x,y,r,0,2*Math.PI);ctx.fill();
  }
  ctx.globalAlpha=1;
 }
 let id;const resize=()=>{cancelAnimationFrame(id);id=requestAnimationFrame(paint)};
 new ResizeObserver(resize).observe(hero);window.addEventListener('resize',resize);document.fonts.ready.then(resize);paint();
 const character=hero.querySelector('img');
 document.addEventListener('pointermove',ev=>{
  if(motion.matches||document.body.dataset.view!=='home'||ev.pointerType!=='mouse')return;
  let x=ev.clientX/innerWidth-.5, y=ev.clientY/innerHeight-.5;
  character.style.transform='translate('+x*12+'px,'+y*7+'px) rotate('+x*7+'deg)';
 });
})();
