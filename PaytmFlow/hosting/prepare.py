"""Prepare an allowlisted Vercel project from the current demo source, leaving the laptop unchanged."""
from pathlib import Path
import json, shutil, sys, re

HERE=Path(__file__).resolve().parent
SRC=HERE.parent
OUT=SRC.parent/'output'/'paytm-flow-congnivista'
OUT.mkdir(parents=True,exist_ok=True)
expected=set()

def put(name,content):
    expected.add(name)
    dest=OUT/name
    dest.parent.mkdir(exist_ok=True, parents=True)
    if isinstance(content,Path):shutil.copyfile(content,dest)
    else:dest.write_text(content,encoding='utf8',newline='\n')

def update(name,fixes):
    f=OUT/name
    data=f.read_text(encoding='utf-8')
    for old,new in fixes:
        if old not in data:raise RuntimeError('Source changed: '+name+' '+old[:55])
        data=data.replace(old,new)
    put(name,data)

for mod in ('app benchmark deal_review deals decision desk documents encoder engine intake journey journey_schedule ledger '
            'order_model orders outcomes paper paytm_bridge paytm_status preflight profit_math replay route_rules vault voice').split():
    put(mod+'.py',SRC/(mod+'.py'))
put('web_session.py',HERE/'web_session.py')
update('voice.py',[('from voice_key import get_key','import os\n\ndef get_key():\n    return os.environ.get("GEMINI_API_KEY","").strip()')])
put('static/web_session.js',HERE/'web_session.js')
for name in ('model/LICENSE model/README.md model/config.json model/tokenizer.json '
             'evidence/knine.json samples/INV-040.pdf samples/INV-041.pdf samples/INV-042.pdf samples/TX-73.pdf '
             'samples/SB-7042.txt samples/invoices.csv samples/credits.csv samples/charges.txt').split():put(name,SRC/name)
for name in ('controls.js deals.js desk.css desk.html desk.js flow.css flow.js gantt.css gantt.js index.html journey.css '
             'journey.js mark.svg orders.css orders.js paytm.css paytm.js practice-order.wav voice.css voice.js voyage.svg '
             'workspace.css workspace.js').split():put('static/'+name,SRC/'static'/name)
# Store the four byte planes of the original model losslessly to fit the Python function.
import zlib
weights=(SRC/'model/model.safetensors').read_bytes()
expected.add('model/weights.bin')
(OUT/'model/weights.bin').write_bytes(zlib.compress(b''.join(weights[n::4] for n in range(4)),3))
update('encoder.py',[
    ('from safetensors.numpy import load_file','from safetensors.numpy import load\nimport zlib'),
    ("    return tokenizer,load_file(str(BASE/'model.safetensors'))", """    planes=zlib.decompress((BASE/'weights.bin').read_bytes())
    original=np.frombuffer(planes,dtype=np.uint8).reshape(4,-1).T.tobytes()
    return tokenizer,load(original)""")])
put('requirements.txt',"""Flask==3.1.3
numpy==2.4.6
pillow==13.0.0
cryptography==51.0.1
pypdfium2==5.15.2
reportlab==5.1.3
tokenizers==1.0.0
safetensors==0.8.0
threadpoolctl==3.8.0
paytmchecksum==1.7.0
pycryptodome==3.23.0
tesserocr==2.13.0
tessdata-eng==1.0.0
""")
put('.python-version','3.12\n')
put('vercel.json',json.dumps({'$schema':'https://openapi.vercel.sh/vercel.json','framework':'flask'},indent=2)+'\n')
put('.vercelignore','**/__pycache__/**\n.env*\n*.sqlite*\n*.dpapi\n*.pyc\n')
a=(SRC/'app.py').read_text('utf8')
a=a[:a.index("if __name__=='__main__':")]
a=a[:a.index('PORT=int')]+'mutex=threading.RLock()\n'+a[a.index('samples=['):]
a=a[:a.index('    if request.host!=')]+"""    if not web_session.authorized_host(request.host):abort(403)
    if request.method=='POST' and not web_session.valid_origin(request):abort(403)
web_session.install(app)
"""+a[a.index('@app.after_request'):]
a=a.replace("    if hasattr(g,'sid'):res.set_cookie('flow',g.sid,httponly=True,samesite='Strict')","    res.headers['X-Robots-Tag']='noindex, nofollow'")
put('app.py',a.replace('from waitress import serve','import web_session').replace('Loopback only.','Temporary Vercel demo.'))
update('desk.py',[
    ("        path.mkdir(exist_ok=True,parents=True)\n        g.conn=sqlite3.connect(path/'desk.sqlite',timeout=25)","        g.conn=sqlite3.connect(':memory:')"),
    ("    key=request.cookies.get('flow_desk','')\n    g.device=key if re.fullmatch('[a-f0-9]{48}',key) else secrets.token_hex(24)\n",""),
    ("    if hasattr(g,'device') and (request.cookies.get('flow_desk')!=g.device or request.endpoint=='desk.state'):\n        response.set_cookie('flow_desk',g.device,max_age=30*86400,httponly=True,samesite='Strict')\n",""),
    ("g.unlock,httponly=True","g.unlock,secure=True,httponly=True"),
    ('time.monotonic()', 'time.time()')])
