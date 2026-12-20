"""Private document intake and page-level provenance. No original files retained."""
import hashlib
from pathlib import Path
from documents import parse_file,parse_record,csv_rows,csv_text
from decision import clean

FIELDS={
    'invoice':['number','buyer','description','bill','amount','currency','terms'],
    'bank':['ref','payer','gross','fee','net','currency'],
    'shipping':['bill','invoice','buyer','fob','currency'],
    'certificate':['ref','bill','fee','currency']
}

def source_spans(p):
    # Trace the field's actual label. Equal amounts can be gross, net, and/or fee.
    if 'spans' in p:return p['spans']
    fields,spans,_=parse_record(p['kind'],p['text'],p.get('method')=='CSV')
    return {k:span for k,span in spans.items() if fields[k]==p['fields'].get(k)}

def make_doc(p):
    if p['kind'] not in FIELDS:raise ValueError('Unsupported type.')
    p['spans']=source_spans(p)
    p['original']=p['fields'].copy()
    if any(len(s)>350 for s in p['fields'].values()):raise ValueError('Use shorter fields.')
    return p

def ingest(kind,name,content):
    if kind not in FIELDS:raise ValueError('Unsupported record type.')
    if name.lower().endswith('.csv') and kind in ('bank','invoice'):
        data=csv_rows(content)
        if len(data[0])>2:
            limit=6 if kind=='invoice' else 25
            if not 1<len(data)<=limit+1:
                raise ValueError('Use 1–'+str(limit)+' records per '+kind+' CSV.')
            names=data[0]
            digest=hashlib.sha256(content).hexdigest()
            records=[]
            for j,values in enumerate(data[1:],2):
                if not any(values):continue
                try:
                    raw=csv_text(names,values)
                    if len(raw)>4500:raise ValueError('Shorten the record.')
                    fields,spans,message=parse_record(kind,raw,True)
                    if not any(fields.get(k) for k in FIELDS[kind] if k!='currency'):
                        raise ValueError('No recognised fields. Use the CSV template.')
                except ValueError as error:
                    raise ValueError('CSV row '+str(j)+' · '+str(error)) from error
                for span in spans.values():
                    span.update(csvRow=j,column=names[span['line']-1])
                records.append(make_doc(dict(name=Path(name).name[:100]+' · row '+str(j),kind=kind,
                    text=raw,fields=fields,spans=spans,method='CSV',csvRow=j,digest=digest,
                    multipleCurrencies=False,message=message)))
            if not records:raise ValueError('No records found in this CSV.')
            return records
    return [make_doc(parse_file(kind,name,content))]

def revise(doc,submitted):
    if not isinstance(submitted,dict) or set(submitted)!=set(FIELDS[doc['kind']]):
        raise ValueError('Invalid field list. Review this document again.')
    for k,v in submitted.items():
        if type(v)!=str or len(v)>350:raise ValueError('Check the length and type of the entered value.')
    doc['fields']={k:clean(v).upper() if k=='currency' else clean(v) for k,v in submitted.items()}
    return doc
