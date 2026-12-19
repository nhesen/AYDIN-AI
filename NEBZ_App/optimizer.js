/* This is a preview calculated from the last server snapshot. It never executes a purchase. */
function planPackages({account:a,packs,budget,days,wallet,wallet_limit=null,reserve_mobile=0,combined_reserve=0,mobile_cap=null,wallet_floor=0,corporate=false,selected}){
 const last=a.packs.at(-1);
 const active=last&&packs.find(p=>p.id===last.pack_id);
 const available=a.mobile_q+(wallet?a.wallet_q:0);
 const options=packs.filter(p=>days==='all'||p.days===Number(days)).map(p=>{
  const mobile=Math.min(a.mobile_q,p.price),fromWallet=p.price-mobile;
  let reason='';
  if(a.line_status!=='active')reason='Xətt bağlıdır';
  else if(corporate&&p.days===7)reason='Korporativ nömrəyə uyğun deyil';
  else if(last&&(!active||!Number.isFinite(last.used_pct)))reason='Paket yoxlanmalıdır';
  else if(active&&p.gb<active.gb&&last.used_pct<95)reason='95% tələb olunur';
  else if(!Number.isSafeInteger(budget)||budget<0)reason='Büdcəni daxil edin';
  else if(wallet&&wallet_limit!==null&&fromWallet>wallet_limit)reason='Pulqabı limiti '+amount(wallet_limit);
  else if(p.price>available)reason=(!wallet?'Mobildə ':'')+amount(p.price-available)+' çatmır';
  else if(a.mobile_q-mobile<reserve_mobile)reason='Mobil balansda '+amount(reserve_mobile)+' qalmalıdır';
  else if(a.mobile_q+a.wallet_q-p.price<combined_reserve)reason='İki hesabda cəmi '+amount(combined_reserve)+' qalmalıdır';
  else if(mobile_cap!==null&&mobile>mobile_cap)reason='Mobil xərc limiti '+amount(mobile_cap);
  else if(a.wallet_q-fromWallet<wallet_floor)reason='Pulqabında '+amount(wallet_floor)+' qalmalıdır';
  else if(p.price>budget)reason='Büdcədən '+amount(p.price-budget)+' çox';
  return {...p,mobile,wallet:fromWallet,reason};
 });
 function amount(q){return (q/100).toFixed(q%100?2:0).replace('.',',')+' ₼'}
 const eligible=options.filter(p=>!p.reason).sort((l,r)=>r.gb-l.gb||l.price-r.price);
 const best=eligible[0];
 const choice=eligible.find(p=>p.id===selected)||best;
 return {options,best,choice};
}
