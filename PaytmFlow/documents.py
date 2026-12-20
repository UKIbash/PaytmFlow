"""Read one commercial invoice or one transfer advice per file, locally."""
import re, io, threading, csv, functools, hashlib
from pathlib import Path
from PIL import Image, ImageOps
import numpy as np
import pypdfium2 as pdf
Image.MAX_IMAGE_PIXELS = 22_000_000
reader_lock=threading.RLock()

@functools.lru_cache(maxsize=1)
def ocr_model():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR(intra_op_num_threads=3,inter_op_num_threads=1)

def read_image(im):
    if im.width*im.height>22_000_000:
        raise ValueError("Please shrink this image to under 22 megapixels.")
    im=ImageOps.exif_transpose(im).convert('RGB')
    im.thumbnail((1950,1950))
    boxes,_=ocr_model()(np.array(im)[:,:,::-1].copy())
    rows=[]
    for poly,s,score in sorted(boxes or [],key=lambda z:z[0][0][1]):
        if float(score)<.52: continue
        y=(poly[0][1]+poly[2][1])/2
        if not rows or abs(y-rows[-1][0])>max(7,abs(poly[0][1]-poly[2][1])*.54):
            rows.append((y,[]))
        rows[-1][1].append((poly[0][0],s))
    return '\n'.join('  '.join(t for _,t in sorted(row)) for _,row in rows)

def read_pdf(blob):
    doc=pdf.PdfDocument(blob)
    pages=[]; scans=0
    try:
        if not 1<=len(doc)<=6:
            raise ValueError('Use 1–6 pages per document. Split longer statements first.')
        for page in doc:
            tp=page.get_textpage()
            raw=tp.get_text_bounded().strip()
            tp.close()
            if len(re.sub(r'\s+','',raw))<42:
                size=max(page.get_size())
                if not 20<size<12000: raise ValueError('Unsupported page size.')
                img=page.render(scale=1600/size).to_pil()
                raw=read_image(img)
                scans+=1
            pages.append(raw)
            page.close()
    finally:
        doc.close()
    return '\n\f\n'.join(pages),'PDF + OCR' if scans else 'PDF text'

def csv_rows(blob):
    if not blob or len(blob)>200000:
        raise ValueError('Use a non-empty CSV under 200 KB.')
    try:
        rows=list(csv.reader(io.StringIO(blob.decode('utf-8-sig'),newline=''),strict=True))
    except (UnicodeError,csv.Error) as e:
        raise ValueError('Use UTF-8 CSV with quoted commas and one record per row.') from e
    if not rows or not rows[0]:
        raise ValueError('CSV needs column headings and at least one record.')
    if any(re.search(r'[\x00-\x08\x0a-\x1f\x7f\u0085\u2028\u2029]',cell) for row in rows for cell in row):
        raise ValueError('Use one line per CSV record and remove control characters.')
    return rows

def csv_text(names,values):
    if len(names)!=len(values) or not 1<=len(names)<=30:
        raise ValueError('Check the CSV field count and use at most 30 columns.')
    keys=[re.sub(r'[\s_]+',' ',k.lower()).strip() for k in names]
    if any(not k or ':' in k or len(k)>100 for k in keys) or len(set(keys))!=len(keys):
        raise ValueError('Use short, distinct CSV column names without colons.')
    return '\n'.join(k+': '+s for k,s in zip(names,values))

