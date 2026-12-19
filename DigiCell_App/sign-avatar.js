/* Original DigiCell mascot renderer. Positions come from the attributed AzSLD recordings. */
(function(root) {
  'use strict';
  const chains=[[0,1,2,3,4],[0,5,6,7,8],[5,9,10,11,12],[9,13,14,15,16],[13,17,18,19,20]];
  function create(canvas) {
    const ctx=canvas.getContext('2d');
    if (!ctx) throw Error('Bu brauzerdə avatar göstərilmir.');
    const W=440,H=430,S=490;
    canvas.width=W*2;canvas.height=H*2;
    const point=p=>[W/2+p[0]*S,365+p[1]*S,p[2]];
    function ellipse(x,y,rx,ry,color) {
      ctx.fillStyle=color;ctx.beginPath();ctx.ellipse(x,y,rx,ry,0,0,Math.PI*2);ctx.fill();
    }
    function line(a,b,width,color) {
      ctx.strokeStyle=color;ctx.lineWidth=width;ctx.lineCap='round';ctx.beginPath();ctx.moveTo(...a.slice(0,2));ctx.lineTo(...b.slice(0,2));ctx.stroke();
    }
    function rounded(x,y,w,h,r,fill,stroke) {
      ctx.beginPath();ctx.roundRect(x,y,w,h,r);ctx.fillStyle=fill;ctx.fill();
      if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=2;ctx.stroke();}
    }
    function hand(points,wrist) {
      const origin=points[0];
      const p=points.map(v=>point(v.map((n,k)=>n-origin[k]+wrist[k])));
      const segments=[];
      for(const chain of chains)for(let j=1;j<chain.length;j++)segments.push([p[chain[j-1]],p[chain[j]]]);
      // The far segments are painted first. Do not mirror anatomical left/right.
      segments.sort((a,b)=>(b[0][2]+b[1][2])-(a[0][2]+a[1][2]));
      ctx.beginPath();[0,1,5,9,13,17].forEach((i,n)=>n?ctx.lineTo(p[i][0],p[i][1]):ctx.moveTo(p[i][0],p[i][1]));
      ctx.closePath();ctx.fillStyle='#e1c9ff';ctx.fill();ctx.strokeStyle='#8458ad';ctx.lineWidth=2;ctx.stroke();
      for(const [a,b]of segments){line(a,b,8.5,'#8657b0');line(a,b,5.7,'#eadbff');}
      for(const i of [4,8,12,16,20])ellipse(p[i][0],p[i][1],3.1,3.1,'#fff6ff');
    }
    function draw(frame) {
      ctx.setTransform(2,0,0,2,0,0);ctx.clearRect(0,0,W,H);
      const p=frame.b.map(point), head=p[0];
      const bg=ctx.createRadialGradient(220,240,20,220,240,230);bg.addColorStop(0,'#bd8bff18');bg.addColorStop(1,'#bd8bff00');
      ctx.fillStyle=bg;ctx.fillRect(0,0,W,H);ellipse(220,405,125,12,'#00000025');
      const body=ctx.createLinearGradient(115,160,315,365);body.addColorStop(0,'#d9b5ff');body.addColorStop(.32,'#a866e1');body.addColorStop(1,'#623096');
      rounded(133,174,174,204,66,body,'#bf8af0');
      ellipse(176,388,32,13,'#9560c8');ellipse(264,388,32,13,'#9560c8');
      // Lower arms behind the display preserve the recorded shoulder/elbow/wrist paths.
      for (const [shoulder,elbow,wrist] of [[1,3,5],[2,4,6]]) {
        line(p[shoulder],p[elbow],26,'#a66cdb');line(p[elbow],p[wrist],22,'#bd8ae9');
        ellipse(...p[elbow].slice(0,2),13,13,'#a970dc');
      }
      const hx=head[0],hy=head[1];
      const shell=ctx.createLinearGradient(hx-76,hy-57,hx+76,hy+69);shell.addColorStop(0,'#e5c7ff');shell.addColorStop(.3,'#b77ae8');shell.addColorStop(1,'#7740ad');
      rounded(hx-79,hy-59,158,125,45,shell,'#d1a5f5');
      rounded(hx-64,hy-39,128,84,29,'#27103f','#8650b4');
      const f=frame.face?.s||[];
      const blinkL=Math.max(.08,1-(f[8]||0)/100),blinkR=Math.max(.08,1-(f[9]||0)/100);
      ellipse(hx-29,hy-5,10,17*blinkL,'#fff1ff');ellipse(hx+29,hy-5,10,17*blinkR,'#fff1ff');
      const brow=(f[2]||0)/12;
      line([hx-42,hy-30-brow],[hx-18,hy-33-brow],3,'#e8baff');
      line([hx+18,hy-33-brow],[hx+42,hy-30-brow],3,'#e8baff');
      const mouth=(f[24]||0)/100;
      if(mouth>.15)ellipse(hx,hy+24,12,3+mouth*13,'#ffc5fb');
      else {ctx.strokeStyle='#ffc5fb';ctx.lineWidth=4;ctx.beginPath();ctx.arc(hx,hy+14,15,.15*Math.PI,.85*Math.PI);ctx.stroke();}
      line([170,348],[264,348],5,'#e68aff');
      const hands=[['L',5],['R',6]].sort((a,b)=>frame.b[b[1]][2]-frame.b[a[1]][2]);
      for(const [side,index]of hands) {
        if(frame[side])hand(frame[side],frame.b[index]);
        else ellipse(...p[index].slice(0,2),13,17,'#cda0ef');
      }
      return frame;
    }
    return {draw};
  }
  root.DigiCellSignAvatar={create};
})(window);

