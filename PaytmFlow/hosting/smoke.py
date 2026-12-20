"""Exercise the hosted transport locally or against a Vercel deployment with fictional data."""
import sys, json, urllib.request, urllib.error, http.cookiejar, secrets
from pathlib import Path
local=len(sys.argv)==1
host='https://trial.vercel.app' if local else sys.argv[1].rstrip('/')
if local:
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'output'/'paytm-flow-congnivista'))
    from app import app
    app.testing=True
client=app.test_client() if local else urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def req(path,data=None,headers={}):
    if local:
        r=client.open(path,method='GET' if data is None else 'POST',headers=headers,base_url=host,data=data)
        return r.status_code,r.data,r.headers
    try:
        with client.open(urllib.request.Request(host+path,data=data,headers=headers),timeout=55) as r:
            return r.status,r.read(),r.headers
    except urllib.error.HTTPError as e:return e.code,e.read(),e.headers

token=b''
def api(p,x=None,err=200,file=None):
    global token
    hdr={'Origin':host,'X-Flow':'1','X-Flow-Verb':'GET' if x is None and file is None else 'POST'}
    if file:
        boundary=secrets.token_hex(14)
        hdr['Content-Type']='multipart/form-data; boundary='+boundary
        source=Path(__file__).resolve().parents[1]/'samples'/file
        data=(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{file}"\r\nContent-Type: application/octet-stream\r\n\r\n').encode()+source.read_bytes()+f'\r\n--{boundary}--\r\n'.encode()
    else:
        data=b'' if x is None else json.dumps(x).encode()
        if data:hdr['Content-Type']='application/json'
    status,raw,h=req('/desk/'+p,token+b'\n'+data,hdr)
    assert status==err, (p,status,raw[:160])
    if status==200:
        assert h.get('X-Flow-Session')=='1',(p,raw[:110])
        token,raw=raw.split(b'\n',1)
    return json.loads(raw) if 'json' in h.get('Content-Type','') else raw
status,html,_=req('/')
print(host, status, len(html),flush=True)
assert status==200 and b'web_session.js' in html,html[:80]
assert req('/static/web_session.js')[0]==200
assert req('/classic')[0]==200
assert req('/desk/profile')[0]==403
assert req('/desk/profile',b'\n',{'X-Flow':'1','Origin':'https://example.invalid','X-Flow-Verb':'GET'})[0]==403
assert req('/api/voice/status')[0]==200
print('Profile',api('profile'),flush=True)
assert len(api('state/public')['rows'])==360
assert api('state/demo')['rows']==[]
base='orders/demo/'
read=api(base+'read',dict(message=api('orders/demo')['example']))
q=api(base+'check',dict(token=read['token'],terms=read['analysis']['fields'],invoice=read['invoice']['fields'],reason=''))
assert q['ready'] and len(q['checks'])==9,q['issues']
print('9/9 preflight passed',flush=True)
o=api(base+'confirm',dict(confirm=True,**{k:q[k] for k in ['ticket','terms','invoice','reason']}))
ref=o['id']
journey=base+'journey/'+ref
v=api(journey,dict(op='sample',rev=0))
plan=api(journey,dict(op='apply',rev=0,ticket=v['ticket'],confirm=True))
assert plan['plan']['facts']['incoterm']=='DAP'
def save(op,**kwargs):
    path=base+'deal/'+ref
    st=api(path)
    return api(path,dict(rev=st['rev'],version=st['version'],op=op,confirm=True,**kwargs))
save('baseline',quote=1,values=dict(base='720.00',freight='150',bank='20',fx='0',other='0',importCost='',source='Fictional comparison Q104'))
save('actual',values=dict(base='720',freight='150',fx='0',other='0',importCost='0',source='Fictional EX-104',currency='USD'))
risk=save('risk',message='Please change DAP Dubai warehouse to DDP Dubai warehouse, same price and deadline.')
assert risk['kind']=='delivery'
save('reply',ticket=risk['token'],text=risk['drafts']['retain'],choice='retain')
docs=api('example',{})
assert api('parse/invoice',file='INV-042.pdf')[0]['sample']
docs[2]['note']=docs[2]['message']
created=api('create',dict(docs=docs,orderId=ref))
case=api('case/demo/'+created['ids'][0])
assert case['number']=='INV-042' and case['result']['ready']
api('edit?mode=demo',dict(op='approve',confirm=True,id=case['id'],rev=case['rev']))
f=api(base+'deal/'+ref)['financials']
assert (f['expectedProfit'],f['actualProfit'],f['unpaid'])==(31000,29500,0),f
assert api(base+'deal-pdf/'+ref).startswith(b'%PDF')
assert api('state/private')['rows']==[]
print('DAP change, draft, upload, INV-042, $310 vs $295, PDF and isolation OK. State bytes',len(token),flush=True)
token2=token
token=b''
assert not api('state/demo')['rows']
token=token2
assert len(api('state/demo')['rows'])==1
if local:
    client=app.test_client()
    assert api('profile',err=409)['expired']
print('Replay + tab separation OK',flush=True)