def extract_text(name,blob):
    ext=Path(name).suffix.lower()
    if len(blob)>10*1024**2 or not blob:
        raise ValueError('Please upload a non-empty file under 10 MB.')
    with reader_lock:
        if ext=='.pdf':
            try:return read_pdf(blob)
            except pdf.PdfiumError:raise ValueError('Cannot read this PDF. Try a valid, unlocked copy.')
        if ext in ['.png','.jpg','.jpeg','.webp']:
            with Image.open(io.BytesIO(blob),formats=('PNG','JPEG','WEBP')) as im:
                if getattr(im,'n_frames',1)>1:
                    raise ValueError('Use a single image per document.')
                return read_image(im),'Image OCR'
        if ext in ['.txt','.csv']:
            if len(blob)>200000:raise ValueError('Text files must be under 200 KB.')
            if ext=='.csv':
                lines=[row for row in csv_rows(blob) if any(row)]
                if len(lines)==2 and len(lines[0])>2:
                    raw=csv_text(*lines)
                elif lines and all(len(row)==2 for row in lines):
                    raw=csv_text(*zip(*lines))
                else:raise ValueError('Use a single record plus headers, or key and value columns.')
                return raw,'CSV'
            try:return blob.decode('utf-8-sig'),'Text'
            except UnicodeError as e:raise ValueError('Save text files in UTF-8 before uploading.') from e
    raise ValueError('Use a PDF, PNG, JPG, WebP, TXT or CSV.')

CURRENCIES='USD EUR GBP AUD CAD INR SGD AED CHF NZD HKD'.split()
# Recognise common additional currency signals to prevent mixing them with supported codes.
_OTHER='JPY CNY RMB CNH BDT NPR PKR LKR BHD KWD SAR QAR OMR MYR THB KRW MXN ZAR PHP BRL SEK NOK DKK IDR VND TWD RUB PLN EGP KES ILS TRY'.split()
_CODE_RE=re.compile(r'(?<![A-Z])(?:'+'|'.join(CURRENCIES+_OTHER)+r')(?![A-Z])',re.I)
_SIGNS={'₹':'INR','€':'EUR','£':'GBP','¥':'JPY','￥':'JPY','₩':'KRW','₽':'RUB','US$':'USD',
        'HK$':'HKD','NZ$':'NZD','CA$':'CAD','AU$':'AUD','S$':'SGD','A$':'AUD','C$':'CAD'}
_SIGN_RE=re.compile(r'(?<![A-Z])(?:'+'|'.join(map(re.escape,_SIGNS))+r')',re.I)
_DOLLAR={'USD','AUD','CAD','NZD','SGD','HKD'}

def _currencies(text):
    found={x.upper() for x in _CODE_RE.findall(text)}
    # "try" is also a common English verb.
    if 'TRY' in found and not re.search(r'\bTRY\b|(?i:try)\s*\d',text):found.remove('TRY')
    found.update(_SIGNS[m.upper()] for m in _SIGN_RE.findall(text))
    if re.search(r'(?i)\bRs\.?\s*\d',text):found.add('INR')
    return found

def currency(text):
    found=_currencies(text)
    return next(iter(found)) if len(found)==1 else ''

# Match the complete value. Never pull a number out of an ID, debit, range, or note.
_UNIT=r'(?:'+'|'.join(CURRENCIES)+r'|US\$|AU\$|NZ\$|HK\$|CA\$|A\$|C\$|S\$|Rs\.?|[₹€£$])'
_VALUE=re.compile(r'(?:(?:'+_UNIT+r')\s*)?([0-9]{1,12}|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3})(\.[0-9]{1,2})?(?:\s*'+_UNIT+r')?(?:\s*CR)?',re.I)

def amount(text):
    match=_VALUE.fullmatch((text or '').strip())
    if not match:return ''
    units=match[1].replace(',','')
    return units+(match[2] or '') if len(units)<=12 else ''

