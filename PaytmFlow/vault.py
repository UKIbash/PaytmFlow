"""Storage protection for one local browser profile. No password or raw cookie on disk."""
import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from flask import g,request,abort

IDLE=15*60
_sessions={}
_attempts={}
_lock=threading.RLock()

def digest(key,label):
    return hmac.digest(key,label.encode('utf-8'),'sha256')

def owner(token,scope):
    return digest(bytes.fromhex(token),'Flow scope '+scope).hex()

def base_key(token,scope):
    return digest(bytes.fromhex(token),'Flow data '+scope)

def box(key):
    return Fernet(base64.urlsafe_b64encode(key))

def seal(key,id,value):
    return box(key).encrypt(json.dumps([id,value],ensure_ascii=False,separators=(',',':')).encode())

def unseal(key,id,data):
    try:
        name,value=json.loads(box(key).decrypt(data))
        if name!=id:raise InvalidToken
        return value
    except (InvalidToken,TypeError,ValueError):
        raise ValueError('Cannot open this protected record. Check the workspace and retry.') from None

def idx(key,ref):
    return digest(key,'Flow reference '+ref).hex()

def init(conn):
    conn.execute('CREATE TABLE IF NOT EXISTS profile (owner TEXT PRIMARY KEY,salt BLOB,checkdata BLOB)')
    # Import only rows belonging to the presented pre-upgrade browser credential.
    if conn.execute('SELECT 1 FROM records WHERE owner=? LIMIT 1',(g.device,)).fetchone():
        conn.execute('BEGIN IMMEDIATE')
        try:
            for id,ref,payload in conn.execute('SELECT id,ref,data FROM records WHERE owner=?',(g.device,)).fetchall():
                scope='public' if id=='replay' else 'private'
                key=base_key(g.device,scope)
                conn.execute('UPDATE records SET owner=?,ref=?,data=? WHERE owner=? AND id=?',
                    (owner(g.device,scope),idx(key,ref),seal(key,id,json.loads(payload)),g.device,id))
            conn.commit()
        except Exception:
            conn.rollback()
            raise

def lock(device):
    with _lock:
        for s in list(_sessions):
            if _sessions[s][0]==device:_sessions.pop(s,None)

def lock_id():
    return request.cookies.get('flow_unlock','')

def active_key(refresh=True):
    now=time.monotonic()
    with _lock:
        for s in list(_sessions):
            if _sessions[s][2]<now:_sessions.pop(s,None)
        entry=_sessions.get(lock_id())
        if entry and entry[0]==g.device:
            if refresh:_sessions[lock_id()]=(entry[0],entry[1],now+IDLE)
            return entry[1]

def status(conn):
    protected=bool(conn.execute('SELECT 1 FROM profile WHERE owner=?',(owner(g.device,'private'),)).fetchone())
    return dict(protected=protected,locked=protected and active_key(False) is None)

def bind(conn,scope):
    if scope not in ('public','private','demo'):abort(404)
    g.scope=scope
    g.owner=owner(g.device,scope)
    g.key=base_key(g.device,scope)
    if scope=='private' and status(conn)['protected']:
        key=active_key()
        if key is None:abort(423)
        g.key=key

def protect(conn,password,creating):
    if type(password)!=str or not 12<=len(password)<=160 or len(password.strip())<12:
        raise ValueError('Use a passphrase of 12–160 characters.')
    account=owner(g.device,'private')
    record=conn.execute('SELECT salt,checkdata FROM profile WHERE owner=?',(account,)).fetchone()
    if bool(record)==creating:raise ValueError('Protection status changed. Reopen Data & privacy.')
    now=time.monotonic()
    with _lock:
        recent=[t for t in _attempts.get(account,[]) if now-t<60]
        if len(recent)>=5:abort(429)
        _attempts[account]=recent+[now]
    salt=secrets.token_bytes(16) if creating else record[0]
    master=base_key(g.device,'private')
    key=Scrypt(salt=salt,length=32,n=2**16,r=8,p=1).derive(master+password.encode('utf-8'))
    if creating:
        conn.execute('BEGIN IMMEDIATE')
        if conn.execute('SELECT 1 FROM profile WHERE owner=?',(account,)).fetchone():
            abort(409)
        for id,value in conn.execute('SELECT id,data FROM records WHERE owner=?',(account,)).fetchall():
            c=unseal(master,id,value)
            conn.execute('UPDATE records SET data=? WHERE owner=? AND id=?',(seal(key,id,c),account,id))
        for id,value in conn.execute('SELECT id,data FROM agreements WHERE owner=?',(account,)).fetchall():
            original=unseal(master,id,value)
            conn.execute('UPDATE agreements SET data=? WHERE owner=? AND id=?',(seal(key,id,original),account,id))
        conn.execute('INSERT INTO profile VALUES (?,?,?)',(account,salt,seal(key,'check',account)))
        conn.commit()
    else:
        try:ok=unseal(key,'check',record[1])==account
        except ValueError:ok=False
        if not ok:raise ValueError('Passphrase not recognised.')
    with _lock:
        _attempts.pop(account,None)
        lock(g.device)
        sid=secrets.token_urlsafe(32)
        _sessions[sid]=(g.device,key,time.monotonic()+IDLE)
        g.unlock=sid

def check_writer(conn):
    # Recheck after waiting for the write lock in case a second tab just locked the vault.
    if g.scope=='private' and status(conn)['protected'] and g.key!=active_key(False):abort(423)
