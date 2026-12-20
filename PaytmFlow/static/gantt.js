'use strict';
// Shared time axis in UTC calendar days. Only numeric positions enter CSS.
function journeyGantt(schedule,today,view='chart'){
 const DAY=86400000;
 const day=s=>{
  if(!/^\d{4}-\d{2}-\d{2}$/.test(s))return null;
  const n=Date.parse(s+'T00:00:00Z');
  return Number.isFinite(n)&&new Date(n).toISOString().slice(0,10)===s?n/DAY:null;
 };
 const format=(style)=>new Intl.DateTimeFormat('en-GB',{timeZone:'UTC',day:'numeric',month:'short',...style});
 const full=format({year:'numeric'}),short=format({});
 const tasks=schedule.tasks||[], alerts=schedule.alerts||[], now=day(today);
 const days=tasks.flatMap(t=>[t.start,t.end,t.plannedStart,t.plannedEnd,t.actual,t.target]).map(day).filter(Number.isFinite);
 let left=days.length?Math.min(...days):now, right=days.length?Math.max(...days):now;
 const span=Math.max(14,right-left);
 if(now!==null&&now>=left-span&&now<=right+span){
  left=Math.min(left,now);
  right=Math.max(right,now);
 }
 // Five equally spaced ticks, even over very long horizons.
 const step=Math.max(1,Math.ceil((right-left)/4));
 left-=Math.floor((step*4-(right-left))/2);
 right=left+step*4;
 const pos=n=>((n-left)*100/(right-left)).toFixed(4)+'%';
 const showToday=now!==null&&left<=now&&now<=right;
 const list=view==='list';
 const year=n=>new Date(n*DAY).getUTCFullYear();
 const label=n=>n===null?'':(year(left)===year(right)?short:full).format(n*DAY);
 const range=(a,b)=>a!==null&&b!==null?(a===b?label(a):label(a)+' – '+label(b)):a!==null?'From '+label(a):b!==null?'By '+label(b):'';
 const toggle=(v,text)=>'<button type="button" data-act="jview" data-value="'+v+'" aria-pressed="'+((v==='list')===list)+'">'+text+'</button>';
 const rows=['Shipment','Money'].map(track=>tasks.filter(t=>t.track===track));
 const labels=new Map(rows.flat().map((t,i)=>[t.id,{n:String(i+1).padStart(2,'0'),title:t.title}]));
 const status={done:'Done',blocked:'Blocked',review:'Review',late:'Late',ready:'Ready'};
 const ticks=Array.from({length:5},(_,i)=>'<span>'+esc(label(left+i*step))+'</span>').join('');
 const marker=showToday?'<i class="pg-today" style="left:'+pos(now)+'"></i>':'';
 function band(start,end,kind){
  const a=start??end,b=end??start;
  if(a===null||b<a)return '';
  if(a===b)return '<i class="'+kind+' pg-point" style="left:'+pos(a)+'"></i>';
  return '<i class="'+kind+'" style="left:'+pos(a)+';width:'+pos(left+b-a)+'"></i>';
 }
 function row(t){
  const key=Object.hasOwn(status,t.status)?t.status:'review';
  const dep=(t.deps||[]).map(id=>labels.get(id)||{n:'?',title:id});
  const s=day(t.start),e=day(t.end),a=day(t.actual),p=day(t.plannedStart),q=day(t.plannedEnd),target=day(t.target);
  const baseline=range(p,q),dates=range(s,e),shift=Number.isInteger(t.shift)&&t.shift>0?'+'+t.shift+'d':'';
  const empty=t.auto?'Awaiting record':'Set dates';
  const needs=dep.length?'After '+dep.map(d=>d.title).join(', '):'';
  const owner=t.owner||'Unassigned';
  const extra=[baseline&&baseline!==dates?'Original plan · '+baseline:'',needs,...(t.reasons||[])].filter(Boolean);
  const onTarget=target!==null&&target===s&&target===e;
  const fixed=target===null||onTarget?'':'Target '+label(target);
  const shown=onTarget?'Due '+label(target):dates||(!fixed&&a===null?(key==='done'?'Date unavailable':empty):'');
  const actual=a!==null?'Recorded '+label(a):'';
  const late=t.late&&key!=='late';
  const description=[t.title,owner,status[key],shown,fixed,actual,late?'Late':'',...extra].filter(Boolean).map(x=>x.replace(/\.$/, '')).join('. ');
  const labelBox='<span class="pg-who"><span class="pg-num">'+labels.get(t.id).n+'</span><span><strong>'+esc(t.title)+'</strong><small>'+esc(owner)+
    (!list&&dep.length?' · After '+dep.map(d=>d.n).join(', '):'')+'</small></span></span>';
  const dateBox='<span class="pg-dates">'+esc(shown)+(shift?' <b>'+esc(shift)+'</b>':'')+(late?' <b>Late</b>':'')+
    (fixed?'<span>'+esc(fixed)+'</span>':'')+(actual?'<small>'+esc(actual)+'</small>':'')+'</span>';
  const chart='<span class="pg-track" aria-hidden="true">'+marker+
    (baseline&&baseline!==dates?band(p,q,'pg-base'):'')+band(s,e,'pg-bar')+(fixed?band(target,target,'pg-limit'):'')+band(a,a,'pg-event')+'</span>';
  const info='<span class="pg-context">'+extra.map(x=>'<small>'+esc(x)+'</small>').join('')+'</span>';
  return '<button type="button" class="pg-line pg-'+key+'" data-act="jtask" data-value="'+esc(t.id)+'" aria-label="'+esc(description)+'" title="'+esc(description)+'">'+
   labelBox+(list?info:chart)+dateBox+'<span class="pg-state">'+status[key]+'</span></button>';
 }
 const groups=rows.map((group,i)=>{
  if(!group.length)return '';
  const label=i?'Money':'Shipment';
  return '<section class="pg-group" aria-label="'+label+'"><div class="pg-head"><h3>'+label+' <span>'+group.filter(t=>t.status==='done').length+' of '+group.length+'</span></h3>'+
   (list?'<span class="pg-col">Dependencies &amp; checks</span>':'<span class="pg-axis" aria-hidden="true">'+ticks+'</span>')+
   '<span class="pg-col">Dates</span><span class="pg-col">Status</span></div>'+group.map(row).join('')+'</section>';
 }).join('');
 const legend=list?'':'<div class="pg-key"><span><i class="pg-bar"></i>Schedule</span><span><i class="pg-point pg-bar"></i>Milestone</span>'+
  (tasks.some(t=>t.plannedStart&&t.plannedStart!==t.start||t.plannedEnd&&t.plannedEnd!==t.end)?'<span><i class="pg-base"></i>Original plan</span>':'')+
  (tasks.some(t=>t.target&&(t.target!==t.start||t.target!==t.end))?'<span><i class="pg-limit"></i>Target</span>':'')+
  '<span><i class="pg-event"></i>Recorded</span>'+(showToday?'<span><i class="pg-today"></i>Today · '+esc(full.format(now*DAY))+'</span>':'')+'</div>';
 const warnings=alerts.length?'<details class="pg-warnings"><summary>'+alerts.length+' schedule alert'+(alerts.length===1?'':'s')+'</summary><ul>'+alerts.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul></details>':'';
 return '<section class="pg-schedule'+(list?' pg-list':'')+'" aria-label="Order timeline"><div class="pg-top"><div><h2>Export timeline</h2>'+
  '<small>'+esc(schedule.done)+' of '+esc(schedule.total)+' complete · Open a task for dates and evidence.</small></div>'+
  '<div role="group" aria-label="Timeline view">'+toggle('chart','Gantt')+toggle('list','List')+'</div></div>'+warnings+legend+groups+'</section>';
}
