"""Paytm Flow. Loopback only. Uploaded documents are processed from memory."""
from pathlib import Path
import secrets, time, threading, io, os
from flask import Flask, jsonify, request, send_file, abort, make_response, g
from werkzeug.exceptions import HTTPException
from waitress import serve
from documents import parse_file
from decision import analyze, ident, has_jev
from paper import packet, ROOT

from desk import bp
from voice import bp as voice_bp
import engine
app=Flask(__name__)
app.register_blueprint(bp)
app.register_blueprint(voice_bp)
app.config.update(MAX_CONTENT_LENGTH=11*1024*1024)
PORT=int(os.environ.get('FLOW_PORT','8797'))
ORIGIN=f'http://127.0.0.1:{PORT}'
sessions={}
mutex=threading.RLock()
samples=['INV-041.pdf','INV-042.pdf','TX-73.pdf']
@app.before_request
def check():
    if request.method not in ('GET','HEAD','POST'):abort(405)
    if request.host!=f'127.0.0.1:{PORT}':abort(403)
    if request.method=='POST' and (request.headers.get('Origin')!=ORIGIN or request.headers.get('X-Flow')!='1'):abort(403)
    if request.path.startswith('/api'):
        sid=request.cookies.get('flow')
        with mutex:
            for key in list(sessions):
                if sessions[key]['expires']<time.monotonic():sessions.pop(key)
            if not sid or sid not in sessions:
                sid=secrets.token_hex(20);g.sid=sid
                sessions[sid]={'used':set(),'review':None,'calls':0}
            g.workspace=sessions[sid]
            g.workspace['expires']=time.monotonic()+3600
@app.after_request
def finish(res):
    if hasattr(g,'sid'):res.set_cookie('flow',g.sid,httponly=True,samesite='Strict')
    res.headers['Cache-Control']='no-store'
    res.headers['Referrer-Policy']='no-referrer'
    res.headers['Cross-Origin-Resource-Policy']='same-origin'
    mic='(self)' if request.endpoint in ('index','classic') else '()'
    res.headers['Permissions-Policy']=f'microphone={mic}, camera=(), geolocation=()'
    res.headers['X-Content-Type-Options']='nosniff'
    res.headers['Content-Security-Policy']="default-src 'self'; img-src 'self' data:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
    return res
@app.errorhandler(Exception)
def fail(e):
    if isinstance(e,HTTPException):
        return jsonify(error={413:'File too large.',423:'Private workspace locked. Unlock it in Data & privacy.',429:'Too many unlock attempts. Try again in a minute.',404:'Record not found. Refresh to load the latest records.'}.get(e.code,'Request unavailable.')),e.code
    if isinstance(e,ValueError):return jsonify(error=str(e)[:175]),400
    return jsonify(error='Unable to read this record. Try a clear, unlocked document or correct the fields.'),400
@app.get('/')
def index():return app.send_static_file('desk.html')
@app.get('/classic')
def classic():return app.send_static_file('index.html')
@app.get('/api/state')
def state():return jsonify(jev=has_jev(),allocated=len(g.workspace['used']))
@app.post('/api/reset')
def reset():
    with mutex:g.workspace.update(used=set(),review=None)
    return jsonify(ok=True)
@app.get('/samples/<name>')
def sample(name):
    if name not in samples+['INV-040.pdf','SB-7042.txt','credits.csv','invoices.csv','charges.txt']:abort(404)
    return send_file(ROOT/'samples'/name,as_attachment=True)
@app.post('/api/demo')
def demo():
    files=(['INV-040.pdf']+samples[1:]) if request.args.get('twin')=='1' else samples
    return jsonify([parse_file('bank' if name.startswith('TX') else 'invoice',name,(ROOT/'samples'/name).read_bytes()) for name in files])
@app.post('/api/read/<kind>')
def upload(kind):
    if kind not in ['invoice','bank','note']:abort(400)
    f=request.files['file']
    return jsonify(parse_file(kind,f.filename,f.read()))
@app.post('/api/match')
def match():
    p=request.get_json()
    if not isinstance(p,dict) or request.content_length>25000:abort(400)
    with mutex:
        w=g.workspace
        w['review']=None
        if p.get('jev'):
            if p.get('consent')!=True or not has_jev() or w['calls']>=20:abort(403)
            w['calls']+=1
    result=analyze(p,w['used'])
    # Classic still requires a full payment. Never let it bypass the desk's
    # additional payer, conflicting terms, amount and product checks.
    if result['ready']:
        note=(p['bank']['ref']+' covers '+p['reply']) if p.get('reply') else p.get('note','')
        docs=[dict(kind='invoice',fields=dict({'bill':'','terms':''},**i),multipleCurrencies=False) for i in p['invoices']]
        docs.append(dict(kind='bank',fields=p['bank'],multipleCurrencies=False))
        checked=engine.decide(docs,note)
        if not checked['ready']:return jsonify(checked)
        if checked['candidate']!=result['candidate'] or checked['follow']!=result['follow']:
            raise ValueError('The two reviews disagree. Check the documents in the main receipt desk.')
    if result['ready']:
        with mutex:
            result['ticket']=secrets.token_urlsafe(22)
            w['review']=(p,result)
    return jsonify(result)
@app.post('/api/approve')
def approve():
    with mutex:
        review=g.workspace['review']
        if not review or review[1]['ticket']!=request.get_json().get('ticket'):raise ValueError('This recommendation expired. Recheck the documents.')
        p,r=review
        key=ident(p['bank']['ref'])
        if key in g.workspace['used']:raise ValueError('Receipt already allocated.')
        pdf=packet(p,r)
        g.workspace['used'].add(key)
        g.workspace['review']=None
    return send_file(io.BytesIO(pdf),download_name='Flow-Review.pdf',mimetype='application/pdf',as_attachment=True)
if __name__=='__main__':
    print('Paytm Flow is ready at '+ORIGIN+'  |  Stop with Ctrl+C',flush=True)
    serve(app,host='127.0.0.1',port=PORT,threads=4,max_request_body_size=12*1024**2)