# Aliases are resolved before extracting values. Labels with identical meanings cannot
# override each other, even when one was supplied through an alternate CSV header.
_REF='transaction reference|transfer reference|reference number|transaction id|bank reference|reference|ref|utr|utr no|utr number|swift ref|uetr|transaction ref|bank ref|txn ref|txn id|transaction number|reference no|remittance reference|reference id|ref no|txn reference|transfer ref|txn reference no|txn ref no|ref number|transaction ref no|transaction reference no|transfer reference no|bank reference no|neft utr|rtgs utr|utr id|bank ref no|transaction identifier'
_BILL='shipping bill|shipping bill number|shipping bill no|shipping bill id|sb no|sb number|bill number|bill|sb'
_INVOICE='commercial invoice number|commercial invoice no|invoice number|invoice no|invoice id|invoice ref|invoice reference|invoice|inv no|inv'
_BUYER='buyer name|buyer|bill to|billed to|customer name|customer|client|consignee|sold to|importer'
_FEE='intermediary charges|intermediary bank charges|intermediary fee|bank charges|bank charge|bank fee|bank fees|transfer fee|transfer fees|charges|fees|fee|deductions|documented charge|fee amount|bank fee amount|charge amount|service charge|deduction amount|bank charges amount|transfer charges|transfer charge|commission'
_LABELS={
    'invoice':{
        'number':_INVOICE+'|number','buyer':_BUYER,'bill':_BILL,
        'description':'goods description|description of goods|product description|goods|description|product|item|particulars|service',
        'amount':'invoice total|total invoice value|grand total|amount due|total due|invoice amount|invoice value|balance due|total payable|total amount|total|amount',
        'terms':'transfer fee terms|fee responsibility|fee clause|bank charges clause|transfer terms|fee terms|payment terms|terms'},
    'shipping':{'bill':_BILL,'invoice':_INVOICE,'fob':'fob value|fob amount|fob|declared value','buyer':_BUYER},
    'certificate':{'ref':_REF,'bill':_BILL,'fee':_FEE},
    'bank':{
        'ref':_REF,'payer':'ordering customer|remitter name|remitter|payer name|payer|sender name|sender|received from|originator|remitter party|remitter details|remitter party name',
        'gross':'gross amount|amount instructed|amount sent|instructed amount|gross remittance|sent amount|original amount|gross|gross credit|gross payment|transfer amount|remittance amount|gross remittance amount|gross instructed amount',
        'fee':_FEE,
        'net':'amount credited|credited amount|net amount|net credit|net remittance|credit amount|net received|amount received|credit|net|credit amt|cr amount|credit value|net credited|net amount credited|deposit amount|deposit|credited|net paid|credit received|net proceeds|net credit amount|actual credit|credited sum'}}
_METADATA={
    'status':'status|payment status|transaction status|transfer status|settlement status|credit status|txn status|remittance status|entry status|transaction state|payment state|transfer state',
    'direction':'dr/cr|cr/dr|d/c|c/d|dr cr|cr dr|dr or cr|cr or dr|debit or credit|credit or debit|debit/credit|credit/debit|debit credit|credit debit|debit credit indicator|credit debit indicator|debit/credit indicator|credit/debit indicator|dr/cr indicator|cr/dr indicator|direction|entry type|transaction direction|debit/credit flag|credit/debit flag|dr/cr flag|cr/dr flag|dr/cr type|cr/dr type',
    'type':'type|txn type|transaction type|payment type|transfer type',
    'debit':'debit|debit amount|debit amt|amount debited|debited amount|withdrawal|withdrawals|withdrawal amount|dr amount|paid out',
    'message':'message|buyer message|buyer note|payment message'}
_NUM={'amount','gross','net','fee','fob'}
_CCY='currency|ccy|currency code|transaction currency|invoice currency|transfer currency|remittance currency'
_BAD=re.compile(r'\b(?:fail(?:ed|ure)?|declined|pending|incomplete|unsuccessful|rejected|revers(?:e|ed|al)|returned|refund(?:ed)?|chargeback|cancel(?:led|ed)|disputed|unsettled|void(?:ed)?|awaiting|not (?:credited|settled|paid|successful)|on hold|in progress)\b',re.I)
_DEBIT=re.compile(r'\b(?:debit(?:ed)?|dr|withdrawals?|outward|outgoing|paid out)\b',re.I)

def _key(label):
    return re.sub(r'[\s._-]+','',label.lower().strip().rstrip('#'))

@functools.lru_cache(maxsize=6)
def _patterns(kind):
    aliases={}
    patterns={}
    for field,labels in {**_LABELS[kind],'currency':_CCY,**(_METADATA if kind=='bank' else {})}.items():
        for label in labels.split('|'):
            key=_key(label)
            aliases[key]=field
            patterns[key]=r'[\s._-]*'.join(re.escape(w) for w in label.split())
    prefix=re.compile('^('+'|'.join(sorted(patterns.values(),key=len,reverse=True))+r')\.?(?:\s+|$)(.*)$',re.I)
    return aliases,prefix

