"""Offline, review-only route checks for Indian B2B exports of cotton cushion covers.

Supported means that this narrowly scoped checklist can be displayed. No row
attests to compliance, computes a tariff or certifies a document. Source dates
are review dates, not invented legal effective dates. Recheck against the
applicable version at each real event, including later entry into a country.
"""
from datetime import date, timedelta
import re


CHECKED = '2026-12-20'
# Internal editorial review window, never a legal deadline. Includes the
# December training clock and deliberately refuses older historical replays.
START = date(2026, 12, 1)
REFRESH = date.fromisoformat(CHECKED) + timedelta(days=90)
DGFT = 'https://content.dgft.gov.in/Website/dgftprod/4f665d2f-20cc-4887-ae6a-5ec912bc0d44/FTP2023_Chapter02.pdf'
ICC = 'https://academy.iccwbo.org/incoterms/article/incoterms-2020-dap-or-ddp/'
LK = 'https://www.customs.gov.lk/services/importing-goods/'
GB = 'https://www.gov.uk/'
AE = 'https://www.dubaicustoms.gov.ae/en/'


def _date(value):
    if isinstance(value, str) and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    return None


def _text(value):
    return ' '.join(value.split()).lower() if isinstance(value, str) else ''


def _named(value):
    return (len(value) >= 3 and any(c.isalpha() for c in value)
            and not re.search(r'\b(?:tbd|tbc|pending|unknown|unspecified|unconfirmed|to be confirmed|to be decided)\b',value)
            and value not in ('tbd', 'tbc', 'pending', 'unknown', 'n/a', 'none',
                              'buyer', 'same as buyer', 'warehouse', 'to be confirmed',
                              'n.a.', 'not applicable', 'not provided', 'not sure'))


_MARKETS = {
    'US': r'united states|u\.?s\.?a?|new york|newark|los angeles|houston|chicago|seattle|miami|san francisco',
    'AE': r'dubai|uae|united arab emirates',
    'LK': r'sri lanka|colombo|hambantota|galle|kandy',
    'GB': r'great britain|gb|england|london|scotland|wales|united kingdom|u\.?k|manchester|cardiff|glasgow|edinburgh',
    'OTHER': r'shanghai|china|beijing|dhaka|bangladesh|hong kong|singapore|canada|australia|india|france|germany|pakistan',
}


def _location_problem(lane, place, *, invoice=False):
    if not _named(place):
        return 'Confirm the precise delivery point with the buyer.'
    if lane == 'GB' and re.search(
            r'\b(northern ireland|belfast|derry|londonderry|ni|bt\s*\d{1,2}(\s*\d[a-z]{2})?|isle of man|jersey|guernsey|channel islands)\b', place):
        return 'Great Britain covers England, Scotland and Wales only. Check the actual jurisdiction.'
    if lane == 'AE' and ((not invoice and not re.search(r'\bdubai\b', place)) or re.search(
            r'\b(free[\s-]*(trade[\s-]*)?zone|jafza|dmcc|difc|dwtc|fzco|dso|abu dhabi|sharjah|ajman|fujairah|ras al khaimah|umm al quwain)\b', place)):
        return 'Only Dubai mainland is covered. Confirm the named point and customs regime.'
    # Reject obvious contradictions. A text label cannot verify an address.
    if any(re.search(r'\b(?:' + pattern + r')\b', place)
           for code, pattern in _MARKETS.items() if code != lane):
        return 'The delivery point appears to be in another market. Verify the address and destination.'
    if invoice:
        return ''
    if not re.search(r'\b(?:'+_MARKETS[lane]+r')\b',place):
        return 'Include the destination country or territory with the delivery address for this route.'
    if re.fullmatch(r'(?:'+_MARKETS[lane]+r')\.?',place):
        return 'A city or country alone is not a delivery point. Confirm the address with the buyer.'
    return ''


