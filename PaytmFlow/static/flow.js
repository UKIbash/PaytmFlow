'use strict';
const $=id=>document.getElementById(id),esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));
const icons={file:'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Zm0 0v6h6M8 13h8M8 17h5',bank:'M2 9h20L12 3ZM4 19V11m5 8V11m6 8V11m5 8V11M2 21h20',up:'M12 16V3m-5 5 5-5 5 5M4 14v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5',shield:'M12 2 3 6v5c0 6 5 9 9 11 4-2 9-5 9-11V6Zm-4 9 3 3 5-5'};
const icon=k=>`<svg width="21" height="21" viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[k]}"/></svg>`;
function globe(){
 let curves='';for(let i=0;i<12;i++)curves+='<ellipse cx="262" cy="147" rx="'+(9+i*14)+'" ry="169"/>';
 for(let i=0;i<15;i++){let dy=i*22-154;curves+='<ellipse cx="262" cy="'+(147+dy)+'" rx="'+Math.sqrt(169**2-dy**2)+'" ry="13"/>'}
 return `<svg class="globe" viewBox="0 0 480 250" preserveAspectRatio="xMidYMid slice" fill="none"><g stroke="#66daff" opacity=".22" stroke-width="1" stroke-dasharray="1.7 2.4" transform="rotate(24 262 147)">${curves}</g><path d="M118 167Q218 -10 366 91" stroke="#3ee3fc" stroke-width="2.3" stroke-dasharray="6 6"/><path d="M366 91Q430 94 510 220M118 167Q90 212 134 285" stroke="#27a7ff" stroke-width="1.6"/><g fill="#52e5ff" stroke="#87edff" stroke-opacity=".22" stroke-width="15"><circle cx="118" cy="167" r="6"/><circle cx="366" cy="91" r="6"/></g><g font-family="Segoe UI, Arial" font-size="14" fill="white" font-weight="600"><text x="95" y="202">Panipat</text><text x="343" y="63">Dubai</text></g><g transform="translate(211 22) rotate(-9 29 29)"><rect x="0" y="0" width="58" height="58" rx="17" fill="white"/><path d="m13 26 33-13-11 33-8-12z" fill="#00baf2"/><path d="m27 34 19-21-25 17z" fill="#063b85"/></g></svg>`
}
const orig='TX-73 covers the yellow cushions. The indigo runners will be paid next Friday.';
const notes={original:orig,mixed:'TX-73 se peele cushion ka payment ho gaya. Indigo runners ka paisa agle hafte aayega.',vague:'Thank you, TX-73 has gone through. Please confirm receipt.',conflict:'TX-73 covers the indigo runners. We will pay for the cushions next week.'};
const fields={invoice:{number:'Invoice number',bill:'Shipping bill (optional)',buyer:'Buyer',description:'Goods description',currency:'Currency',amount:'Invoice total',terms:'Fee clause'},bank:{ref:'Transfer reference',payer:'Remitter',currency:'Currency',gross:'Gross sent',fee:'Documented charges',net:'Net credited'}};
const m=(v,c='USD')=>(!v&&v!==0)||!Number.isFinite(+v)?'Check amount':(c==='USD'?'$':esc(c)+' ')+Number(v).toLocaleString('en-US',{maximumFractionDigits:2});
let twin=false,docs=[],bank=null,note='',demo=false,phase=0,guess='',result=null,ai=true,jev=false,available=false,controls={},ticketFile=null,stage=0,blocked=false,pickKind,toastTimer,matching=0,reviewed=false,replyText='',allocated=0,busy=false;
const button=(text,act,style='',disabled=false)=>`<button data-action="${act}" class="${style}" ${disabled?'disabled':''}>${text}</button>`;
const badge=(s,t='')=>`<span class="badge ${t}">${s}</span>`;
function tell(s){clearTimeout(toastTimer);$('toast').textContent=s;$('toast').hidden=false;toastTimer=setTimeout(()=>$('toast').hidden=true,4300)}
function modal(title,content){$('modalTitle').textContent=title;$('content').innerHTML=content;$('modal').showModal()}
async function api(path,body,blob=false){
 const options=body===undefined?{}:{method:'POST',headers:{'X-Flow':'1'},body:body instanceof FormData?body:JSON.stringify(body)};
 if(options.headers&&!(body instanceof FormData))options.headers['Content-Type']='application/json';
 let r;try{r=await fetch('/api/'+path,options)}catch{throw Error('The local server is unavailable. Start Paytm Flow again.')}
 if(!r.ok)throw Error((await r.json().catch(()=>({}))).error||'Please check the input.');
 return blob?r.blob():r.json()
}
async function wait(text,fn){if(busy)return;busy=true;$('busyLabel').textContent=text;$('busy').hidden=false;try{await fn()}catch(e){tell(e.message)}finally{$('busy').hidden=true;busy=false}}
function change(){result=null;matching++;reviewed=false}
function move(n){phase=n;draw();window.scrollTo(0,0)}
function blank(){twin=false;docs=[];bank=null;note='';demo=false;replyText='';ai=true;jev=false;controls={};change();stage=0;blocked=false;guess='';if(ticketFile)URL.revokeObjectURL(ticketFile);ticketFile=null;move(0)}
function heading(k,h,side=''){return `<div class="spread head"><div><div class="k">${k}</div><h1>${h}</h1></div>${side}</div>`}
function draw(){
 $('steps').innerHTML=['Documents','Reconcile','Summary'].map((s,i)=>`<div class="step ${phase===i?'on':phase>i?'done':''}"><i>${phase>i?'✓':i+1}</i><b>${s}</b></div>`).join('<em></em>');
 $('screen').innerHTML=[uploadView,reviewView,summary][phase]();
}
function fileCard(doc,i){
 const f=doc.fields,b=i==='bank',label=b?f.ref:f.number,price=m(b?f.net:f.amount,f.currency);
 return `<div class="file"><span class="round">${icon(b?'bank':'file')}</span><div class="desc"><strong>${esc(label||doc.name)}</strong><small>${esc((b?f.payer:f.description)||doc.name)} · ${esc(doc.method)}</small></div><b>${price}</b>${button('Review','edit-'+i,'quiet')}${phase===0?button('×','remove-'+i,'small'):''}</div>`
}
function drop(kind){
 const b=kind==='bank',has=b?!!bank:docs.length>0;
 return `<section class="card" data-drop="${kind}"><div class="spread"><h2>${b?'Bank advice':'Commercial invoices'}</h2>${badge(b?(bank?'1 attached':'1 required'):docs.length+' / 6',has?'ok':'')}</div>
 ${b?(bank?fileCard(bank,'bank'):''):docs.map(fileCard).join('')}
 ${has?`<div class="spread mt">${button(b?'Replace bank advice':'+ Add invoice','pick-'+kind,'small',!b&&docs.length>=6)}<small>Drop files here</small></div>`:`<button class="drop" data-action="pick-${kind}"><span class="round">${icon(b?'bank':'file')}</span>${b?'Upload transfer advice':'Upload one or more invoices'}<small>${b?'One incoming credit with a reference':'One invoice per file'} · 10 MB max</small></button>`}
 </section>`
}
function uploadView(){
 const empty=!docs.length&&!bank;
 return (empty?`<div class="hero"><div class="text"><div class="k">Paytm for Business &nbsp; / &nbsp; Export collections</div><h1>Which shipment did they pay for?</h1><p>Match a credit to an invoice, explain fees and see what’s still due.</p><div class="row">${button('Try the $1,165 challenge &nbsp; →','demo','light')}${button('Equal-invoice test','twin','light')}</div></div>${globe()}</div>`:heading(demo?'Meera Textiles · Panipat to Dubai':'Export collections',demo?twin?'Same buyer. Two $1,200 invoices.':'One credit. Which invoice?':'Check your documents',button('Start over','blank','small')))+
 `<div class="grid">${drop('invoice')}${drop('bank')}</div>
 ${empty?`<div class="bottom spread"><div class="row">${icon('shield')}<div><h3>Read locally on this computer</h3><small>PDF, PNG, JPG, WebP, TXT or one-record CSV. Scans use local OCR.</small></div></div>${button('Get sample files','samples','small')}</div>`:`
 <div class="bottom"><div class="spread"><div><h3>${demo?twin?'Which shipment? Only the buyer can clarify.':'Choose before seeing the buyer’s message':'Buyer’s transfer note'}</h3><small>${demo?twin?'Give the same bank record two different answers. Only the words change.':'Your guess does not change the records. Both invoices are open.':'Include the transfer reference and the goods already paid for.'}</small></div>${demo?badge('Fictional order · External wire'):button('Read a note','pick-note','small')}</div>
 ${demo?`<div class="row mt">${docs.map((d,i)=>button(esc(d.fields.number)+' · '+m(d.fields.amount,d.fields.currency),'guess-'+i,'small')).join('')}${button('Ask for evidence →','guess-?','primary')}</div>`:`<textarea aria-label="Buyer note" id="buyerNote" maxlength="650" placeholder="TX-73 covers the yellow cushions. The runners will be paid next Friday.">${esc(note)}</textarea>
 <div class="spread mt"><small>Review extracted amounts and names. Use records you have permission to process.</small>${button('Reconcile payment →','go','primary',!docs.length||!bank)}</div>`}
 </div>`}
 <div class="spread"><small>${empty?'Use redacted records. No bank login required.':'The model uses your confirmed fields. Check scanned text before approving.'}</small>${!empty?button('Sample files','samples','quiet'):''}</div>`
}
function edit(i){
 const d=i==='bank'?bank:docs[i];
 modal('Review '+(d.kind==='bank'?'bank advice':'invoice'),`<div class="mt small sub break">${esc(d.name)} · ${esc(d.method)}</div>
 <details><summary>Inspect extracted source text</summary><pre>${esc(d.text)}</pre></details>
 ${d.multipleCurrencies?'<div class="hint">More than one currency detected. Use the amounts in a single original currency before conversion.</div>':''}
 <div class="fields">${Object.entries(fields[d.kind]).map(([k,l])=>`<label class="field ${['description','terms'].includes(k)?'span':''}">${l}<input id="field-${k}" maxlength="280" value="${esc(d.fields[k])}"></label>`).join('')}</div>
 <small>Check against the source. Blank fees stay unknown. Enter 0 only if documented.</small>
 ${button('Save reviewed fields','save-'+i,'primary full mt')}`)
}
function payload(){
 const b={...bank.fields},list=docs.map(d=>({...d.fields}));
 if(controls.fee)b.fee='';
 if(controls.payer)b.payer='Meridian Group Inc.';
 if(controls.term)for(const r of list)r.terms=controls.term==='buyer'?'The buyer guarantees full net receipt.':'';
 return {bank:b,invoices:list,note,reply:replyText,ai,jev,consent:jev}
}
function labelCheck(key,text,on){return `<label class="check"><input type="checkbox" data-option="${key}" ${on?'checked':''}>${text}</label>`}
function reviewView(){
 const b=payload().bank;
 return heading(demo?'Judge’s choice · '+(guess==='?'?'More evidence':esc(docs[guess]?.fields.number)):'Incoming credit · '+esc(b.ref),'Follow the evidence',button('← Documents','back','small'))+`
 <div class="grid"><div class="card">
 <div class="spread"><h2>Buyer’s message</h2>${button('Upload note','pick-note','quiet')}</div>
 ${demo?`<div class="inline mb">${Object.keys(notes).map(k=>button(({original:twin?'Cushions':'Original',mixed:'Hinglish',vague:'Vague',conflict:twin?'Indigo':'Conflicting'})[k],'note-'+k,'small')).join('')}</div>`:''}
 <textarea maxlength="650" id="buyerNote" aria-label="Buyer note" placeholder="Include reference and paid goods">${esc(note)}</textarea>
 ${replyText?`<div class="hint mt8">Reply for ${esc(b.ref)} · ${esc(replyText)} ${button("Remove","forget","quiet")}</div>`:""}
 <div class="spread mt"><h3>Bank advice · ${esc(b.ref)}</h3>${button('Review','edit-bank','quiet')}</div><small>${esc(b.payer)}</small>
 <div class="bar mt8">${[['Gross sent',b.gross],['Fee',b.fee],['Net credit',b.net]].map(([l,v])=>`<div><small>${l}</small><div class="num">${v?m(v,b.currency):'Unknown'}</div></div>`).join('')}</div>
 ${demo?`<div class="inline mb">${labelCheck('fee','Hide fee proof',controls.fee)}${labelCheck('payer','Change payer',controls.payer)}</div>
 <div class="spread line"><h3>Fee clause</h3><select aria-label="Fee clause" id="policy">${[['','Seller bears fees'],['buyer','Buyer guarantees net'],['missing','Missing clause']].map(([v,l])=>`<option value="${v}" ${(controls.term||'')===v?'selected':''}>${l}</option>`).join('')}</select></div>`:''}
 <div class="spread line">${labelCheck('ai','AI matching',ai)}${button('Run check →','match','primary')}</div>
 ${available?button('Optional Jev cross-check','jev','quiet'):''}
 </div><div id="results" class="card" aria-live="polite">${resultView()}</div></div>`
}
function resultView(){
 const r=result;
 if(!r)return '<h2>Ready for review</h2><p class="mt">Run a check to compare the buyer’s wording with the invoice descriptions and the bank advice.</p>'+docs.map(fileCard).join('');
 const {bank:b,invoices:invs}=payload();
 const found=r.candidate!=null?invs[r.candidate]:null;
 return `<div class="spread"><h2>Flow decision</h2>${badge(!ai?'AI off':esc(r.source),'')}</div>
 <div class="result ${r.ready?'ok':'warn'}"><div class="k" style="color:inherit">${esc(r.action)}</div><h2 class="mt8">${esc(r.title)}</h2><p>${esc(r.question)}</p></div>
 ${!r.ready&&r.title==='Which shipment was paid?'?`<label class="field">Buyer’s reply · goods paid now<input id="reply" maxlength="140" placeholder="e.g. yellow cushions"></label>
 <div class="spread mt8">${button('Use reply →','reply','primary small')}${demo?button('Try “yellow cushions”','sampleReply','quiet'):''}</div>`:''}
 ${r.quote?`<p class="s mb">${replyText?'Buyer reply':'Buyer evidence'} &nbsp; <b class="ink">“${esc(r.quote)}”</b></p>`:''}
 ${found&&r.ready?`<div class="line spread"><div><h3>Potential fee follow-up</h3><p>${esc(found.terms||'No bank charge recorded')}</p></div><span class="price">${m(r.follow/100,b.currency)}</span></div>`:''}
 ${invs.map((v,i)=>`<div class="spread line"><div><h3>${esc(v.number)} · ${esc(v.description)}</h3><p>${m(v.amount,v.currency)} · ${r.candidate===i?r.ready?'Proposed match':'Needs proof':'Unallocated'}</p></div>${button('Review','edit-'+i,'quiet')}</div>`).join('')}
 ${r.scores.length?`<details><summary>Why this match?</summary><p class="mt8">The model compares the current payment clause with the goods on each invoice. Amounts are checked separately. Similarity scores are not probabilities.</p>${r.scores.map(({index,similarity})=>`<div class="spread mt8"><span>${esc(invs[index].number)}</span><b>${similarity.toFixed(2)}</b></div><div class="score"><i style="width:${Math.max(0,100*similarity)}%"></i></div>`).join('')}</details>`:''}
 ${r.ready?`<label class="check mt"><input id="accept" type="checkbox"> I checked the source records, payer and fee terms.</label>`:`<div class="spread mt">${button('Copy question','copy','small')}<small>Nothing sent</small></div>`}
 ${button('Confirm & prepare PDF →','approve','primary full mt',true)}`
}
async function check(remote=false){
 if(!bank||!docs.length)return;
 change();jev=remote;const n=matching;
 await wait(remote?'Waiting for Jev…':'Reading the payment evidence…',async()=>{
   const answer=await api('match',payload());
   if(n!==matching)return;
   result=answer;draw()
 })
 if(!result&&phase===1)draw()
}
function summary(){
 const p=payload(),b=p.bank,v=p.invoices[result.candidate],others=p.invoices.filter((_,i)=>i!==result.candidate);
 const lines=others.map(d=>esc(d.number)+' · '+m(d.amount,d.currency)).join(', ')||'None';
 return heading('Merchant confirmation · Bank status pending','Allocation recorded',button('Next receipt','blank','small'))+`
 <div class="grid"><div class="card">
 <div class="spread"><h2>Evidence packet</h2>${badge('Review draft','ok')}</div><div class="cash"><div class="k">${esc(b.ref)} · ${esc(v.number)}</div><div class="price">${m(b.net,b.currency)}</div><small>${esc(b.payer)} · ${esc(v.description)}</small></div>
 <div class="line mt"><h3>Unallocated invoices</h3><p>${lines}</p></div><div class="line"><h3>Fee follow-up · ${m(result.follow/100,b.currency)}</h3><p>${esc(result.question)}</p></div>
 <div class="hint">No filing was sent. Your authorised bank decides the export reporting status. Attach the source documents to this draft.</div>
 ${button('Download review PDF ↓','download','primary full mt')}</div>
 <div class="card">${demo?nextOrder():`<h2>Next steps</h2><p class="mt">Keep the signed terms, transfer advice and invoice with the review. Verify any uncovered balance with the buyer before collection.</p><p class="hint mt">This reference is locked for the current local session. No actual funds moved.</p>${button('Review another receipt','blank','primary mt')}`}</div></div>`
}
function nextOrder(){
 return `<div class="spread"><h2>Meera’s next export</h2>${badge('Payment simulation','warn')}</div>
 <p>Meera last used Paytm for exports 104 days ago. This historical wire came through another provider.</p>
 <div class="spread line mt"><h3>New order · INV-043</h3><b class="price">$900</b></div>
 <p class="s">Saffron table linen · SB-7043 · Seller bears fees</p>
 <label class="field mt">Expected payer<select id="newPayer" ${stage?'disabled':''}><option>Meridian Home LLC</option><option ${blocked?'selected':''}>Meridian Group Inc.</option></select></label>
 <div class="result ${blocked?'warn':'ok'}"><h3>${blocked?'Pause for bank review':['Buyer and order agree','Checkout prepared','Paid · Awaiting settlement','1 returning merchant'][stage]}</h3>
 <p>${blocked?'The names differ. Ask the bank to verify this third-party payer.':['The earlier wire counts as zero Paytm volume.','The buyer checks the invoice and fee clause.','A payment notification alone cannot confirm settlement.','Only the new $900 order counts. The $1,165 historical wire stays outside Paytm.'][stage]}</p></div>
 <div class="spread"><span>Returning merchants</span><span class="price">${stage===3?'1':'0'}</span></div>
 ${button(['Create demo checkout →','Simulate buyer payment →','Simulate verified settlement →','Replay challenge'][stage],'next','primary full mt',blocked)}
 <small class="mt8" style="display:block">No actual bank access, filing, checkout or transfer.</small>`
}
async function readFiles(list,kind){
 if(!list.length)return;
 if(kind==='invoice'&&docs.length+list.length>6)return tell('Up to six invoices at a time.');
 if(kind!=='invoice'&&list.length>1)return tell('Choose a single record.');
 if(demo&&kind!=='note')return tell('Start over before adding your own files to avoid mixing records.');
 await wait('Reading files locally · OCR may take a few seconds…',async()=>{
  const results=[];
  for(const f of list){const body=new FormData();body.append('file',f);results.push(await api('read/'+kind,body))}
  replyText='';if(kind==='note')note=results[0].text.slice(0,650);
  else if(kind==='bank')bank=results[0];
  else docs.push(...results);
  change();draw();tell('Read locally. Review extracted fields before approval.')
 })
}
function guide(){modal('How Paytm Flow works',`<p class="mt">Start with the example or add invoices, one transfer advice and a buyer note. The note should name the transfer and the goods paid now. Use the same currency throughout.</p>
 <div class="line mt"><h3>1 · Review sources</h3><p>Open Review to check every field and extracted text. Single-document files work best. Multi-credit statements, FX and partial or bundled payments require separate review.</p></div>
 <div class="line"><h3>2 · Get a recommendation</h3><p>Local MiniLM interprets the product description. Code checks references, amounts, payer and fees. This demonstration can make errors. Ask for proof when needed.</p></div>
 <div class="line"><h3>3 · Confirm and export</h3><p>Download the decision as a draft PDF. No real transaction is made. The example includes a simulated next order.</p></div><div class="hint">Records stay on this computer by default. The session uses temporary memory. Clear it after a demo. Hosted Jev is ${available?'available with separate consent':'off'}.</div>`)}