def _label(kind,line,csv_mode):
    aliases,prefix=_patterns(kind)
    m=re.match(r'^([^:#=]+?)\s*(?:#\s*[:=]?|[:=])\s*(.*)$',line)
    if m:
        label,value=m.groups()
        # Statements often put the ISO currency in a monetary column heading.
        label=re.sub(r'\s*[\[(]?(?:'+'|'.join(CURRENCIES)+r')[\])]?$','',label,flags=re.I)
        key=aliases.get(_key(label))
        if key:return key,value.strip()
        # An unexplained extra amount should not quietly override the designated credit.
        if kind=='bank' and re.search(r'\b(?:net amount|net credit|amount credited|credited amount|gross amount|bank fee|fee amount|bank charges|transaction ref(?:erence)?|utr)\b',label,re.I):
            raise ValueError('An additional bank field is ambiguous. Use one clearly labelled value per field.')
    if csv_mode:return None
    m=prefix.match(line)
    if not m:return None
    label,value=m.groups()
    key=aliases[_key(label)]
    value=value.strip()
    # Avoid treating a title, a narrative sentence, or a more specific unrecognised
    # heading (e.g. "Invoice date") as an identifier.
    if not value or ':' in value or '=' in value:return None
    if key in ('number','invoice') and re.match(r'(?i)^(?:date|total|amount|currency|value|issued|for|details|copy)\b',value):return None
    if key=='buyer' and re.match(r'(?i)^(?:and|must|pays?|covers?|absorbs?|bears?|guarantees?|is)\b',value):return None
    if key in _NUM and not re.search(r'\d',value):return None
    if key not in _NUM:value=re.sub(r'^[-–—]\s+','',value)
    return key,value

def _validate_bank(key,value):
    if key=='debit':
        debit=amount(value)
        if value not in ('','-','—') and (not debit or debit.strip('0.')):
            raise ValueError('A debit or withdrawal is present. Supply a posted incoming credit only.')
    if key=='direction' and value.upper() not in {'C','CR','CREDIT','CREDITED','INWARD','INCOMING','DEPOSIT','IN'}:
        raise ValueError('The bank entry is not marked as an incoming credit.')
    if key=='status' and value.upper() not in {'SUCCESS','SUCCESSFUL','SUCCESSFULLY CREDITED','POSTED','CREDITED','CLEARED','COMPLETED','SETTLED','PAID','RECEIVED','PROCESSED','BOOKED'}:
        raise ValueError('Verify the transaction status. Only completed credits can be reviewed.')
    if key=='type' and (_DEBIT.search(value) or value.upper()=='D'):
        raise ValueError('A debit is not an incoming payment.')

