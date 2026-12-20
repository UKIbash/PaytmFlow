"""Run with pypdf: python tools/extract_order.py path/to/20251014152345.pdf.
Only row facts enter the input. Adjudication, paragraph 9 and the certificate conclusions are excluded.
"""
from pypdf import PdfReader
from pathlib import Path
from decimal import Decimal
import re, json, sys

def extract(path):
    pages=[p.extract_text().replace('\r','') for p in PdfReader(path).pages]
    if len(pages)!=27 or '7048865' not in pages[24]:
        raise ValueError('Use the Kolkata Customs K-Nine Spares order, 27 pages.')
    a,b=[],[]
    for pg,page in enumerate(pages[:25],1):
        if pg==25:page=page.split('From the above Table-B')[0]
        for m in re.finditer(r'(?m)^(\d{1,3})\s+(\d{6,8})\s+(\d{2}-\d{2}-\d{4})',page):
            serial,bill,date=m.groups()
            if pg<12:
                a.append([int(serial),bill,date,pg])
            else:
                nums=re.search(r'(\d+\.?\d*)\s+(\d+\.?\d*)\s+\d+\s*%',page[m.end():m.end()+116])
                if nums is None:raise ValueError((serial,bill))
                # The order gives no ISO currency code. Keep the decimals as printed.
                b.append([int(serial),bill,date,pg,nums[2],nums[1]])
    assert [v[0] for v in a]==list(range(1,376))
    assert [v[0] for v in b]==list(range(1,361))
    assert set((v[1],v[2]) for v in a)==set((v[1],v[2]) for v in b)
    assert len({v[1] for v in b})==360
    assert len([v for v in b if Decimal(v[4])>Decimal(v[5])])==116
    assert [r[1:3] for r in a[360:]]==[r[1:3] for r in a[342:357]]
    dest=Path(__file__).resolve().parents[1]/'evidence'/'knine.json'
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(json.dumps({'notice':a,'receipts':b},indent=None),encoding='utf-8')
    print('Verified',len(a),'notice rows and',len(b),'proceeds records.')

if __name__=='__main__':extract(sys.argv[1])
