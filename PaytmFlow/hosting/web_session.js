'use strict';
// Serialize updates for this tab. Reloads can change Vercel workers at any time.
const flowFetch = (()=>{
  let queue = Promise.resolve();
  async function run(url, options) {
    const req = new Request(url,options);
    const path = new URL(req.url);
    if (path.origin !== location.origin || !/^\/(desk|api)\//.test(path.pathname)) throw Error('Invalid workspace request.');
    const key = path.pathname.startsWith('/desk/') ? 'flow.desk.v1' : 'flow.classic.v1';
    const body = await req.arrayBuffer();
    const prior = sessionStorage.getItem(key) || '';
    if (prior.length + body.byteLength + 1 > 4240000) throw Error('Choose a smaller file or clear pending extracts in Data & privacy.');
    const headers = new Headers(req.headers);
    headers.set('X-Flow-Verb',req.method);
    headers.set('X-Flow','1');
    const res = await fetch(url,{method:'POST',headers,body:new Blob([prior,'\n',body]),mode:'same-origin',cache:'no-store',redirect:'error'});
    if (!res.ok || !res.headers.has('X-Flow-Session')) {
      if (res.status===409 && (await res.clone().json().catch(()=>({}))).expired) {
        if (confirm('The browser cookie for this temporary tab has changed. Discard the inaccessible demo session and start over?')) {
          sessionStorage.removeItem(key);
          location.reload();
        }
      }
      return res;
    }
    const bytes = new Uint8Array(await res.arrayBuffer());
    const sep = bytes.indexOf(10);
    if (sep<1) throw Error('The workspace update was interrupted. Please retry.');
    sessionStorage.setItem(key,new TextDecoder().decode(bytes.subarray(0,sep)));
    return new Response(bytes.subarray(sep+1),{headers:res.headers,status:res.status});
  }
  return (url,options={})=>{
    const task = queue.then(()=>run(url,options));
    queue = task.catch(()=>{});
    return task;
  };
})();
document.addEventListener('click',async event=>{
  const link = event.target.closest('a[href^="/desk/"]');
  if (!link) return;
  event.preventDefault();
  try {
    const r=await flowFetch(link.href);
    if (!r.ok) throw Error((await r.json().catch(()=>({}))).error || 'Could not download the file.');
    const file=document.createElement('a');
    file.href=URL.createObjectURL(await r.blob());
    file.download=(r.headers.get('content-disposition')||'').match(/filename="?([^";]+)/i)?.[1]||'Paytm-Flow.pdf';
    file.click();
    setTimeout(()=>URL.revokeObjectURL(file.href),60000);
  } catch (error) { window.alert(error.message); }
},true);