def parse_record(kind,raw,csv_mode=False):
    """Return fields, exact extraction locations and an optional CSV buyer note."""
    if kind=='note':return {'currency':currency(raw)}, {}, ''
    if kind not in _LABELS:raise ValueError('Unsupported document type.')
    if re.search(r'[\x00-\x08\x0b\x0e-\x1f\x7f]',raw):
        raise ValueError('Remove control characters from the document and retry.')
    codes=_currencies(raw)
    if len(codes)>1 or ('$' in raw and codes and not codes.intersection(_DOLLAR)):
        raise ValueError('Several currencies found. Supply the original record in one currency.')
    if codes and not codes.issubset(CURRENCIES):
        raise ValueError('Unsupported currency. Supply the original amount in a supported currency.')
    data=dict.fromkeys([*_LABELS[kind],'currency'],'')
    seen=set()
    spans={}
    message=''
    lines=[]
    for page,part in enumerate(raw.split('\f'),1):
        for lineno,s in enumerate(part.splitlines(),1):
            line=re.sub(r'[ \t]+',' ',s.strip())
            if line:lines.append((line,{'page':page,'line':lineno,'snippet':s.strip()}))
    for idx,(line,span) in enumerate(lines):
        parsed=_label(kind,line,csv_mode)
        if kind=='bank':
            if _BAD.search(line):
                raise ValueError('The record mentions a failed, pending or reversed transaction. Supply a final credit advice.')
            if not parsed and (_DEBIT.search(line) or re.search(r'\bdebits?\b',line,re.I)):
                raise ValueError('Debit wording found. Provide a separate incoming credit advice.')
        if not parsed:continue
        key,value=parsed
        if key in seen:
            raise ValueError('Repeated '+key+' field. Use a single, unambiguous value per record.')
        seen.add(key)
        if not value and not csv_mode and idx+1<len(lines):
            nxt,where=lines[idx+1]
            # Do not turn the next label's value or an advice number into a fee.
            if where['page']==span['page'] and not _label(kind,nxt,False) and not re.search('[:#=]',nxt):
                if key in _NUM and amount(nxt):
                    value,span=nxt,where
                elif key=='currency' and nxt.upper() in CURRENCIES:
                    value,span=nxt,where
                elif key in ('buyer','payer','description','terms','number','bill','invoice','ref'):
                    if key not in ('number','bill','invoice','ref') or re.fullmatch(r'[\w./-]+',nxt):
                        value,span=nxt,where
        if kind=='bank' and key in _METADATA:
            _validate_bank(key,value)
            if key=='message':
                if len(value)>650:raise ValueError('Buyer message exceeds 650 characters. Supply the complete statement separately.')
                if csv_mode:message=value
            continue
        if key in _NUM and value:
            number=amount(value)
            if not number:
                raise ValueError('Check '+key+'. Use one non-negative amount with up to two decimal places. Debit entries are unsupported.')
            value=number
        if key=='currency' and value:
            value=value.upper()
            if value not in CURRENCIES:
                raise ValueError('Enter one supported ISO currency code on the document.')
        if len(value)>350:raise ValueError('The '+key+' field exceeds 350 characters. Provide a shorter source.')
        if value:
            data[key]=value
            spans[key]=span
    if not data['currency'] and codes:
        data['currency']=next(iter(codes))
        for line,span in lines:
            if data['currency'] in _currencies(line):
                spans['currency']=span
                break
    if kind=='invoice':
        if not data['number']:
            refs=[(m.group(),s) for line,s in lines for m in re.finditer(r'\bINV[-/][\w/-]+',line,re.I)]
            if len({v.casefold() for v,_ in refs})>1:
                raise ValueError('Several invoice references found. Use one invoice per file.')
            if refs:data['number'],spans['number']=refs[0]
        terms=[(line,s) for line,s in lines if s!=spans.get('terms') and not _label(kind,line,csv_mode)
               and re.search(r'\b(?:buyer|seller|sender|vendor|customer|exporter|beneficiary)\b.*(?:fee|charge|net receipt)',line,re.I)]
        if len(terms)+bool(data['terms'])>1:
            raise ValueError('Several fee clauses found. Provide a single agreed clause.')
        if terms:data['terms'],spans['terms']=terms[0]
    if any(len(v)>350 for v in data.values()):
        raise ValueError('One of the extracted fields exceeds 350 characters. Provide a shorter source.')
    return data,spans,message

def parse(kind,raw):
    return parse_record(kind,raw)[0]

def parse_file(kind,name,blob):
    raw,method=extract_text(name,blob)
    raw=raw.replace('\r\n','\n').replace('\r','\n')
    if not raw.strip():raise ValueError('No readable text. Try a clearer scan.')
    if len(raw)>40000:raise ValueError('Please provide a shorter document with one record.')
    fields,spans,message=parse_record(kind,raw,method=='CSV')
    return {'name':Path(name).name[:140], 'kind':kind,'text':raw,'method':method,'fields':fields,
            'multipleCurrencies':False,'spans':spans,'digest':hashlib.sha256(blob).hexdigest(),'message':message}