def _source_gaps(order):
    """Catch explicit conflicts even when extraction missed the relevant clause."""
    if order is None:
        return []
    goods = _text(order.get('terms', {}).get('goods'))
    item = _text(order.get('invoice', {}).get('description'))
    source = ' '.join((goods, item, _text(order.get('message'))))
    # Explicit exclusions are not positive evidence of filling or another process.
    source = re.sub(r'\b(?:no|without|excluding)\s+(?:any\s+)?(?:inserts?|filling|stuffing)\b'
                    r'|\b(?:not|non)[ -](?:filled|stuffed|knit|knitted)\b', '', source)
    gaps = []
    incompatible = re.search(
        r'\b(?:stuffed|stuffing|filled|filling|inserts?|polyester|silk|knit|knitted|nursery|outdoor|'
        r'children|kids?|baby|babies|toddler|wool|nylon|synthetic|blends?|blended|velvet|'
        r'viscose|rayon|linen|jute|acrylic|non[ -]?woven)\b'
        r'|(?<![\d.])(?!(?:100(?:\.0+)?)\s*%)\d+(?:\.\d+)?\s*%\s*cotton\b', source)
    if incompatible or not re.search(r'\bcushion\s+covers?\b', goods + ' ' + item):
        gaps.append(('source_product','product','The source goods may fall outside the unfilled woven cotton indoor cover guide.',
                     'Verify the original buyer message and invoice against a specification sheet before using this route.'))
    if re.search(r'\b(?:air\s+(?:freight|cargo|shipment)|airfreight|by air|by (?:road|truck) only|'
                 r'(?:road|rail)[ -]only|no sea freight|do not ship by sea)\b',source):
        gaps.append(('source_mode','freight','The buyer instruction may conflict with sea carriage.',
                     'Confirm transport in writing before relying on vessel guidance.'))
    return gaps


