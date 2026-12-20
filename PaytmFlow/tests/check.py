"""Scripted examples for rehearsal. Not a model-accuracy benchmark."""
from pathlib import Path
import copy,io,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app import app, ORIGIN
from decision import analyze
from documents import parse_file, pdf
from paper import packet

client=app.test_client()
def post(path,**opts):
    return client.post('/api/'+path,base_url=ORIGIN,headers={'Origin':ORIGIN,'X-Flow':'1'},**opts)
def example(twin=False):
    data=post('demo?twin=1' if twin else 'demo').get_json()
    return {'bank':data[-1]['fields'],'invoices':[r['fields'] for r in data[:-1]],'note':'TX-73 covers the yellow cushions. The indigo runners will be paid next Friday.'}
cases=[]
def case(label,answer=None,follow=0,*,bank=None,terms=None,twin=False,**opts):
    p=example(twin)
    if bank:p['bank'].update(bank)
    if terms is not None:p['invoices'][1]['terms']=terms
    p.update(opts)
    r=analyze(p)
    ok=(not r['ready']) if answer is None else (r['ready'] and r['candidate']==answer and r['follow']==follow)
    print('PASS' if ok else 'FAIL',label,'=>',r['title'])
    cases.append(ok)
case('English exact-match trap',1)
case('Hinglish',1,note='TX-73 se peele cushion ka payment ho gaya. Indigo runners ka paisa agle hafte aayega.')
case('Buyer guarantees net',1,3500,terms='The buyer guarantees full net receipt.')
case('Missing fee evidence',bank={'fee':''})
case('Mismatched payer',bank={'payer':'Meridian Group Inc.'})
case('Unclear fee clause',terms='')
case('Unbalanced charge',bank={'fee':'55'})
case('Unrelated reference',note='TX-76 covers the cushions.')
case('AI off',ai=False)
case('Conflict',note='TX-73 covers the indigo runners. We will pay for the yellow cushions next week.')
case('Currency mismatch',bank={'currency':'EUR'})
case('No payment evidence',note='We will pay for the cushions next Friday.')
case('Twin amount no clue',twin=True,note='Thank you, TX-73 has gone through.')
case('Twin amount cushions',1,twin=True,note='Thank you, TX-73 has gone through.',reply='yellow cushions')
case('Twin amount table runners',0,twin=True,note='Thank you, TX-73 has gone through.',reply='indigo runners')
case('Unknown products',twin=True,note='TX-73 covers the ceramic mugs.')
case('No fee',1,bank={'net':'1200.00','fee':'0.00'})
case('Missing gross',bank={'gross':''})
print(f'{sum(cases)}/{len(cases)} designed decision checks')
assert all(cases)
p=example()
for name,kind,key,value in [('TX-73','bank','fee','35.00'),('INV-042','invoice','amount','1200.00')]:
    f=ROOT/'samples'/(name+'.pdf')
    doc=pdf.PdfDocument(str(f))
    buf=io.BytesIO();doc[0].render(scale=1.8).to_pil().save(buf,format='PNG')
    buf.seek(0)
    data=post('read/'+kind,data={'file':(buf,name+'.png')}).get_json()
    print(data['method'],data['fields'])
    assert data['fields'][key]==value
p['invoices'][0].update(number='A-101',description='Blue ceramic bowls',amount='345.67')
p['invoices'][1].update(number='A-104',description='Recycled paper notebooks',amount='345.67')
p['bank'].update(ref='RR-8823',gross='345.67',fee='0.00',net='345.67')
p['note']='RR-8823 covers ceramic bowls.'
assert analyze(p)['candidate']==0 and analyze(p)['ready']
p['note']='RR-8823 covers paper notebooks.'
assert analyze(p)['candidate']==1 and analyze(p)['ready']
p=example(True)
p.update(note='TX-73 went through.',reply='indigo runners')
r=post('match',json=p).get_json()
assert r['ready']
q=post('approve',json={'ticket':r['ticket']})
assert q.status_code==200 and q.data.startswith(b'%PDF')
doc=pdf.PdfDocument(q.data)
text=' '.join(page.get_textpage().get_text_bounded() for page in doc)
assert 'indigo runners' in text and 'INV-040' in text and 'TX-73 went through.' in text
if '--preview' in sys.argv:
    (ROOT.parent/'tmp'/'flow-review.pdf').write_bytes(q.data)
assert post('approve',json={'ticket':r['ticket']}).status_code==400
assert post('match',json=p).get_json()['title']=='Already allocated'
assert post('reset',json={}).status_code==200
assert not client.post('/api/reset',base_url=ORIGIN).status_code==200
print('PASS: alternate goods, OCR, PDF, prior evidence, approval, duplicate, session and origin checks.')
