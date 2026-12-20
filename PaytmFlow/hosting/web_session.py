"""Transport for tab-scoped hackathon data on stateless Flask workers.

A browser session has a secure HttpOnly cookie and a tab-local sealed snapshot.
Only typed rows are restored into a new in-memory SQLite database. No raw
SQLite images, executable serialization or shared filesystem state. This
exercise is replayable by the browser and is never a bank ledger.
"""
import base64
import io
import json
import re
import secrets
import time
import os

from flask import g, request, jsonify, abort
from werkzeug.local import LocalProxy
from werkzeug.wsgi import get_input_stream
from werkzeug.wrappers import Response

import desk
import orders
import vault

MAX_PACKET = 4_240_000
MAX_STATE = 1_250_000
TABLES = ('records','agreements','profile')


def authorized_host(host):
    return bool(re.fullmatch(r'[a-zA-Z0-9-]{1,63}\.vercel\.app',host)) or (
        bool(host) and host in (os.getenv('FLOW_PUBLIC_HOST'),os.getenv('VERCEL_URL'),
                                os.getenv('VERCEL_PROJECT_PRODUCTION_URL')))


def session_route(path):
    return path.startswith('/desk/') or (path.startswith('/api/') and not path.startswith('/api/voice/'))


def valid_origin(req):
    return (authorized_host(req.host) and req.headers.get('Origin') == 'https://' + req.host
            and req.headers.get('X-Flow') == '1')


def wire(wsgi):
    # Fetch sends the previous snapshot first, followed by the original bytes.
    # Check the transport before restoring the actual GET/POST verb.
    def endpoint(env, start):
        if session_route(env['PATH_INFO']):
            from werkzeug.wrappers import Request
            req = Request(env)
            def invalid(code, msg):
                return Response(json.dumps({'error':msg}), status=code,
                                content_type='application/json')(env,start)
            verb = env.get('HTTP_X_FLOW_VERB')
            if req.method != 'POST' or not valid_origin(req) or verb not in ('GET','POST'):
                return invalid(403, 'Open this action from the Paytm Flow tab.')
            raw = get_input_stream(env).read(MAX_PACKET+1)
            if len(raw)>MAX_PACKET:
                return invalid(413,'Choose a smaller file or open a new practice tab.')
            token, sep, data = raw.partition(b'\n')
            if not sep or len(token)>MAX_STATE or (verb=='GET' and data):
                return invalid(400,'Invalid workspace input.')
            env.update({'flow.packet':token,'REQUEST_METHOD':verb,'wsgi.input':io.BytesIO(data),
                        'CONTENT_LENGTH':str(len(data))})
            env.pop('HTTP_TRANSFER_ENCODING',None)
        return wsgi(env,start)
    return endpoint


def load_rows(payload):
    conn=desk.db()
    for table in TABLES:
        n=3 if table=='profile' else 4
        for row in payload.get(table, []):
            if len(row)!=n:abort(400)
            values=[base64.b64decode(v[0],validate=True) if isinstance(v,list) else v for v in row]
            conn.execute('INSERT INTO '+table+' VALUES ('+','.join(['?']*n)+')',values)
    conn.commit()


def snapshot():
    data={}
    if g.get('conn') is not None:
        g.conn.rollback()
        for table in TABLES:
            data[table]=[[[base64.b64encode(v).decode()] if isinstance(v,bytes) else v
                         for v in row] for row in g.conn.execute('SELECT * FROM '+table+' ORDER BY rowid')]
        for name in ('stages','checks'):
            data[name]=[[list(k[1:]),v[0],v[1]] for k,v in getattr(g,name).items() if v[0]>time.time()]
        unlock = g.get('unlock') or vault.lock_id()
        if not g.get('locked') and unlock in g.unlocks:
            device,key,until = g.unlocks[unlock]
            data['unlock']=[unlock,time.time()+until-time.monotonic(),base64.b64encode(key).decode()]
    else:
        data['classic']={**g.workspace,'used':list(g.workspace['used'])}
    return vault.seal(g.packet_key,'tab-v1',data)


def install(app):
    app.wsgi_app=wire(app.wsgi_app)
    desk.staged=LocalProxy(lambda: g.stages)
    orders.cache=LocalProxy(lambda: g.checks)
    vault._sessions=LocalProxy(lambda:g.unlocks)

    @app.before_request
    def hydrate():
        if not session_route(request.path):return
        g.device=request.cookies.get('flow_desk','')
        if not re.fullmatch('[a-f0-9]{48}',g.device):
            g.device=secrets.token_hex(24)
        channel='desk' if request.path.startswith('/desk/') else 'classic'
        g.packet_key=vault.base_key(g.device,'session-v1-'+channel)
        token=request.environ.get('flow.packet')
        try:
            data=vault.unseal(g.packet_key,'tab-v1',token) if token else {}
        except ValueError:
            return jsonify(error='Workspace cookie changed. Open a fresh tab or clear the temporary session.',expired=True),409
        if channel=='classic':
            g.workspace=data.get('classic',{'used':[],'review':None,'calls':0})
            g.workspace['used']=set(g.workspace['used'])
            return
        for name in ('stages','checks'):
            setattr(g,name,{(g.device,*k):(expiry,v) for k,expiry,v in data.get(name,[]) if expiry>time.time()})
        g.unlocks={}
        if data.get('unlock'):
            key,until,secret=data['unlock']
            if until>time.time() and vault.lock_id()==key:
                g.unlocks[key]=(g.device,base64.b64decode(secret),time.monotonic()+until-time.time())
        load_rows(data)

    @app.after_request
    def persist(response):
        if not session_route(request.path) or response.status_code!=200:return response
        token=snapshot()
        if len(token)>MAX_STATE:
            return app.make_response((jsonify(error='Demo tab is full. Clear unsaved extractions or use a fresh tab.'),413))
        response.direct_passthrough=False
        response.set_data(token+b'\n'+response.get_data())
        response.headers['X-Flow-Session']='1'
        response.headers.pop('ETag',None)
        if request.cookies.get('flow_desk')!=g.device:
            response.set_cookie('flow_desk',g.device,secure=True,httponly=True,samesite='Strict')
        return response