def evaluate(facts, asof, *, order=None, event_dates=()):
    """Build fresh JSON-compatible rows. Merchant facts and dates are untrusted."""
    if not isinstance(facts, dict):
        facts = {}
    rules, issues = [], []

    def add(key, task, title, owner, proof, why, source, exception, hold=False):
        rules.append(dict(id=key, task=task, title=title, owner=owner, proof=proof,
                          why=why, source=source, checked=CHECKED, exception=exception,
                          status='hold' if hold else 'review'))
        if hold:
            issues.append(why)

    lane = facts.get('destination')
    today, departure = _date(asof), _date(facts.get('shipmentDate'))
    term, place = facts.get('incoterm'), _text(facts.get('place'))
    for key, task, why, proof in _source_gaps(order):
        add(key, task, 'Resolve a source conflict', 'Exporter and broker', proof, why,
            DGFT, 'Manual selections cannot override contradictory source records.', True)
    if lane not in ('US', 'AE', 'LK', 'GB'):
        add('market', 'broker', 'Route outside coverage', 'Destination broker',
            'Obtain a product-specific import review for the actual destination.',
            'Choose an available destination or ask a local broker for a separate review.',
            DGFT, 'The Indian export policy cannot establish admissibility abroad.', True)
    if facts.get('mode') != 'sea':
        add('mode', 'freight', 'Confirm ocean carriage', 'Forwarder',
            'Verify the mode, final port and carrier booking.',
            'Only sea shipments are covered. Other modes need separate transport and customs checks.',
            DGFT + '#page=4', 'Never apply vessel deadlines to road or air freight.', True)
    missing = [label for key, expected, label in (
        ('product', 'empty', 'empty cushion covers without inserts'),
        ('fibre', 'cotton', 'cotton composition'),
        ('weave', 'woven', 'woven construction'),
        ('use', 'indoor', 'indoor household use')
    ) if facts.get(key) != expected]
    if missing:
        add('scope', 'product', 'Check product scope', 'Exporter and broker',
            'Obtain a specification sheet and an independent classification review.',
            'This guide requires ' + ', '.join(missing) + '. Confirm the facts or obtain a separate review.',
            DGFT, 'Filled cushions, other fibres, children’s goods and outdoor uses need a different review.', True)
    delivery = _date(facts.get('deadline'))
    if not today or not departure or (facts.get('deadline') and not delivery):
        add('dates', 'freight', 'Check shipment date', 'Forwarder',
            'Record a valid planned departure and confirm the server date.',
            'Check the review date, planned departure and any supplied delivery date.',
            DGFT, 'The departure date cannot establish actual loading, arrival or official filing times.', True)
    elif (min(today, departure, delivery or departure) < START or max(today, departure, delivery or departure) > REFRESH
          or any(not _date(v) or not START <= _date(v) <= REFRESH for v in event_dates if v)):
        add('refresh', 'broker', 'Refresh sources for this period', 'Trade compliance lead',
            'Review current official sources with the broker before using this route.',
            'Dates fall outside the guide’s internal review window, ' + START.isoformat() + ' to ' + REFRESH.isoformat() + '.',
            DGFT, 'This is an internal freshness check. The legal effective dates depend on each rule.', True)
    if delivery and departure and delivery < departure:
        add('sequence','dispatch','Confirm realistic dates','Exporter and buyer',
            'Obtain consistent dispatch and delivery targets.',
            'The delivery commitment comes before the planned dispatch.',
            ICC,'A schedule projection cannot amend agreed dates.',True)
    if term not in ('DAP', 'DDP'):
        add('term', 'quote', 'Clarify delivery terms', 'Exporter and buyer',
            'Get the agreed Incoterms® 2020 rule and exact named point in writing.',
            'Only DAP and DDP are covered. A request for door delivery leaves import costs unresolved.',
            ICC, 'A delivery term never supplies a bank fee agreement.', True)
    if lane in ('US', 'AE', 'LK', 'GB'):
        concern = _location_problem(lane, place)
        if concern:
            add('place', 'broker', 'Review the destination', 'Buyer and broker',
                'Record the exact address and customs territory.', concern, ICC,
                'Special zones and other jurisdictions require a separate review.', True)
    if not _named(_text(facts.get('consignee'))):
        add('consignee', 'broker', 'Confirm consignee', 'Buyer and broker',
            'Verify the legal recipient and delivery instructions in writing.',
            'Identify the consignee before assigning import responsibilities.',
            ICC, 'The consignee, importer and payer can be different people.', True)
    invoice = [_text((order or {}).get('destinationText')),
               _text(((order or {}).get('invoiceSource') or {}).get('destination'))]
    # Restrict checks to delivery instructions. The buyer's billing address
    # or the payer's country need not be the destination of the goods.
    message = (order or {}).get('message') or ''
    clauses = re.findall(r'\b(?:(?:ship|deliver)[ -]to|delivery address|destination)\b\s*:?\s*([^\n;.!?]{3,120})',
                         message, re.I)
    clauses = [re.sub(r'^us\s+(?:at|in)\s+', '', clause) for clause in clauses]
    if lane in ('US', 'AE', 'LK', 'GB') and not (order or {}).get('practice') and any(
            _location_problem(lane, _text(clause), invoice=True) for clause in clauses):
        add('source_destination', 'broker', 'Review the buyer’s delivery instructions', 'Exporter and buyer',
            'Get written confirmation of the delivery point before using this route.',
            'The original delivery instruction may conflict with the selected destination.',
            ICC, 'The payer or billing address alone cannot establish delivery location.', True)
    if lane in ('US', 'AE', 'LK', 'GB') and any(
            value and _location_problem(lane, value, invoice=True) for value in invoice):
        add('invoice_destination','docs','Recheck the invoice destination','Exporter and buyer',
            'Obtain the corrected invoice and written confirmation of the delivery address.',
            'The invoice delivery address and selected route may conflict. Obtain a revised invoice before relying on this plan.',
            DGFT + '#page=4','Practice can compare alternate routes. No destination was authenticated.',
            not order.get('practice'))
    if issues:
        # No route-specific deadline or country advice when facts fall outside scope.
        return dict(supported=False, issues=issues, rules=[row for row in rules if row['status']=='hold'])

    add('in_product', 'product', 'Verify classification and export policy', 'Exporter and customs broker',
        'Confirm fibre percentages, weave, finishing and use. Obtain the reviewed ITC(HS) and export policy entry.',
        'The exact item determines which restrictions or permissions to check under DGFT policy.',
        DGFT, 'Recheck current notifications and the destination tariff separately. No code is assigned.')
    add('in_docs', 'docs', 'Prepare Indian export documents', 'Exporter and customs broker',
        'Verify active IEC or exemption, commercial invoice, packing list and shipping bill. Collect the bill of lading when issued.',
        'DGFT sections 2.05 and 2.06 cover exporter identification and transport-specific records.',
        DGFT + '#page=4', 'A combined invoice and packing list is possible. Check any additional product permissions.')
    add('in_tax', 'docs', 'Check the GST route', 'Exporter’s accountant',
        'Record the applicable tax treatment, invoice wording and any required bond or LUT confirmation.',
        'Section 16 of the IGST Act governs zero-rated supplies. Confirm the applicable route before invoicing.',
        'https://taxinformation.cbic.gov.in/content-page/explore-act/1000624/1000001',
        'Check current conditions and notifications. No refund or destination tax outcome is assumed.')
    add('in_bank', 'report', 'Keep the bank review separate', 'Exporter and authorised dealer',
        'Confirm transaction start, shipping evidence, remittance, deductions and EDPMS status with the bank.',
        'RBI guidance distinguishes transactions initiated before 1 October 2026. A shipment date alone cannot select the regime.',
        'https://www.rbi.org.in/CommonPerson/english/Scripts/FAQs.aspx?Id=3961',
        'The contractual due date cannot set a regulatory deadline. Obtain bank confirmation for exceptions.')
    if term == 'DDP':
        add('ddp', 'broker', 'Verify seller import feasibility', 'Seller and destination broker',
            'Get written confirmation of a lawful importer arrangement, representation and local tax setup before agreeing.',
            'DDP places import clearance and applicable import costs on the seller. Local rules can prevent that arrangement.',
            ICC, 'Do not promise DDP until the broker confirms feasibility. Reopen the terms if it is unavailable.')
        add('ddp_cost', 'quote', 'Reprice the DDP offer', 'Seller and finance team',
            'Obtain current duty, tax, clearance and delivery quotes with currency, exclusions and expiry.',
            'The previous buyer-paid import costs now affect seller margin at the same price.',
            ICC, 'Missing costs stay unknown. The agreed bank fee bearer does not change.')
    else:
        add('dap', 'broker', 'Verify buyer import arrangements', 'Buyer and destination broker',
            'Confirm the importer, clearance plan, import charges and the agreed unloading point.',
            'Under DAP the buyer handles import clearance. The seller arranges carriage to the named place.',
            ICC, 'Verify local importer eligibility separately. DAP does not allocate bank fees.')
    add('delivery', 'delivery', 'Verify handover at the named point', 'Seller and carrier',
        'Confirm the exact address, handover time and evidence of arrival ready for unloading.',
        'DAP and DDP both require delivery to the agreed destination.',
        ICC, 'Check unloading costs already included in carriage. A port arrival alone may be insufficient.')
    for row in DESTINATIONS[lane]:
        add(*row)
    return dict(supported=True, issues=[], rules=rules)


