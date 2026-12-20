"""Isolated document tests. Run with python tests/test_intake.py."""
import hashlib
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from documents import amount,parse
from intake import ingest,revise

HEADER='Transaction reference: TX-73\nRemitter: Meridian Home LLC\nCurrency: USD\nAmount sent: USD 1,200.00\n'
CREDIT='Amount credited: USD 1,165.00'
ADVICE=HEADER+'Intermediary charges: USD 35.00\n'+CREDIT

def read(s,kind='bank',file='test.txt'):
    return ingest(kind,file,s.encode('utf-8'))[0]

class Intake(unittest.TestCase):
    def test_amount_format(self):
        for raw,want in [('INR 1,23,456.78','123456.78'),('USD 1,200.00','1200.00'),
                         ('120.12 EUR','120.12'),('USD35.00','35.00'),('0','0'),
                         ('123456789012.99','123456789012.99'),('1165.00 CR','1165.00')]:
            self.assertEqual(amount(raw),want)
        for bad in ('USD 100 or 90','1.234','1,000.000','1,20','1165-','(1165)','–1165',
                    '6.01 DR','-1','1.2E6','1234567890123','pending 100','1.00 2.00',
                    '1,451,1.1','₹ 300/₹ 400','1.','$.25','USD35.00-','45.00 DR'):
            with self.subTest(value=bad):
                self.assertEqual(amount(bad),'')
                with self.assertRaises(ValueError):read(HEADER+'Amount credited: '+bad)

    def test_unsafe_credit_state(self):
        for line in ('Status: Failed','Transaction status: Pending','Transfer status: Reversed',
                     'Credit status: Not credited','Transaction status: Declined','Refunded',
                     'Debit or credit: Debit','Dr/Cr: D','Transaction type: DR','Debit amount: 1.55',
                     'Amount debited: USD 12.00','Direction: Outgoing','Debit/Credit: DR',
                     'Status: Unknown','Payment status: awaiting confirmation'):
            with self.subTest(line=line),self.assertRaises(ValueError):read(ADVICE+'\n'+line)
        for line in ('Amount credited -1165.00','Amount credited: 1165.00-','Net: 1165.00 DR'):
            with self.subTest(line=line),self.assertRaises(ValueError):read(HEADER+line)
        doc=read(ADVICE+'\nStatus: Completed\nDebit amount: 0.00\nDr/Cr: CR')
        self.assertEqual(doc['fields']['net'],'1165.00')

    def test_multiple_labels(self):
        for line in ('Ref: TX-46','Ref: TX-73','Net credit: 1000','Gross: 2000','Transfer fee: 37',
                     'Credit amount: 1165.00','Currency: EUR','Payer: Another company',
                     'Ref. no: AB44','Transaction ref #: AB44','Reference ID: AB44',
                     'Fee amount: 0','Second net amount: 900','Transaction ref. no.: AB44'):
            with self.subTest(line=line),self.assertRaises(ValueError):read(ADVICE+'\n'+line)
        with self.assertRaises(ValueError):
            read('Invoice number: INV-77\nInvoice total: USD 50\nAmount due: 45','invoice')
        with self.assertRaises(ValueError):read('Shipping bill number: 77\nSB no: 78','shipping')
        with self.assertRaises(ValueError):read('UTR: 77\nRef: 78','certificate')

    def test_split_fields_and_fee_clauses(self):
        raw='Invoice #:\nINV-777\nBuyer:\nExample Ltd\nDescription:\nCotton runners\nFee terms: Seller pays fees.'
        doc=read(raw,'invoice')
        self.assertEqual(doc['fields']['number'],'INV-777')
        self.assertEqual(doc['spans']['buyer']['line'],4)
        self.assertEqual(doc['fields']['description'],'Cotton runners')
        with self.assertRaises(ValueError):read(raw+'\nBuyer pays fees.','invoice')

    def test_currency_conflict(self):
        for marker in ('JPY','₹','¥','€','EUR','CNY','A$','£','INR','JPY300'):
            with self.subTest(marker=marker),self.assertRaises(ValueError):
                read(ADVICE+'\nConverted credit: '+marker+' 125')
        with self.assertRaises(ValueError):read(ADVICE.replace('USD','JPY'))
        self.assertEqual(read('Fee: ₹135.00','certificate')['fields']['currency'],'INR')
        self.assertEqual(read('Fee: $135.00','certificate')['fields']['currency'],'')

    def test_unambiguous_provenance(self):
        raw='Reference: P-50\nCurrency: USD\nGross: 300.00\fNet: 300.00\nFee: 0'
        doc=read(raw)
        self.assertEqual(doc['spans']['gross']['snippet'],'Gross: 300.00')
        self.assertEqual(doc['spans']['net'],dict(page=2,line=1,snippet='Net: 300.00'))
        self.assertEqual(doc['spans']['currency']['snippet'],'Currency: USD')
        self.assertEqual(doc['digest'],hashlib.sha256(raw.encode()).hexdigest())
        revise(doc,{**doc['fields'],'net':'299.00'})
        self.assertEqual(doc['original']['net'],'300.00')
        self.assertEqual(doc['spans']['net']['snippet'],'Net: 300.00')
        self.assertNotEqual(doc['digest'],read(raw+'\n')['digest'])

    def test_missing_fee_never_inferred(self):
        for nxt in ('Advice number: 35.00','Advice number 35.00','TX-35','Amount credited: 35.00','\f35.00'):
            with self.subTest(nxt=nxt):
                doc=read(HEADER+'Intermediary charges:\n'+nxt)
                self.assertEqual(doc['fields']['fee'],'')
                self.assertNotIn('fee',doc['spans'])
        doc=read('Fee:\nUSD 35.00')
        self.assertEqual(doc['fields']['fee'],'35.00')
        self.assertEqual(doc['spans']['fee']['line'],2)

    def test_csv_aliases_and_row_location(self):
        a='UTR No.,Remitter Name,Gross Amount,Fee,Credit Amount,DR/CR,CCY,Buyer Message,Transaction Status,Debit Amount\n'
        b='ABC,Example LLC,1200,0,1200,CR,USD,ABC covers cushions,Settled,0'
        d=read(a+b,file='statement.csv')
        self.assertEqual(d['fields'],dict(ref='ABC',payer='Example LLC',gross='1200',fee='0',net='1200',currency='USD'))
        self.assertEqual(d['message'],'ABC covers cushions')
        self.assertEqual(d['spans']['net']['column'],'Credit Amount')
        self.assertEqual(d['spans']['net']['csvRow'],2)
        self.assertEqual(d['spans']['net']['snippet'],'Credit Amount: 1200')
        for row in (b.replace('CR','DR'), b.replace('Settled','FAILED'), b.replace('0,1200,CR','0,1200-,CR')):
            with self.subTest(row=row),self.assertRaisesRegex(ValueError,'row 3'):
                ingest('bank','statement.csv',(a+b+'\n'+row).encode())

    def test_no_csv_overrides_or_truncation(self):
        for data in ('ref,ref,fee\nA,B,10','ref,UTR,fee\nA,B,10','ref,net,Amount credited\nA,10,11',
                     'ref,net,currency\nA,EUR 10,USD','ref,payer,net\nA,B,10.005',
                     'ref,payer,net\nA,B,"10\n20"','ref,payer,net\nA,B,10,11',
                     'ref,payer,net,message\nA,B,10,'+'m'*651,'ref,payer,net\nA,'+'x'*351+',10'):
            with self.subTest(data=data[:38]),self.assertRaises(ValueError):
                read(data,file='statement.csv')
        with self.assertRaises(ValueError):read('Remitter: '+'B'*351)
        msg='A'*650
        self.assertEqual(read('ref,payer,net,message\nA,B,10,'+msg,file='statement.csv')['message'],msg)

    def test_demo_files(self):
        for name,kind,key,value in [('TX-73.pdf','bank','fee','35.00'),('INV-042.pdf','invoice','amount','1200.00'),
                                    ('SB-7042.txt','shipping','invoice','INV-042'),('charges.txt','certificate','fee','35.00')]:
            payload=(ROOT/'samples'/name).read_bytes()
            d=ingest(kind,name,payload)[0]
            self.assertEqual(d['fields'][key],value)
            self.assertEqual(d['digest'],hashlib.sha256(payload).hexdigest())
            self.assertIn(key,d['spans'])
            self.assertEqual(parse(kind,d['text']),d['fields'])
        batch=(ROOT/'samples'/'credits.csv').read_bytes()
        rows=ingest('bank','credits.csv',batch)
        self.assertEqual([r['csvRow'] for r in rows],[2,3,4])
        self.assertEqual({r['digest'] for r in rows},{hashlib.sha256(batch).hexdigest()})
        self.assertEqual(rows[0]['spans']['net']['snippet'],'net: 300.00')
        self.assertEqual(rows[1]['fields']['fee'],'')
        self.assertNotIn('fee',rows[1]['spans'])

if __name__=='__main__':unittest.main(verbosity=2)