async function loadDemo(equal=false){
 await wait('Extracting three example PDFs…',async()=>{
  const rows=await api(equal?'demo?twin=1':'demo',{});blank();demo=true;twin=equal;docs=rows.slice(0,2);bank=rows[2];note=equal?notes.vague:orig;draw()
 })
}
async function action(key){
 const [name,i]=key.split('-');
 if(name==='guide')return guide();
 if(name==='close')return $('modal').close();
 if(name==='demo')return loadDemo();
 if(name==='twin')return loadDemo(true);
 if(name==='blank')return blank();
 if(name==='reset')return modal('Clear this session?',`<p class="mt">Forget documents, decisions and the duplicate check for this browser session. Your original files and downloads stay on the computer.</p>${button('Clear session','clear','primary full mt')}`);
 if(name==='clear'){$('modal').close();await api('reset',{});allocated=0;blank();return}
 if(name==='samples')return modal('Download working examples','<p class="mt">Try these same files through the upload boxes. The references and amounts are fictional. Use INV-040 instead of INV-041 for the equal-invoice test.</p>'+['INV-041','INV-042','TX-73','INV-040'].map(k=>'<div class="line mt8"><a download href="/samples/'+k+'.pdf">'+k+'.pdf ↓</a></div>').join('')+'<p>Buyer note</p><div class="hint mt8">'+orig+'</div>');
 if(name==='pick'){pickKind=i;$('upload').multiple=i==='invoice';$('upload').value='';$('upload').click();return}
 if(name==='edit')return edit(i);
 if(name==='save'){
  const d=i==='bank'?bank:docs[i];for(const k of Object.keys(fields[d.kind])){let v=$('field-'+k).value.trim();d.fields[k]=k==='currency'?v.toUpperCase():v}
  controls={};replyText='';change();$('modal').close();draw();if(phase===1)await check();return
 }
 if(name==='remove'){replyText='';if(i==='bank')bank=null;else docs.splice(+i,1);demo=false;change();draw();return}
 if(name==='back'){change();move(0);return}
 if(name==='guess'||name==='go'){replyText='';guess=i||'?';move(1);return check()}
 if(name==='forget'){replyText='';return check()}
 if(name==='match')return check();
 if(name==='note'){replyText='';note=notes[i];return check()}
 if(name==='sampleReply'||name==='reply'){
   const answer=name==='reply'?$('reply').value.trim():'yellow cushions';if(!answer)return tell('Enter a buyer response first.');
   replyText=answer;return check()
 }
 if(name==='copy'){try{await navigator.clipboard.writeText(result.question);tell('Question copied. Nothing was sent.')}catch{modal('Copy question','<textarea readonly>'+esc(result.question)+'</textarea>')}return}
 if(name==='jev')return modal('Send text to TypeSafe?',`<p class="mt">This optional second check sends the buyer note, transfer reference, product descriptions and selected fee term to TypeSafe. Only use approved synthetic text. An API charge may apply. Uploaded documents stay local.</p>${button('Send for one Jev check','send','primary full mt')}`);
 if(name==='send'){$('modal').close();return check(true)}
 if(name==='approve'&&result?.ready&&$('accept').checked){await wait('Preparing the evidence packet…',async()=>{
   ticketFile=URL.createObjectURL(await api('approve',{ticket:result.ticket},true));allocated++;move(2)
 });return}
 if(name==='download'){const a=document.createElement('a');a.href=ticketFile;a.download='Flow-Review.pdf';a.click();return}
 if(name==='next'&&!blocked){if(stage===3){await api('reset',{});allocated=0;return loadDemo(twin)}stage++;draw()}
}
document.addEventListener('click',e=>{const b=e.target.closest('[data-action]');if(b&&!busy)action(b.dataset.action).catch(err=>tell(err.message))});
document.addEventListener('input',e=>{if(e.target.id==='buyerNote'){note=e.target.value;change();if(phase===1)$('results').innerHTML=resultView()}});
document.addEventListener('change',async e=>{
 const t=e.target;
 if(t.id==='upload')await readFiles([...t.files],pickKind);
 if(t.id==='accept')document.querySelector('[data-action=approve]').disabled=!t.checked;
 if(t.dataset.option){if(t.dataset.option==='ai')ai=t.checked;else controls[t.dataset.option]=t.checked;await check()}
 if(t.id==='policy'){controls.term=t.value;await check()}
 if(t.id==='newPayer'){blocked=t.selectedIndex===1;draw()}
});
for(const k of ['dragover','dragleave','drop'])document.addEventListener(k,e=>{
 e.preventDefault();const z=e.target.closest('[data-drop]');if(!z||busy)return;
 z.classList.toggle('drag',k==='dragover');if(k==='drop')readFiles([...e.dataTransfer.files],z.dataset.drop)
});
draw();api('state').then(s=>{available=s.jev;allocated=s.allocated;if(allocated)tell('Earlier receipts are locked. Clear session to replay them.')}).catch(()=>tell('Check the local Flow server.'));
