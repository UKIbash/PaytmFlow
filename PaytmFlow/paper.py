from io import BytesIO
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from decision import fmt,cents


ROOT=Path(__file__).resolve().parent
F='Helvetica'
B='Helvetica-Bold'
if Path('C:/Windows/Fonts/segoeui.ttf').exists():
    fm.registerFont(TTFont('Flow','C:/Windows/Fonts/segoeui.ttf'))
    fm.registerFont(TTFont('FlowB','C:/Windows/Fonts/segoeuib.ttf'))
    F='Flow'; B='FlowB'

class Sheet:
    def __init__(self,title,label,foot,*,fixture=False):
        self.out=BytesIO();self.c=Canvas(self.out,pagesize=(595,842),invariant=fixture);self.c.setTitle(title)
        self.title=title; self.label=label; self.foot=foot
        self.page()
    def rect(self,x,y,w,h,col):
        self.c.setFillColor(HexColor(col));self.c.rect(x,y,w,h,fill=1,stroke=0)
    def line(self,x,y,s,size=11,b=False,col='#0C3056'):
        self.c.setFont(B if b else F,size);self.c.setFillColor(HexColor(col));self.c.drawString(x,y,str(s))
    def page(self):
        self.rect(0,713,595,129,'#032E60');self.rect(0,836,595,6,'#00BAF2')
        self.line(40,796,self.label,11,True,'#67E0FA')
        self.line(40,749,self.title,24,True,'#FFFFFF')
        self.rect(40,61,515,1,'#C8D9E6')
        self.line(40,41,self.foot,9,False,'#415F7B'); self.line(514,41,'P. '+str(self.c.getPageNumber()),9)
        self.y=680
    def row(self,label,val='',head=False):
        s=label+('    '+str(val) if val!='' else '')
        lines=[]
        line=''
        for word in s.split():
            if line and fm.stringWidth(line+' '+word,B if head else F,11)>493:
                lines.append(line);line=''
            for ch in word:
                if fm.stringWidth(line+ch,B if head else F,11)>493:
                    lines.append(line);line=''
                line+=ch
            line+=' '
        if line:lines.append(line.strip())
        if self.y<(164 if head else 90+17*(min(3,len(lines))-1)):
            self.c.showPage();self.page()
        for a in lines:
            if self.y<90:self.c.showPage();self.page()
            if head:self.rect(40,self.y-8,515,26,'#EBF8FF')
            self.line(48,self.y,a,11,head);self.y-=27 if head else 17
        self.y-=6 if head else 5
    def done(self):
        self.c.save()
        return self.out.getvalue()

def packet(p,r):
    b=p['bank']; i=r['candidate']; inv=p['invoices'][i];cc=b['currency']
    page=Sheet('Export reconciliation summary','PAYTM FLOW   /   MERCHANT REVIEW','Local review draft   /   No bank filing, transfer or EDPMS closure')
    page.row('01   Transfer advice',head=True)
    for k,label in [('ref','Transfer reference'),('payer','Remitter'),('gross','Amount instructed'),('fee','Bank charges'),('net','Amount credited')]:
        page.row(label,b[k] if k in ('ref','payer') else fmt(cents(b[k]),cc))
    page.row('02   Confirmed by the merchant in this workspace',head=True)
    for k,label in [('number','Invoice'),('buyer','Buyer'),('description','Goods'),('bill','Shipping bill'),('terms','Order terms')]:
        page.row(label,inv.get(k) or 'Not provided')
    page.row('Invoice value',fmt(cents(inv['amount']),cc))
    page.row('Original buyer message',p['note'] or 'No initial message')
    if p.get('reply'):page.row('Clarification recorded for '+b['ref'],p['reply'])
    page.row('Method',r['source'])
    page.row('Commercial review',r['question'])
    page.row('Potential fee follow-up',fmt(r['follow'],cc))
    page.row('03   Other documents and limits',head=True)
    others=[f"{v['number']} — {fmt(cents(v['amount']),v['currency'])}" for j,v in enumerate(p['invoices']) if j!=i]
    page.row('Unallocated here',', '.join(others) or 'None')
    page.row('Use the originals to confirm edited fields and payment terms. Attach invoice, shipping bill, order and bank advice. Bank reporting remains unverified.')
    return page.done()

def make_examples():
    folder=ROOT/'samples';folder.mkdir(exist_ok=True)
    for n,desc,total,qty in [('040','Indigo table runners','1,200.00','48'),('041','Indigo table runners','1,165.00','40'),('042','Marigold yellow cushion covers','1,200.00','100')]:
        page=Sheet('Commercial invoice','MEERA TEXTILES    /    PANIPAT, INDIA','Fictional records for demonstration only    /    No tax or payment value',fixture=True)
        for k,v in [('Invoice number','INV-'+n),('Shipping bill','SB-7'+n),('Buyer','Meridian Home LLC'),('Destination','Dubai, United Arab Emirates'),('Currency','USD')]:page.row(k,v)
        page.row('Shipment',head=True);page.row('Description',desc);page.row('Quantity',qty)
        page.row('Invoice total','USD '+total);page.row('Fee terms','The seller absorbs all intermediary bank fees.')
        page.row('Order notes',head=True)
        page.row('Buyer and exporter confirm the shipment and the agreed transfer costs above.')
        (folder/('INV-'+n+'.pdf')).write_bytes(page.done())
    page=Sheet('Inward transfer advice','ILLUSTRATIVE BANK RECORD   /   USD','Fictional transfer    /    No bank account or actual payment',fixture=True)
    for k,v in [('Transaction reference','TX-73'),('Remitter','Meridian Home LLC'),('Beneficiary','Meera Textiles'),('Currency','USD')]:page.row(k,v)
    page.row('Transfer details',head=True)
    for k,v in [('Amount sent','USD 1,200.00'),('Intermediary charges','USD 35.00'),('Amount credited','USD 1,165.00')]:page.row(k,v)
    page.row('The figures are reported in the same currency before local conversion.')
    (folder/'TX-73.pdf').write_bytes(page.done())

if __name__=='__main__':make_examples()
