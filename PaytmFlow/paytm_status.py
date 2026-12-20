"""Read-only Paytm PG status client. Only the fixed staging host is reachable.

No customer documents, arbitrary client-supplied IDs or checkout credentials are sent.
The SDK signs the exact outbound body and checks the raw response body.
"""
import http.client
import json
import os
import re
import secrets
import threading
import time
from decimal import Decimal

try:
    from paytmchecksum import PaytmChecksum as sdk
except ImportError:
    sdk=None

HOST='securegw-stage.paytmpayments.in'
PATH='/v3/order/status'
LIMIT=131072
guard=threading.Lock()
last_call=None

def identifier(value):
    return isinstance(value,str) and bool(re.fullmatch(r'[A-Za-z0-9@_.-]{1,64}',value))

def paise(value):
    if not isinstance(value,str) or not re.fullmatch(r'(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,2})?',value):
        raise ValueError('Use positive INR amounts with no thousands separators and up to two decimals. Enter known zero charges explicitly.')
    return int(Decimal(value)*100)

def config():
    if os.environ.get('FLOW_PAYTM_STAGE_ENABLED')!='1' or sdk is None:return None
    mid,key,order,amount=[os.environ.get('FLOW_PAYTM_STAGE_'+k,'') for k in ('MID','KEY','ORDER','AMOUNT')]
    if not identifier(mid) or not identifier(order) or len(key)!=16 or not key.isascii():return None
    try:expected=paise(amount)
    except ValueError:return None
    if not expected:return None
    return mid,key,order,expected

def compact(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False)

def signed(body,key):
    if sdk is None:raise ValueError('Install the pinned Paytm checksum package to run this check.')
    raw=compact(body)
    sig=sdk.generateSignature(raw,key)
    return ('{"body":'+raw+',"head":'+compact({'signature':sig})+'}').encode()

def unique(items):
    result={}
    for k,v in items:
        if k in result:raise ValueError('Duplicate field in payment data.')
        result[k]=v
    return result

def reject_constant(_):
    raise ValueError('Invalid JSON number.')

def unpack(raw,key):
    """Preserve the body bytes. Reject duplicate keys and unsigned envelopes."""
    if sdk is None:raise ValueError('Paytm checksum library unavailable.')
    try:
        if not isinstance(raw,bytes) or len(raw)>LIMIT:raise ValueError
        text=raw.decode('utf-8').strip()
        decoder=json.JSONDecoder(object_pairs_hook=unique,parse_constant=reject_constant)
        data=decoder.decode(text)
        if not isinstance(data,dict) or set(data)!={'head','body'} or not isinstance(data['body'],dict):raise ValueError
        signature=data['head']['signature']
        if not isinstance(signature,str) or not 1<=len(signature)<1024:raise ValueError
        pos=1
        def skip(pos):
            while pos<len(text) and text[pos].isspace():pos+=1
            return pos
        value=None
        for _ in data:
            field,end=decoder.raw_decode(text,skip(pos))
            start=skip(skip(end)+1)
            obj,end=decoder.raw_decode(text,start)
            if field=='body':value=text[start:end]
            pos=skip(end)+1
        if not value or sdk.verifySignature(value,key,signature) is not True:raise ValueError
        return data['body']
    except Exception:
        raise ValueError('Status withheld. The signed response could not be verified.') from None

def verify(raw,key,mid,order,expected):
    body=unpack(raw,key)
    info=body.get('resultInfo')
    if not isinstance(info,dict):raise ValueError('Status withheld. Missing gateway result.')
    state=info.get('resultStatus')
    if state not in ('TXN_SUCCESS','TXN_FAILURE','PENDING','NO_RECORD_FOUND'):
        raise ValueError('Unrecognised gateway result. Check the transaction in Paytm.')
    if body.get('mid')!=mid or body.get('orderId')!=order:
        raise ValueError('Status withheld. Merchant or order reference did not match.')
    if body.get('currency','INR')!='INR' or paise(body.get('txnAmount'))!=expected:
        raise ValueError('Status withheld. The original INR order value did not match.')
    if state=='TXN_SUCCESS' and (info.get('resultCode')!='01' or not identifier(body.get('txnId'))):
        raise ValueError('Status withheld. Incomplete transaction ID or inconsistent result code.')
    if body.get('txnType') not in ('SALE','ACQUIRING','PAYMENT'):
        raise ValueError('Review this transaction type separately. No completed sale assumed.')
    refund=paise(body['refundAmt']) if 'refundAmt' in body else None
    if refund is not None and refund>expected:raise ValueError('Unexpected refund value. Check with the gateway.')
    return dict(state=state,order=order,amount=expected,refund=refund,
                transaction=body.get('txnId','') if identifier(body.get('txnId')) else '',
                reason=('A refund requires review.' if refund else
                        'Check payout details and the merchant bank credit separately.' if state=='TXN_SUCCESS'
                        else 'Do not treat this as a completed payment.'))

def post(payload):
    conn=http.client.HTTPSConnection(HOST,timeout=6)
    try:
        conn.request('POST',PATH,payload,{'Content-Type':'application/json','Accept':'application/json'})
        response=conn.getresponse()
        if response.status!=200:raise ValueError('Staging did not confirm this request. No fallback result was used.')
        return response.read(LIMIT+1)
    finally:conn.close()

def staging():
    global last_call
    conf=config()
    if not conf:raise ValueError('Staging is unavailable. Configure a dedicated test merchant and an existing INR test order on the server.')
    with guard:
        now=time.monotonic()
        if last_call is not None and now-last_call<10:raise ValueError('Wait ten seconds before checking staging again.')
        last_call=now
    mid,key,order,expected=conf
    try:
        response=post(signed({'mid':mid,'orderId':order},key))
    except Exception:
        raise ValueError('Paytm staging unavailable. No payment, settlement or approval was recorded.') from None
    return dict(verify(response,key,mid,order,expected),origin='Paytm staging · read only')

def exercise(kind):
    """SDK interoperability test signed here with a disposable key. No network."""
    if kind not in ('success','pending','changed','refund','other'):raise ValueError('Unknown rehearsal.')
    key=secrets.token_hex(8)
    body=dict(mid='FLOWDEMO',orderId='FLOWDEMO1001',txnId='DEMO990' if kind=='other' else 'DEMO991',txnAmount='10000.00',
              txnType='SALE',refundAmt='500.00' if kind=='refund' else '0.00',
              resultInfo=dict(resultCode='400' if kind=='pending' else '01',
                              resultStatus='PENDING' if kind=='pending' else 'TXN_SUCCESS'))
    data=signed(body,key)
    if kind=='changed':data=data.replace(b'10000.00',b'10001.00')
    return dict(verify(data,key,'FLOWDEMO','FLOWDEMO1001',1000000),origin='Local SDK check · synthetic signature')
