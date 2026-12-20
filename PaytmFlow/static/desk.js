'use strict';
const $=s=>document.querySelector(s);
const icons={
 home:'M3 4h7v7H3zM14 4h7v4h-7zM3 15h7v5H3zM14 12h7v8h-7z',
 list:'M5 3h11l4 4v14H5zM15 3v5h5M9 12h7M9 16h5',
 clock:'M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v5l3 2',
 lock:'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 14v3',
 check:'M5 12l5 5L20 7',circle:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M7 12l3 3 7-7',
 copy:'M9 8h11v13H9zM15 5V3H4v13h2',plus:'M5 12h14M12 5v14',next:'M9 5l7 7-7 7',prev:'M15 5l-7 7 7 7',
 search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6',
 down:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',up:'M12 16V3m-5 5 5-5 5 5M4 15v5h16v-5',
 arrow:'M4 12h16m-7-7 7 7-7 7',external:'M10 5H4v15h15v-6M14 4h6v6M9 15 20 4',
 help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 5 2q-2 1-2 3m0 3h.01',
 close:'M6 6l12 12M6 18 18 6',globe:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2a15 15 0 0 0 0 20 15 15 0 0 0 0-20',
 spark:'M11 4q1 8 8 9-7 1-8 9-1-8-8-9 7-1 8-9ZM19 2v6m-3-3h6',
 alert:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 7v6m0 4h.01',
 bank:'M3 9h18L12 3zM6 12v5m6-5v5m6-5v5M3 20h18',
 menu:'M3 6h18M3 12h18M3 18h18',trash:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
 eye:'M2 12q10-16 20 0-10 16-20 0ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
 edit:'M4 16 17 3l4 4-13 13-5 1zM14 6l4 4',box:'M3 7l9-4 9 4v10l-9 4-9-4ZM3 7l9 4 9-4M12 11v10M8 5l9 4'
};
const ic=(k,n=18)=>'<svg aria-hidden="true" width="'+n+'" height="'+n+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="'+icons[k]+'"/></svg>';
const esc=v=>String(v??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
const btn=(a,label,icon='',cls='',data='')=>'<button type="button" class="'+cls+'" data-act="'+a+'" data-value="'+esc(data)+'">'+(icon?ic(icon):'')+label+'</button>';
const link=(url,label,icon='external',cls='link')=>'<a class="'+cls+'" href="'+esc(url)+'" '+(url.startsWith('https')?'target="_blank" rel="noopener noreferrer"':'')+'>'+label+' '+ic(icon,15)+'</a>';
const money=v=>v==null||v===''?'—':Number.isFinite(Number(String(v).replaceAll(',','')))?Number(String(v).replaceAll(',','')).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2}):'—';
const date=v=>new Date(v).toLocaleString('en-IN',{day:'numeric',month:'short',hour:'numeric',minute:'2-digit'});
const demoStart = new URLSearchParams(location.search).get('practice') === '1';
let space=demoStart?'demo':['private','demo'].includes(localStorage.flowView)?localStorage.flowView:'public',tab='overview',state,active=null,filter='all',query='',page=0,stage=[],edit=false,running=false,timeout;
const pub=()=>space==='public';
const practice=()=>space==='demo';
const badges={short:['Needs proof','amber'],covered:['At or above FOB','green'],fee:['Fee explained','blue'],partial:['Part payment','purple'],hold:['On hold','amber'],ready:['For approval','blue'],approved:['Confirmed','green']};
const pill=k=>'<span class="pill '+badges[k][1]+'"><i></i>'+badges[k][0]+'</span>';
const note=(s,sty='sky')=>'<div class="note '+sty+'">'+ic(sty==='mint'?'circle':'alert')+'<div>'+s+'</div></div>';
const dialog=$('#dialog');
function toast(message,error=false){
 const t=$('#toast');(dialog.open?dialog:document.body).append(t);t.className=error?'error':'';t.textContent=message;t.hidden=false;clearTimeout(timeout);timeout=setTimeout(()=>t.hidden=true,4900);
}
function close(){pt=null;dialog.close();$('#panel').innerHTML='';document.body.append($('#toast'),$('#busy'));$('#toast').hidden=true;document.body.classList.remove('noscroll')}
function show(title,body,footer='',kind=''){
 $('#toast').hidden=true;dialog.className=kind;$('#panel').innerHTML='<div class="modalhead between"><h2 id="dialogTitle">'+title+'</h2><button data-act="close" class="icon" aria-label="Close">'+ic('close',21)+'</button></div><section class="inside">'+body+'</section>'+(footer?'<div class="actions">'+footer+'</div>':'');
 if(!dialog.open){document.body.classList.add('noscroll');dialog.showModal()}$('.inside').scrollTop=0;
}
async function work(fn,label='Checking evidence…'){
 if(running)return;running=true;
 const layer=$('#busy');$('#work').textContent=label;(dialog.open?dialog:document.body).append(layer);
 const id=setTimeout(()=>layer.hidden=false,250);
 try{await fn()}catch(e){
 const err=e instanceof TypeError&&/fetch/i.test(e.message)?'Cannot reach Flow. Start the local server and retry.':e.message||'Could not finish. Check your files and try again.';
 if(!state&&!dialog.open)$('#main').innerHTML='<div class="card block"><h2>Could not open Flow</h2><p>'+esc(err)+'</p>'+btn('retry','Retry','clock','primary')+'</div>';
 toast(err,true)
 }finally{clearTimeout(id);layer.hidden=true;running=false}
}
async function api(path,payload){
 const options=payload===undefined?{}:{method:'POST',headers:{'X-Flow':'1'},body:payload};
 if(payload&&!(payload instanceof FormData)){options.headers['Content-Type']='application/json';options.body=JSON.stringify(payload)}
 const response=await fetch('/desk/'+path+(path==='edit'?'?mode='+space:''),options);
 if(response.status===423){
  conceal();await refresh();credentials('unlock');throw Error('Unlock this workspace to continue.')
 }
 const data=await response.json().catch(()=>({error:'Reopen the local Flow server and try again.'}));
 if(!response.ok||data.error)throw Error(data.error||'Request failed. Please try again.');if(path.includes('private')||path==='edit'&&space==='private')setIdle();return data
}
function brand(){return '<div class="brand"><span>pay<b>tm</b></span><i></i>Flow</div>'}
function shell(){
 const nav=(k,title,icon)=>btn('tab',title,icon,tab===k?'nav selected':'nav',k);
 $('#rail').innerHTML='<button class="flow-brand" data-act="tab" data-value="overview" aria-label="Paytm Flow overview">'+brand()+'</button>'+
 '<div class="caption">WORKSPACE</div><nav aria-label="Workspace">'+
 nav('overview','Overview','home')+btn('orders','AI Order Desk','spark',tab==='orders'&&!orderDesk?.journey?'nav selected':'nav')+
 btn('journeys','Export journeys','globe',orderDesk?.journey?'nav selected':'nav')+
 nav('home','Reconciliation','list')+btn('ptopen','Paytm settlements','bank','nav')+'</nav>'+
 '<details class="flow-tools"'+(['records','audit'].includes(tab)?' open':'')+'><summary class="nav">'+ic('menu')+'More tools '+ic('next',14)+'</summary><nav aria-label="More tools">'+
 btn('upload','Upload documents','up','nav')+nav('records',pub()?'Shipping bills':'Receipts','list')+nav('audit','Activity log','clock')+
 btn('sample','Try sample PDFs','list','nav')+btn('twin','AI challenge','spark','nav')+btn('test','Decision checks','circle','nav')+'</nav></details>'+
 '<div class="railfoot">'+btn('privacy','Data & privacy','lock','nav')+btn('guide','Help & guide','help','nav')+'<div class="by"><b>CONGNIVISTA</b><small>Hackathon prototype</small></div></div>';
 $('#rail .selected')?.setAttribute('aria-current','page');
 $('#top').innerHTML='<div class="row"><button class="icon mobile" data-act="menu" aria-label="Menu" aria-controls="rail" aria-expanded="false">'+ic('menu',23)+'</button><div class="mobile">'+brand()+'</div><div class="desktop row crumb">Paytm for Business '+ic('next',14)+' <strong>Cross-border</strong></div></div><div class="row"><span class="local"><i></i>Local workspace</span>'+(profile.protected?btn(profile.locked?'unlock':'lock',profile.locked?'Unlock':'Lock','lock','link'):'')+btn('privacy','Workspace settings','lock','flow-avatar')+'</div>';
}
function hero(){
 if(!pub()&&state.rows.length){
  const task=state.rows[0],done=task.status==='approved',held=task.status==='hold';
  const count=state.rows.filter(c=>c.status===task.status).length;
  const title=done?'All receipts reviewed':count+(count===1?' receipt':' receipts')+(held?' on hold':' awaiting approval');
  const line=done?'Prepare a new payment reference for a returning buyer, or import another batch.':'Next up · '+esc(task.reference)+' · '+esc(task.title);
  return '<div class="hero"><div><div class="eyebrow">'+(practice()?'PRACTICE':'MY UPLOADS')+' &nbsp; / &nbsp; NEXT ACTION</div><h2>'+title+'</h2><p>'+line+'</p><div class="row wrap">'+btn('case',(done?'Open confirmed receipt':'Review receipt')+' '+ic('arrow'),'','navy',task.id)+btn('upload','Add documents','up','ghost')+'</div></div><img alt="" src="/static/voyage.svg"></div>'
 }
 const title=pub()?'A ₹4,93,701 notice. What was due?':'Which invoice did the buyer pay?';
 const info=pub()?'Investigate two short payments. Check each explanation against the evidence, then compare with the Customs order.':'Read an invoice and bank advice together. Trace the receipt to a shipment, check any deduction and review the remaining balance.';
 return '<div class="hero"><div><div class="eyebrow">'+(pub()?'K-NINE SPARES &nbsp; / &nbsp; KOLKATA CUSTOMS':'PAYTM FLOW &nbsp; / &nbsp; LOCAL AI')+'</div><h2>'+title+'</h2><p>'+info+'</p><div class="row wrap">'+(pub()?btn('case','Review first bill '+ic('arrow'),'','navy','7048865')+btn('reveal','Reveal outcome','eye','ghost'):btn('upload','Add documents','up','navy')+btn('sample','Try sample PDFs','spark','ghost'))+'</div></div><img alt="" src="/static/voyage.svg"></div>'
}
function stats(){
 const n=k=>state.rows.filter(r=>r.status===k).length;
 const items=pub()?[['all','Unique bills',state.unique,'list','blue'],['duplicate','Repeated entries',state.duplicates,'copy','purple'],['short','Needs proof',state.need,'alert','amber'],['covered','At or above FOB',n('covered'),'circle','green']]:[['all','Total receipts',state.rows.length,'list','blue'],['hold','On hold',n('hold'),'alert','amber'],['ready','For approval',n('ready'),'clock','purple'],['approved','Confirmed',n('approved'),'circle','green']];
 return '<div class="stats">'+items.map(([k,title,num,icon,col])=>btn('filter','<span class="tile '+col+'">'+ic(icon,22)+'</span><span><small>'+title+'</small><strong>'+num+'</strong></span>','','stat'+(filter===k&&k!=='all'?' lit':''),k)).join('')+'</div>'
}
function paint(){
 shell();if(tab==='overview'){flowOverview();return}if(tab==='orders'&&orderDesk){orderMain();return}const home=tab==='home',heading=home?'Export reconciliation':tab==='audit'?'Activity log':pub()?'Shipping bills':'Receipts';
 const tabs=btn('space','Public case','globe',pub()?'active':'','public')+btn('space','Practice','spark',practice()?'active':'','demo')+btn('space','My uploads','lock',space==='private'?'active':'','private');
 $('#main').innerHTML='<div class="between title"><h1>'+heading+'</h1><div class="row deskButtons">'+btn('orders','AI Order Desk','spark','secondary')+btn('upload','New review','plus','primary')+'</div></div><div class="between line"><div class="tabs">'+tabs+'</div><span class="meta">'+scopeLabel()+'</span></div>'+
 (tab==='audit'?'<section class="card block"><h2>Review history</h2>'+historyList(state.audit,true)+'</section>':(home?hero():'')+(practice()?'<div class="practiceNotice">'+ic('spark',16)+' Fictional practice · Separate from your uploads '+btn('reset','Clear practice','','link','demo')+'</div>':'')+stats()+(!pub()?balancePanel():'')+
 '<section class="card"><div class="toolbar between"><div><h2>'+(home?'Review queue':pub()?'All shipping bills':'All receipts')+'</h2><small>'+(pub()?'Published values · Currency unspecified':'Grouped by bank reference')+'</small></div><div class="row controls"><label class="search">'+ic('search')+'<input id="query" aria-label="Search records" placeholder="'+(pub()?'Search bill number':'Search receipts')+'" value="'+esc(query)+'"></label><select id="filter" aria-label="Filter records">'+(pub()?[['all','All bills'],['short','Needs proof'],['duplicate','Repeated entries'],['covered','At or above FOB'],['exercise','Two examples'],['fee','Fee explained'],['partial','Part payment']]:[['all','All receipts'],['hold','On hold'],['ready','For approval'],['approved','Confirmed']]).map(([k,v])=>'<option value="'+k+'" '+(filter===k?'selected':'')+'>'+v+'</option>').join('')+'</select>'+link('/desk/csv/'+space,'CSV','down','secondary')+'</div></div><div id="results"></div></section>')+
 (tab==='home'?teamTools():'')+'<footer class="between wrap"><span>'+(pub()?'Public replay · Reconstructed proof is labelled separately.':'Review only · No payments, messages or filings are sent.')+'</span>'+(pub()?link(state.source+'#page=10','Open Customs order'):btn('privacy','Data & privacy','lock','link'))+'</footer>';
 if(tab!=='audit')table()
}
function table(){
 const rows=state.rows.filter(r=>(filter==='all'||filter===r.status||r[filter]===true)&&[r.reference,r.party,r.number,r.title].join(' ').toLowerCase().includes(query.toLowerCase().trim()));
 page=Math.min(page,Math.max(0,Math.ceil(rows.length/8)-1));const start=page*8,arr=rows.slice(start,start+8);
 const head=pub()?['Shipping bill','Bill date','FOB value','Realised','Difference','Evidence']:['Reference / Buyer','Invoice','Instructed','Credited','Difference','Review'];
 const row=r=>'<tr data-act="case" data-value="'+esc(r.id)+'"><td>'+btn('case',esc(r.reference),'','link bold',r.id)+(pub()?(r.duplicate?'<small>Rows '+r.original.map(x=>x.row).join(' & ')+'</small>':''):'<small>'+esc(r.party)+'</small>')+'</td><td>'+esc(pub()?r.date:r.number||'Unmatched')+'</td><td>'+(pub()?'':esc(r.currency)+' ')+money(r.gross)+'</td><td>'+money(r.net)+'</td><td class="'+(Number(String(r.gap).replaceAll(',',''))>0?'gap':'')+'">'+money(r.gap)+'</td><td>'+pill(r.status)+'</td><td>'+ic('next',16)+'</td></tr>';
 $('#results').innerHTML=!rows.length?'<div class="empty">'+ic('list',34)+'<h3>'+(state.rows.length?'No records match':'No uploads yet')+'</h3>'+(state.rows.length?btn('clear','Clear filters','','link'):btn('upload','Upload documents','up','secondary'))+'</div>':'<div class="scroll"><table><thead><tr>'+head.map(t=>'<th>'+t+'</th>').join('')+'<th></th></tr></thead><tbody>'+arr.map(row).join('')+'</tbody></table></div><div class="between paginator"><span>'+(start+1)+'–'+(start+arr.length)+' of '+rows.length+'</span><div class="row"><button class="icon" aria-label="Previous page" data-act="prev" '+(page===0?'disabled':'')+'>'+ic('prev')+'</button>Page '+(page+1)+'<button class="icon" aria-label="Next page" data-act="next" '+(start+8>=rows.length?'disabled':'')+'>'+ic('next')+'</button></div></div>'
}
function resetFilter(){query='';filter='all';page=0}
async function refresh(){
 state=await api('state/'+space);
 if(tab==='orders'&&orderDesk?.item){orderDesk.item=await api(oroute('view/'+orderDesk.item.id));if(orderDesk.journey)orderDesk.journey=await api(oroute('journey/'+orderDesk.item.id))}
 paint()
}
async function changeSpace(k){clearOrderMemory();space=k;localStorage.flowView=k;tab='home';resetFilter();await refresh();window.scrollTo(0,0)}
function historyList(rows,full=false){
 return rows.length?'<div class="timeline">'+rows.map(a=>'<div><span class="dot"></span><div><strong>'+esc(a.event)+'</strong><small>'+date(a.at)+(full?' · '+btn('case',esc(a.ref),'','link',a.id):'')+'</small></div></div>').join('')+'</div>':'<p>Changes will appear here after the first review.</p>'
}
function amountRow(s){
 const box=(label,v,c='')=>'<div><small>'+label+'</small><strong class="'+c+'">'+money(v)+'</strong></div>';
 return '<div class="amounts">'+box(pub()?'FOB value':'Instructed',s.gross)+box(pub()?'Realised':'Credited',s.net)+box('Difference',s.gap,'gap')+'</div><small>'+(pub()?'Currency unspecified in the public table.':esc(s.currency)+' · Difference between instructed amount and credit.')+'</small>'
}
function panelFor(s){
 active=s;
 const r=s.result;
 let body=(s.practice?'<div class="eyebrow">FICTIONAL PRACTICE</div>':'')+'<div class="between wrap"><strong>'+esc(s.party)+'</strong>'+pill(s.status)+'</div>'+amountRow(s);
 let foot=link('/desk/report/'+space+'/'+s.id,'Review PDF','down','secondary');
 if(pub()){
  const text={short:'A lower receipt alone cannot establish who owes money. Request the bank breakdown before chasing the buyer.',covered:'The realised value meets or exceeds FOB. This arithmetic check cannot establish regulatory closure.',fee:'The reconstructed charge accounts for the difference. Verify the original bank certificate before relying on it.',partial:'The illustrative confirmation shows an instalment. The '+money(s.gap)+' balance remains unexplained by charges.'};
  body+='<div class="section"><h3>'+s.title+'</h3><p>'+text[s.status]+'</p></div>';
  if(s.fixture)body+='<div class="proof"><div class="eyebrow">RECONSTRUCTED EVIDENCE</div><h3>'+s.fixture.title+'</h3><p>'+(s.attached?s.fixture.text:'Test a hypothetical document. The original supporting letter is unavailable in the public order.')+'</p>'+btn('toggle',s.attached?'Withhold proof':'Add reconstructed proof',s.attached?'eye':'plus',s.attached?'secondary':'primary')+'</div>';
  body+='<div class="section"><h3>Source records</h3><p>Bill dated '+s.date+' · K-Nine Spares Pvt Ltd</p>'+s.original.map((x,i)=>'<div class="source between"><span>'+(i?'Repeated notice entry':'Notice entry')+'</span>'+link(s.source+'#page='+x.page,'Row '+x.row+' · p. '+x.page)+'</div>').join('')+'<div class="source between"><span>Realisation table</span>'+link(s.source+'#page='+s.sourcePage,'Row '+s.sourceRow+' · p. '+s.sourcePage)+'</div></div>';
  foot+=(s.id==='7048865'?btn('case','Next bill '+ic('arrow'),'','navy','4025124'):btn('reveal','Reveal outcome','eye','navy'));
 }else{
  const inv=s.docs.filter(d=>d.kind==='invoice');
  const disputed=s.conflicts?.length||s.balance?.disputed||s.payoutHold;

  body+=conflictPanel(s)+linkedPanel(s)+balancesForCase(s);
  body+='<div class="section"><div class="eyebrow">'+esc(r.source)+' · '+(s.approved?'MERCHANT CONFIRMED':'RECOMMENDATION')+'</div><h3>'+esc(s.payoutHold?'Payment held for review':r.title)+'</h3><p>'+esc(s.payoutHold||r.question)+'</p>';
  if(s.approved&&!disputed){
   const o=s.nextOrder;
   if(s.draftUsed)body+=note('That draft already has an order or payment record. Use a fresh invoice number for the next sale.','sand');
   body+='<div class="proof"><div class="eyebrow">NEXT ORDER · PAYTM FLOW</div><h3>'+(o?'Draft ready · '+esc(o.reference):'Make the next payment easier to trace')+'</h3><p>'+(o?esc(o.amount)+' · '+esc(o.description)+' · No request sent.':'Give this buyer a unique reference up front. Prepare a local draft for an eligible Paytm collection or your preferred provider.')+'</p>'+(o?link('/desk/request/'+s.id+'?mode='+space,'Download draft PDF','down','secondary')+'<p></p>':'')+btn('nextOrder',o?'Edit draft':'Prepare payment draft','edit',o?'secondary':'navy')+'</div>'
  }
  if(!disputed&&r.ready&&r.candidate!=null){
   const trap=inv.find((x,i)=>i!==r.candidate&&x.fields.currency===s.currency&&money(x.fields.amount)===money(s.net));
   if(trap)body+=note('The credit exactly matches <b>'+esc(trap.fields.number)+'</b>. The buyer’s wording points to <b>'+esc(inv[r.candidate].fields.description)+'</b>. The instructed amount minus the documented fee explains the match to '+esc(inv[r.candidate].fields.number)+'.')
  }
  if(!disputed&&r.remaining!=null&&!s.approved)body+='<div class="source between">Principal if confirmed <b>'+esc(s.currency)+' '+money(r.remaining/100)+'</b></div>';
  if(r.previous&&!s.approved)body+='<div class="source between">Already allocated <b>'+esc(s.currency)+' '+money(r.previous/100)+'</b></div>';
  if(r.quote)body+='<blockquote>“'+esc(s.note)+'”</blockquote>';
  if(r.scores.length)body+=r.scores.map(({index:i,similarity:v})=>'<div class="candidate"><div class="between wrap"><strong>'+esc(inv[i].fields.number)+' · '+money(inv[i].fields.amount)+'</strong><span>'+v.toFixed(3)+' similarity</span></div><small>'+esc(inv[i].fields.description)+'</small><div class="bar"><i style="width:'+Math.max(0,v*100)+'%"></i></div></div>').join('')+'<small>Similarity measures wording. It cannot approve a receipt.</small>';
  if(!s.approved&&!disputed)body+='<div class="row wrap switches">'+btn('ai',s.ai?'Pause AI':'Enable AI','spark','secondary')+(s.withhold||s.docs.some(d=>['bank','certificate'].includes(d.kind)&&d.fields.fee)?btn('proof',s.withhold?'Restore fee proof':'Withhold fee proof','eye','secondary'):'')+'</div>';
  if(s.withhold)body+=note('Fee proof excluded from this test. Restore it before confirming.','sand');
  body+='</div><div class="section"><div class="between"><h3>Evidence</h3>'+(!s.approved&&!disputed?btn('revise','Edit or add','edit','link'):'')+'</div>'+s.docs.map((d,i)=>docInfo(d,i,false)).join('')+'<details><summary>Buyer message</summary><p>'+esc(s.note||'No message provided')+'</p></details></div>';
  if(!s.approved&&!disputed)foot+=r.ready?btn('approve','Confirm allocation','check','primary'):btn('revise','Resolve issue','edit','primary');
 }
 body+='<div class="section"><h3>Draft for '+esc(s.contact)+'</h3><p>Review before sharing. Flow never sends messages.</p><textarea id="draft" rows="5" aria-label="Request draft">'+esc(s.draft)+'</textarea><div class="row wrap">'+btn('copy','Copy draft','copy','secondary')+btn('saveDraft','Save as text','down','link')+'</div></div><div class="section"><h3>Review history</h3>'+historyList(s.audit)+'</div>';
 if(!pub())body+='<div class="row wrap">'+(s.approved?btn('reverse','Reverse allocation','clock','link danger'):'')+(!s.approved||practice()?btn('delete','Delete this review','trash','link danger'):'')+'</div>';
 show((pub()?'Shipping bill ':'Receipt ')+esc(s.reference),body,foot)
}
async function openCase(id){panelFor(await api('case/'+space+'/'+id))}
async function editCase(op,more={}){
 const s=await api('edit',{op,rev:active.rev,id:active.id,...more});await refresh();
 if(op==='delete'){active=null;close();toast('Review deleted.');return}
 panelFor(s);
 if(op==='approve')toast(s.approved?'Allocation confirmed in this workspace.':'Evidence changed. Review the new result.',!s.approved)
}
async function reveal(){
 const v=await api('outcome');
 const cells=[[v.full,'Full realisations'],[v.charges,'Bank charges'],[v.partial,'Partial receipts']];
 show('What Customs found','<div class="eyebrow">OFFICIAL OUTCOME · K-NINE SPARES</div><div class="verdict"><small>Duty drawback recovery notice · '+v.notice+'</small><h2>₹4,93,701</h2><p>The exporter refunded <b>₹'+v.refunded+'</b> in drawback. Including interest, the total was <b>₹'+v.withInterest.toLocaleString('en-IN')+'</b>. '+v.penalty+'.</p></div><div class="amounts">'+cells.map(([num,label])=>'<div><strong>'+num+'</strong><small>'+label+'</small></div>').join('')+'</div><p>The order describes 15 repeated entries among 375. A bank certificate supported the charges. These findings are shown separately from Flow’s arithmetic.</p>'+note('The notice was a demand. Flow did not save or recover these amounts. Reconstructed proof is for the exercise only.')+'<div class="section"><h3>Why the counts differ</h3><p>Flow found '+(state.unique-state.short)+' bills at or above FOB and '+state.short+' below. Four entries in the official bank-charge group have equal printed values. Only the order establishes the classification.</p>'+v.equalInFeeGroup.map(x=>'<div class="between source">'+btn('case','Bill '+x.bill,'','link',x.bill)+'<span>Row '+x.row+' · '+money(x.value)+' on both sides</span></div>').join('')+'<p>'+link(v.url+'#page=25','Read the finding · pp. 25–26')+'</p></div><details><summary>Another public order</summary><p>'+esc(v.second)+'</p>'+link(v.secondUrl+'#page=10','Read the second order')+'</details>',btn('close','Back to queue','','secondary')+btn('sample','Try sample PDFs','spark','primary'))
}
const role={invoice:'Invoice',bank:'Bank credit',shipping:'Shipping bill',certificate:'Fee certificate'};
const labels={number:'Invoice number',buyer:'Buyer',description:'Description of goods',bill:'Shipping bill',amount:'Invoice value',currency:'Currency',terms:'Fee terms',ref:'Transfer reference',payer:'Remitter',gross:'Instructed amount',net:'Amount credited',fee:'Bank fee',invoice:'Invoice number',fob:'FOB value'};
function docInfo(d,i,write){
 const fields=Object.entries(d.fields).map(([key,value])=>{
  const x=d.spans[key],changed=d.original[key]!==value;
  const origin=x?(x.csvRow?'Row '+x.csvRow+', column '+esc(x.column):'Page '+x.page+', line '+x.line)+' · '+esc(x.snippet):'No exact text match';
  return '<label class="'+(['terms','description'].includes(key)?'full':'')+'">'+labels[key]+(write?'<input data-doc="'+i+'" data-field="'+key+'" maxlength="350" value="'+esc(value)+'">':'<strong>'+esc(value||'Missing')+'</strong>')+'<small>'+(changed?'Edited · original '+esc(d.original[key]||'blank')+'<br>':'')+origin+'</small></label>'
 }).join('');
 return '<details class="record"><summary>'+ic('list',17)+'<span>'+role[d.kind]+' · '+esc(d.name)+'<small>'+esc(d.method)+' · '+esc(d.fields.number||d.fields.ref||d.fields.bill||'Check ID')+(d.multipleCurrencies?' · Multiple currencies':'')+'</small></span></summary><div class="fields">'+fields+'</div><details><summary>Extracted source text</summary>'+(d.digest?'<small class="digest">File SHA-256 · '+esc(d.digest)+'</small>':'')+'<pre>'+esc(d.text.replaceAll('\f','\n— New page —\n'))+'</pre></details>'+(write?btn('remove','Remove document','trash','link danger',i):'')+'</details>'
}
function intakePanel(){
 const drop=(k,hint)=>'<label class="drop">'+ic('up',20)+'<strong>'+role[k]+'</strong><small>'+hint+'</small><input type="file" data-upload="'+k+'" aria-label="Upload '+role[k].toLowerCase()+'" '+(['bank','invoice'].includes(k)?'multiple':'')+' accept=".pdf,.jpg,.jpeg,.png,.webp,.csv,.txt"></label>';
 const bank=stage.filter(d=>d.kind==='bank'),inv=stage.filter(d=>d.kind==='invoice');
 const complete=bank.length&&inv.length;
 const header=!edit?'<div class="between wrap"><h3>Review export documents</h3>'+btn('sample','Load sample PDFs','spark','link')+'</div><p>Select or drop files below. Use redacted data. Extracted text and fields are saved on this computer when you create a review.</p>':'<p>Check the extracted fields or add evidence. Changes are recorded in the review history.</p>';
 const body=(pendingOrder&&!edit?'<div class="orderBridge"><div class="eyebrow">MATCH A RECEIPT</div><b>'+esc(pendingOrder.id)+' · '+esc(pendingOrder.invoice.number)+'</b><small>Use the actual invoice, bank advice and payment confirmation. The order alone cannot prove receipt.</small></div>':'')+header+(stage.some(d=>d.sample)?note('These are packaged examples. This review will stay in Practice.'):stage.length?note('Use records you have permission to process. Saved extracts are encrypted on this computer. No data is submitted to a bank.'):'')+'<div class="drops">'+drop('invoice','1–6 invoices')+drop('bank',edit?'One credit':'Advice or CSV')+drop('shipping','Optional')+drop('certificate','Optional')+'</div><small>PDF, JPG, PNG, WebP, TXT or CSV · Up to 10 MB and 6 pages per file.</small>'+
 '<details><summary>Download fictional examples & CSV templates</summary><div class="examples">'+['INV-041.pdf','INV-042.pdf','TX-73.pdf','SB-7042.txt','invoices.csv','credits.csv','charges.txt'].map(n=>link('/samples/'+n,n,'down')).join('')+'</div><p>For a batch, upload invoices.csv and credits.csv together. Add charges.txt to TX-75 after import. For PDFs, use “TX-73 covers the yellow cushions.” as the buyer message.</p></details>'+
 (stage.length?'<div class="section"><h3>Check extracted fields</h3><p>Expand each document to compare values with the source and correct errors.</p>'+stage.map((d,i)=>docInfo(d,i,true)).join('')+'</div>':'')+
 (bank.length?'<div class="section"><h3>Buyer confirmation</h3><p>Paste the buyer’s message with the transfer reference and goods paid for. Missing or ambiguous proof will put the review on hold.</p>'+stage.map((d,i)=>d.kind==='bank'?'<label class="message">'+esc(d.fields.ref||d.name)+'<textarea data-note="'+i+'" rows="3" maxlength="650" placeholder="TX-73 covers the yellow cushions.">'+esc(d.note??d.message??'')+'</textarea></label>':'').join('')+'</div>':'')+
 note('Local MiniLM compares product descriptions. Flow checks the figures separately. A person must confirm each allocation.');
 show(edit?'Update evidence':'New review',body,btn(edit?'back':'close','Cancel','','secondary')+'<button class="primary" data-act="submit" '+(!complete?'disabled':'')+'>'+ic('spark')+(edit?'Recheck evidence':bank.length>1?'Review '+bank.length+' credits':'Analyse receipt')+'</button>','wide')
}
function sync(){
 document.querySelectorAll('[data-doc]').forEach(n=>stage[+n.dataset.doc].fields[n.dataset.field]=n.value);
 document.querySelectorAll('[data-note]').forEach(n=>stage[+n.dataset.note].note=n.value)
}
async function parseFiles(kind,files){
 sync();const extra=[];
 for(const f of files){
  if(f.size>10485760)throw Error('Use a file under 10 MB.');
  const data=new FormData();data.append('file',f);extra.push(...await api('parse/'+kind,data))
 }
 stage.push(...extra);intakePanel();toast(extra.length+' record(s) read. Check the fields below.')
}
async function submit(){
 sync();
 const docs=stage.map(d=>({token:d.token,index:d.index,fields:d.fields,note:d.note??d.message??''}));
 if(edit){await editCase('update',{docs});return}
 const target=pendingOrder;
 const res=await api('create',{docs,orderId:target?.id});stage=[];close();await changeSpace(res.space);
 const n=res.ids.length+res.duplicates.length;
 if(n===1)await openCase(res.ids[0]||res.duplicates[0].id);
 if(target&&res.duplicates.length&&!active.orderId&&!res.duplicates[0].conflict){
  if(confirm('This receipt already exists. Link it to '+target.id+' after checking its evidence?'))await editCase('link',{orderId:target.id,confirm:true});
  return
 }
 if(res.duplicates.some(x=>x.conflict))toast('Conflicting transfer evidence. Open the flagged review to resolve it.',true);
 else if(res.duplicates.length)toast('Skipped existing reference(s) · '+res.duplicates.map(x=>x.ref).join(', ')+'. No saved evidence was overwritten.',true);
 else if(n>1)toast(n+' reviews saved. Open any receipt to check the evidence.')
}
function guide(){
 show('How to use Flow','<h3>Start before payment</h3><p>Open AI Order Desk, check the buyer message against the invoice, resolve discrepancies and confirm the terms. Choose Plan export to review destination checks and dates. Use AI risk review for a buyer change and Profitability for estimated and reported costs. Match a receipt later or start from an existing receipt using New review.</p><h3>1. Inspect the public case</h3><p>Open the first two bills. Compare the shortfalls before adding reconstructed proof. Withhold it again and check the queue. Reveal the order to compare with the official findings.</p><h3>2. Challenge the match</h3><p>In AI challenge, start with two identical totals. Let the judge change the buyer message. Next, try the sample PDFs. The credited amount equals the wrong invoice. Inspect the source, pause AI or withhold the fee. Recheck the result before confirming.</p><h3>3. Bring any provider’s records</h3><p>Use redacted documents in New review. Extracted text needs human checking. Paste a buyer message including the reference. One credit can pay one invoice. The CSV templates support 25 credits against up to six invoices.</p><h3>4. Keep the proof</h3><p>Review contact suggestions and export the PDF. Merchant confirmation records an internal allocation. Only the bank or authority can decide official status.</p>'+note('For the optional Jev check and a simulated next Paytm order, use the separate AI challenge. It has its own temporary session.')+'<p>'+link('/classic','Open the settlement exercise')+'</p>',btn('close','Close','','secondary')+btn('sample','Try sample PDFs','spark','primary'))
}
async function verifyDraft(){
 if(pub())return true;
 const latest=await api('case/'+space+'/'+active.id);
 if(latest.rev!==active.rev||latest.draft!==active.draft||latest.balance?.open!==active.balance?.open){
   await refresh();panelFor(latest);
   toast('This review changed. Check the updated draft before sharing.',true);return false
 }
 return true
}
async function action(a,v){
 document.body.classList.remove('menu');
 if(a==='startOrder'){
  const mode=v==='private'?'private':['sample','demo'].includes(v)?'demo':space==='private'?'private':'demo';
  if(mode==='private'&&profile.locked){credentials('unlock');return}
  await startOrders(mode);
  if(v==='speak'||v==='sample'||v==='type'){
   orderDesk.message='';orderDesk.preset='';orderMain();
   const field=$('#orderText');field.focus({preventScroll:true});
   if(v!=='type')field.dispatchEvent(new CustomEvent('flow:dictate',{bubbles:true,detail:{sample:v==='sample'}}))
  }
  return
 }
 if(await paytmAction(a,v))return;
 if(await dealAction(a,v))return;
 if(await journeyAction(a,v))return;
 if(await orderAction(a,v))return;
 if(await newAction(a,v))return;
 if(a==='close'){close();stage=[];active=null;pendingOrder=null;return}
 if(a==='retry'){location.reload();return}
 if(a==='space'){if(v==='private'&&profile.locked){credentials('unlock');return}await changeSpace(v);return}
 if(a==='tab'){clearOrderMemory();tab=v;resetFilter();paint();window.scrollTo(0,0);return}
 if(a==='filter'||a==='clear'){resetFilter();if(a==='filter')filter=v;paint();$('#results').closest('.card').scrollIntoView({block:'nearest'});return}
 if(a==='prev'||a==='next'){page+=a==='next'?1:-1;table();return}
 if(a==='case'){await openCase(v);return}
 if(a==='reveal'){await reveal();return}
 if(a==='guide'){guide();return}
 if(a==='privacy'){await privacy();return}
 if(a==='reset'){
  const message={demo:'Remove the fictional practice records and orders? Your private uploads will remain unchanged.',private:'Delete all private orders, saved reviews and allocations for this browser? This cannot be undone.',public:'Remove the reconstructed evidence and clear the replay history?',drafts:'Discard all unsaved parsed files for this browser?'};
  if(!confirm(message[v]))return;
  await api('reset/'+v,{confirm:true});stage=[];active=null;clearOrderMemory();tab='home';close();resetFilter();await refresh();toast('Workspace updated.');return
 }
 if(a==='toggle'){
  const s=await api('toggle',{id:active.id,rev:active.rev});await refresh();panelFor(s);
  toast(s.attached?'Recalculated with reconstructed proof.':'Proof withheld. The gap needs evidence again.');return
 }
 if(a==='copy'){if(!await verifyDraft())return;try{await navigator.clipboard.writeText($('#draft').value);toast('Draft copied. Nothing sent.')}catch{ $('#draft').select();toast('Press Ctrl+C to copy the selected draft.')}return}
 if(a==='saveDraft'){if(!await verifyDraft())return;const l=document.createElement('a');l.download='Flow-draft.txt';l.href=URL.createObjectURL(new Blob([$('#draft').value],{type:'text/plain'}));l.click();setTimeout(()=>URL.revokeObjectURL(l.href),5000);return}
 if(a==='sample'||a==='upload'){
  pendingOrder=null;
  if(dialog.open&&$('[data-upload]')&&stage.length&&!confirm('Replace the unsaved preview with the sample documents?'))return;
  edit=false;stage=a==='sample'?await api('example',{}):[];intakePanel();return
 }
 if(a==='remove'){sync();stage.splice(+v,1);intakePanel();return}
 if(a==='revise'){
  edit=true;stage=structuredClone(active.docs).map((d,index)=>({...d,index,note:d.kind==='bank'?active.note:''}));intakePanel();return
 }
 if(a==='submit'){await submit();return}
 if(a==='back'){panelFor(active);return}
 if(a==='proof'||a==='ai'){await editCase(a);return}
 if(a==='nextOrder'){
  const o=active.nextOrder||{};
  show('Next payment draft','<div class="eyebrow">LOCAL DRAFT · NO LIVE PAYMENT LINK</div><h3>'+esc(active.party)+'</h3><p>Include a unique reference so the next receipt can be traced back to the order. Check eligibility and fee terms before using a payment provider.</p><div class="fields"><label>New invoice ID<input id="newId" maxlength="40" value="'+esc(o.order)+'" placeholder="INV-043"></label><label>Order amount in '+esc(active.currency)+'<input id="newAmount" inputmode="decimal" value="'+esc(o.amount?.slice(4).replaceAll(',',''))+'" placeholder="900.00"></label><label class="full">Goods<input id="newDesc" maxlength="200" value="'+esc(o.description)+'" placeholder="Cotton table linen"></label></div>'+note('This creates a draft PDF on this computer. Flow does not contact the buyer, check Paytm eligibility or move funds.'),btn('back','Cancel','','secondary')+btn('saveOrder','Create draft','check','primary'));return
 }
 if(a==='saveOrder'){await editCase('request',{order:$('#newId').value,amount:$('#newAmount').value,description:$('#newDesc').value});toast('Draft saved. No payment was requested.');return}
 if(a==='approve'){
  approvalDialog();return
 }
 if(a==='delete'){
  if(confirm('Delete this review, its history and any allocation? This cannot be undone.'))await editCase('delete',{confirm:true})
 }
}
document.addEventListener('click',e=>{
 const target=e.target.closest('[data-act]');
 if(target?.dataset.act==='menu'){const opened=document.body.classList.toggle('menu');target.setAttribute('aria-expanded',String(opened));return}
 if(!target){if(!e.target.closest('aside'))document.body.classList.remove('menu');return}
 const {act,value}=target.dataset;
 work(()=>action(act,value),act==='oread'?'Reading the order and checking the invoice…':act==='test'?'Running 18 synthetic checks locally…':act==='submit'?'Reading the buyer message and checking figures…':'Checking evidence…')
});
document.addEventListener('input',e=>{if(e.target.id==='query'){query=e.target.value;page=0;table()}});
document.addEventListener('change',e=>{
 const el=e.target;
 if(el.id==='filter'){filter=el.value;page=0;table()}
 if(el.dataset.upload&&el.files.length)work(()=>parseFiles(el.dataset.upload,[...el.files]),'Reading documents locally…')
});
document.addEventListener('dragover',e=>{e.preventDefault();e.target.closest('.drop')?.classList.add('over')});
document.addEventListener('dragleave',e=>e.target.closest('.drop')?.classList.remove('over'));
document.addEventListener('drop',e=>{
 e.preventDefault();const d=e.target.closest('.drop');if(!d)return;d.classList.remove('over');
 if(e.dataTransfer.files.length)work(()=>parseFiles(d.querySelector('input').dataset.upload,[...e.dataTransfer.files]),'Reading documents locally…')
});
dialog.addEventListener('cancel',e=>{e.preventDefault();if(!running)close()});
dialog.addEventListener('click',e=>{if(e.target===dialog&&!running)close()});
work(async()=>{profile=await api('profile');setIdle();if(profile.locked&&space==='private')space='public';await refresh()},'Opening Flow…');