update('orders.py',[('time.monotonic()', 'time.time()')])
d=(SRC/'documents.py').read_text('utf8')
d=d[:d.index('@functools.lru_cache')]+"""def read_image(im):
    if im.width*im.height>22_000_000:
        raise ValueError('Please shrink this image to under 22 megapixels.')
    from tesserocr import PyTessBaseAPI, PSM
    from importlib.metadata import files
    data=next(f.locate() for f in files('tessdata-eng') if f.name=='eng.traineddata')
    im=ImageOps.exif_transpose(im).convert('RGB')
    im.thumbnail((1950,1950))
    with PyTessBaseAPI(path=str(data.parent),lang='eng',psm=PSM.AUTO) as reader:
        reader.SetImage(im)
        return reader.GetUTF8Text().strip()

"""+d[d.index('def read_pdf'):]
put('documents.py',d.replace('10*1024**2','2800000').replace('10 MB','2.8 MB').replace('Image OCR','English OCR'))
for name in ['desk.html','index.html']:
    update('static/'+name,[('</head>','<script src="/static/web_session.js"></script></head>')])
update('static/desk.js',[
    ("fetch('/desk/","flowFetch('/desk/"),
    ("new URLSearchParams(location.search).get('practice') === '1'","new URLSearchParams(location.search).get('practice') !== '0'"),
    ('Local workspace','Temporary demo'),
    ('10485760','2800000'),
    ('Start the local server and retry.', 'Check your connection and retry.'),
    ('Reopen the local Flow server and try again.', 'Refresh the demo and try again.'),
    ('Select or drop files below. Use redacted data. Extracted text and fields are saved on this computer when you create a review.', 'Use fictional documents only. Files are processed on Vercel. This demo stores results for this tab.'),
    ("Saved extracts are encrypted on this computer.", "Temporary extracts are encrypted in this tab."),
    ('PDF, JPG, PNG, WebP, TXT or CSV','PDF, JPG, PNG, WebP, TXT or CSV · English OCR')])
update('static/workspace.js',[
    ('Speak or paste the order. Flow checks who will pay, when it’s due and who covers bank fees.', 'Check who will pay, when it’s due and who covers bank fees. Use fictional data only.'),
    ('Practice uses a fictional order. Choose My uploads to work with your own documents.', 'Hackathon demo · Processed on Vercel. Use fictional data only. Records last for this tab.'),
    ('My uploads · Verify the original documents before approving.', 'My uploads · Demo files only. Processed on Vercel for this tab.')])
update('static/flow.js',[("fetch('/api/", "flowFetch('/api/"),
    ('Read locally on this computer','Processed on Vercel · Fictional files only'),
    ('Records stay on this computer by default. The session uses temporary memory.', 'Cloud demo. Fictional data only. Session data is temporary in this tab.'),
    ('The local server is unavailable. Start Paytm Flow again.', 'The service is unavailable. Retry in a moment.')])
update('static/controls.js',[
    ('Keep this browser profile','Temporary web demo'),
    ('Access depends on the workspace cookie. It expires after 30 days without returning. Clearing cookies loses access to the records on disk.', 'This demo uses a temporary workspace cookie and tab storage. Closing the tab or clearing site data can erase your work.'),
    ('Use fictional or redacted records with permission. Flow processes files on this computer and saves extracted text, corrections, confirmation history and drafts.', 'Use fictional records only. Vercel processes your requests. The tab holds an encrypted copy of the extracted records and drafts. This is a demonstration, with no durable ledger or recovery service.'),
    ('Encrypted on this computer','Temporary web demo')])
for f in (OUT/'static').glob('*.js'):
    data=f.read_text('utf8')
    for old,new in [('10 MB','2.8 MB'),('Read locally.', 'Read on Vercel.'),(' locally…','…'),('Reading files locally','Reading files'),('Reading the document on this computer','Reading the document'),('Local MiniLM','MiniLM'),('local ledger','demo ledger')]:
        data=data.replace(old,new)
    put('static/'+f.name,data)
update('static/voice.js',[
    ("if (!data.configured) return show('offline','Voice typing needs a Gemini key on this computer. You can still type your order.',true);",
     """if (!data.configured && practiceClip) {
        wav = new Blob([]);
        audio.src = '/static/practice-order.wav';
        get('#fv-title').textContent = 'Meera’s sample order';
        show('review','Prepared English transcript · Live Gemini is off for this deployment.');
        get('.fv-review label').textContent = 'Review the sample transcript';
        get('#fv-privacy').hidden = false;
        get('#fv-privacy').textContent = 'Fictional Hindi-English voice note · 19 seconds';
        again.hidden = append.hidden = true;
        draft.value = field.id === 'orderText' ? orderDesk.example : '';
        use.textContent = original.trim() ? 'Replace existing text' : 'Use text';
        return;
      }
      if (!data.configured) return show('offline','Live Gemini is off for this web demo. Type or paste your example, or use the sample voice note on Overview.',true);""")])
unexpected=[p for p in OUT.rglob('*') if '.vercel' not in p.parts and p.is_file() and p.relative_to(OUT).as_posix() not in expected and p.name!='.gitignore' and '__pycache__' not in p.parts]
if unexpected:raise ValueError('Unexpected files in staging: '+str(unexpected))
print('Verified',len(expected),'files in',OUT)