# Each tuple supplies one review action with the relevant primary reference.
DESTINATIONS = {
    'US': (
        ('us_entry', 'customs', 'Identify the US importer of record', 'US importer and broker',
         'Check entry authority, representation, shipment documents and responsibility for duties and taxes.',
         'The party receiving the goods may lack the right to make entry.',
         'https://www.cbp.gov/sites/default/files/documents/icp073_3.pdf#page=9',
         'Confirm current requirements for the specific entry type with a licensed broker.'),
        ('us_labels', 'labels', 'Check US textile disclosures', 'Manufacturer and US importer',
         'Review the label artwork for fibre content, country of origin and the responsible business.',
         'FTC requirements depend on the product and stage of sale.',
         'https://www.ftc.gov/business-guidance/resources/threading-your-way-through-labeling-requirements-under-textile-wool-acts',
         'Intermediate goods may need invoice disclosures. Confirm whether the finished product is covered.'),
        ('us_tariff', 'origin', 'Review current US tariff and origin', 'US customs broker',
         'Record manufacturing locations, material records and dated HTS review, including applicable additional duties.',
         'The current US tariff schedule and origin evidence inform the import estimate.',
         'https://hts.usitc.gov/', 'Recheck at entry. Dispatch from India alone does not determine origin.'),
        ('us_isf', 'dispatch', 'Review US Importer Security Filing', 'ISF importer or agent',
         'Confirm the actual vessel loading time, arrival, filing scope and acknowledgement.',
         'Standard container imports generally require eight elements at least 24 hours before loading and two more by 24 hours before arrival.',
         'https://www.help.cbp.gov/s/article/Article-1868?language=en_US',
         'Check short voyages, bulk cargo and special entries separately. Do not calculate from departure alone.'),
    ),
    'AE': (
        ('ae_labels', 'labels', 'Check UAE textile conformity', 'UAE importer and conformity specialist',
         'Verify whether ECAS applies to the furnishing. Check the label, testing evidence and conformity record.',
         'The Ministry of Industry and Advanced Technology lists furnishing among textile product categories.',
         'https://eservices.moiat.gov.ae/backend/api/v1.1/UploadAttachment/GetAttachmentByRecordId?download=true&recordAttachmentId=645406#page=1',
         'Confirm current scope, exemptions and label language before production.'),
        ('ae_origin', 'origin', 'Review origin evidence for Dubai', 'Customs broker',
         'Check material sourcing, processing records and the agreement-specific proof for any requested preference.',
         'Preferential treatment depends on evidence under the relevant origin rules.',
         AE + 'OpenData/Publications/Customs_Policies_Booklet_EN.pdf#page=52',
         'Confirm current requirements with Dubai Customs. Do not assume CEPA savings.'),
        ('ae_import', 'customs', 'Prepare Dubai mainland declaration', 'Dubai importer and broker',
         'Validate local importer arrangements, invoice, packing list, certificate of origin and applicable permits.',
         'Dubai Customs lists the supporting documents for a declaration.',
         AE + 'mobile/Pages/ServiceDescription.aspx?serviceid=18',
         'Free zones, transit, temporary admission and re-export need separate reviews.'),
    ),
    'LK': (
        ('lk_labels', 'labels', 'Check Sri Lanka import controls', 'Sri Lankan importer and broker',
         'Request a current tariff-line check for controls, applicable inspections and local labelling requirements.',
         'The tariff guide includes import licence and standards indicators by product.',
         'https://www.customs.gov.lk/customs-tariff/import-tariff/',
         'Confirm label applicability independently. Refresh the tariff for the actual entry date.'),
        ('lk_origin', 'origin', 'Check any Sri Lanka preference', 'Importer and broker',
         'Verify the eligible goods list, origin evidence and current agreement conditions.',
         'Sri Lanka Customs describes concessions only for selected goods.',
         'https://www.customs.gov.lk/about-us/directorates-and-divisions/declaration-directorate/d-branch/',
         'An Indian shipment alone does not qualify for a preferential rate.'),
        ('lk_manifest', 'dispatch', 'Check the inward cargo report', 'Licensed cargo reporter',
         'Confirm actual voyage duration, departure from the last foreign port, first arrival and manifest acknowledgement.',
         'For a voyage under 72 hours, report on departure from the last foreign port. Otherwise report at least 72 hours before first arrival.',
         LK, 'Verify voyage details with the carrier. Do not infer duration from the port pair.'),
        ('lk_import', 'customs', 'Verify arrival and delivery order', 'Sri Lanka Customs House Agent',
         'Collect arrival confirmation and the shipping agent’s delivery order before declaration.',
         'Sri Lanka Customs identifies both prerequisites for an import entry.',
         LK, 'Check special regimes separately. An entry record does not prove release.'),
    ),
    'GB': (
        ('gb_labels', 'labels', 'Check Great Britain fibre labels', 'Manufacturer and retailer',
         'Review fibre content and component-specific labelling with the buyer.',
         'UK business guidance covers textile fibre information in England, Scotland and Wales.',
         GB + 'guidance/textile-labelling', 'Check component and intermediate supply rules. Northern Ireland is excluded.'),
        ('gb_eori', 'broker', 'Verify the GB importer', 'Importer and customs agent',
         'Confirm the GB EORI, authority to represent the importer and customs declaration arrangements.',
         'A commercial importer needs appropriate registration for Great Britain.',
         GB + 'import-customs-declaration', 'Northern Ireland and transit arrangements require separate review.'),
        ('gb_origin', 'origin', 'Check tariff and origin for Great Britain', 'Customs agent',
         'Obtain a dated tariff assessment for the goods, origin evidence and applicable measures.',
         'The Trade Tariff helps check duty and VAT against the reviewed commodity code.',
         GB + 'trade-tariff', 'Confirm any preference separately. Rates depend on the entry date.'),
        ('gb_ens', 'dispatch', 'Verify the entry summary declaration', 'Shipping company or agent',
         'Confirm the vessel, transport type, loading time and declaration acknowledgement.',
         'For ordinary deep-sea container cargo, HMRC requires submission at least 24 hours before loading.',
         GB + 'guidance/safety-and-security-declarations/safety-and-security-import-requirements-entry-summary-declarations',
         'Check transhipments, short sea, bulk and waivers. Departure alone cannot establish the cutoff.'),
    ),
}
