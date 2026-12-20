# Paytm Flow | Merchant integration guide

**CONGNIVISTA · Track 6 · SMB exports · Reviewed 20 December 2026**

A merchant may bring last month's bank advice from any provider. Flow helps the merchant understand the short credit and preserve its evidence. For an eligible next order, Paytm can carry the same reference through collection and settlement. The practical test is whether the merchant returns for a real, eligible transaction after receiving help.

## Explain it to the panel in 20 seconds

> Our first integration is read-only. A buyer's message establishes intent. Paytm can tell us which payment attempt succeeded. The settlement statement explains fees and groups transactions. A separate bank entry identifies the deposit. Flow stops at the first contradiction and tells the merchant which evidence to get. The merchant controls the books. The authorised bank handles regulatory reporting.

## What runs today

One local Flask application, served by Waitress. The browser never receives a merchant key. Opening the app, reviewing documents and running the SDK exercise need no network after installation. Staging requires a separate explicit click and a configured server. The optional hosted Jev exercise in /classic has its own consent and configuration.

```text
Paytm for Business style merchant UI
    |
    +-- Order Desk -> local OCR and MiniLM -> preflight -> confirmed agreement
    |       +-- journey, quote revisions, risk review, reply drafts and cost history
    |       +-- invoice + buyer message + bank advice -> checks -> human allocation
    |
    +-- Paytm settlements
            +-- synthetic signed test OR one configured staging status query
            +-- normalised payout CSV + bank credit CSV -> integer checks
            +-- merchant confirms an exact INR match -> saved evidence only

Shared boundary: scoped session | encrypted SQLite records | review history | PDF
```

| Boundary | Code | Trust decision |
|---|---|---|
| Order and payment intent | orders.py, order_model.py, preflight.py, engine.py | AI finds goods and buyer intent. Original text, missing terms and contradictory evidence remain visible. A similarity score cannot authorise a payment. |
| Gateway | paytm_status.py | Server-side [Paytm checksum package](https://pypi.org/project/paytmchecksum/) signs the request and checks the response. The browser cannot supply the gateway host or order to look up. |
| Payout and deposit | paytm_bridge.py | Structured, local comparison of one merchant, payout and UTR. Exact arithmetic uses paise. Merchant-supplied files are unauthenticated. |
| Financial state | desk.py, ledger.py, orders.py, vault.py | Recheck on write, scoped preview tokens, encrypted records and a write transaction. A payout attachment never increments paid principal, closes a shipping bill or fills a profit field. |
| UI and evidence | static/paytm.js, static/paytm.css, paper.py | Separate Practice and My uploads tabs. Review PDF, order PDF with fingerprints and timestamped dispute history. |

## Three ways to test

### 1. No credentials

Open **Paytm settlements → Practice**. Two fictional INR orders total ₹15,000. The report shows ₹300 commission and ₹54 GST, leaving one ₹14,646 deposit. The two shares are ₹9,764 and ₹4,882. These are sample charges, never a rate quotation. The SDK signs a response locally with a disposable key for the first order. The second row has file evidence only.

Choose **Wrong attempt**. The signed status still says success, and the amount and UTR agree. The payment attempt ID differs. Flow holds the result. Try **Wrong UTR**, **₹1 short**, **Duplicate** and **Refund**. In **Gateway status**, choose **Alter amount** to see a signature failure. Download **Review PDF**. Nothing is allocated.

### 2. Bring two redacted CSVs

Use **Paytm settlements → My uploads**. Download the templates. Use authorised copies of one payout report and an independent posted bank credit. Enter the expected merchant ID from your account separately. The import expects the following normalised columns, in any order.

```csv
mid,orderId,transactionId,payoutId,utrNo,transactionType,status,amount,commission,gst,settledAmount,currency
```

```csv
utrNo,amount,currency
```

The payout fields follow the [Settlement Detail API](https://www.paytmpayments.com/docs/api/settlement-detail-api/). The explicit currency column is a Flow requirement. A raw portal export may need mapping. Preserve IDs as text. Use UTF-8, decimal amounts without grouping or currency symbols, ≤200,000 bytes per file, one bank row and 1–100 distinct sale rows. Enter actual zeroes explicitly. Never enter zero for an unknown fee.

- Only INR sales marked ACQUIRING and SUCCESS qualify for this narrow comparison. Each gross less commission and GST must equal its settled amount. All settled amounts must sum to the posted bank credit with the same UTR.
- Mixed batches, non-final records, split captures, refunds, missing deductions and other adjustments require separate review. Keep the original records intact. Never exclude an adjustment to manufacture a match.
- Choose a confirmed INR order only if its Flow reference is the reported order ID and its original gross agrees. A check without an order can be downloaded without saving. An attachment requires merchant confirmation. The preview expires in 30 minutes and is bound to the workspace.
- The saved order holds the matched row, batch totals, transaction references, file fingerprints, merchant and payout references. Repeating an attachment cannot create a second credit. Reuse of a payout reference as an independent bank receipt is blocked in both directions. The desktop prototype assumes one MID per private workspace.
- Open the saved order and expand **Paytm payout** to flag a discrepancy with a reason. Recheck only after independently verifying the original deposit with the provider and bank. Both actions stay in the order history. An earlier allocation needs its own reversal. Corrections that replace an entire attached batch require escalation. No bulk overwrite is available.

### 3. Read-only Paytm staging

The [Transaction Status API](https://www.paytmpayments.com/docs/api/v3/transaction-status-api/) documents a staging endpoint. This build supports a single test merchant, default key and existing test order. Use only an isolated development machine and a dedicated synthetic order. Never put a real key in chat, the browser, a sample, the ZIP or shell history.

Inject the following values into the server process through the team's secret manager, then restart the server. Leave these unset for the offline demo.

| Setting | Required value |
|---|---|
| FLOW_PAYTM_STAGE_ENABLED | 1 |
| FLOW_PAYTM_STAGE_MID | Dedicated staging MID |
| FLOW_PAYTM_STAGE_KEY | That test merchant's 16-character ASCII key |
| FLOW_PAYTM_STAGE_ORDER | Existing test order ID from the same MID |
| FLOW_PAYTM_STAGE_AMOUNT | Original INR gross, for example 10000.00 |

Select **Paytm settlements → Gateway status → Check configured test order**. The only gateway request is HTTPS POST to `https://securegw-stage.paytmpayments.in/v3/order/status`. The body contains mid and orderId. The head contains the checksum signature. No buyer text, files, passwords, amount or key are sent in the body. Rate limit is one request per ten seconds per process. Network timeout is six seconds per socket operation. A failing request never falls back to sample data.

Require a verified response signature, matching merchant, order and original amount, a supported transaction type and a consistent status. A successful sale also needs result code 01 and a transaction ID. Sparse responses, mismatches and unverifiable records are withheld. Pending, missing and refunded transactions require follow-up. Only a test status is displayed. It cannot authorise an attachment to a real merchant order.

**Verification boundary.** The signed contract, altered response, missing data, mismatches and timeout were tested offline. No staging credentials were configured for this build. Paytm staging connectivity, real response serialization, permissioning and bank data need provider validation. The [settlement endpoint](https://www.paytmpayments.com/docs/api/settlement-detail-api/) documents no staging environment and a separate client ID and bearer token. It is deliberately disconnected. The app has no production gateway URL, webhook receiver or fund-movement endpoint.

## From the laptop to Paytm

The components below describe a proposed integration. They make no assumptions about private Paytm systems.

1. **Identity and permissions.** Mount the desk behind Paytm for Business authentication. Resolve the authorised MID and organisation from server-side entitlements. Scope every order, file, event and export to that tenant. Separate preparer, reviewer and auditor permissions. Replace browser-bound keys with managed encryption and audited rotation.
2. **Order mapping.** Issue one immutable Flow order ID per versioned buyer agreement. Store the authorised provider order ID, transaction attempts, amount in minor units, currency and merchant separately. Keep a merchant-approved mapping for older references. Never infer it from amount alone.
3. **Payment events.** Receive authenticated provider events through a restricted service. Verify signatures, persist an event receipt exactly once per provider, merchant and event identity, then queue a server-to-server status check. Use idempotent consumers, retries with backoff, quarantine and replay. A callback alone cannot mark an order paid. Preserve reversals and late refunds as new events.
4. **Settlement feed.** Obtain approved read access to Paytm settlement data. Handle complete pagination, payout adjustments, refunds, chargebacks and statement revisions before reconciliation. Compare payout to an independently consented posted bank record. A mismatch creates a task. Use tenant-bound transactional uniqueness constraints for order allocations, transaction IDs and bank references.
5. **Export evidence.** Preserve foreign invoice currency, bank-reported original amount, actual conversion, charges, remittance evidence and shipment identifiers separately. Bind any conversion to documented rate, timestamp, basis and provider reference. Never infer a dollar receipt from a local INR total. Require support from trade operations for goods, destination and partner eligibility.
6. **Operations.** Add retention and deletion governance, purpose-specific consent, independent security testing, isolated document parsing, redacted diagnostics, immutable audit logs, encrypted backups, restore drills, timeouts, queue monitoring and rollback. Test duplicate and out-of-order events, merchant separation, stale quotes, large batches, provider outages and dispute handling. Start read-only in shadow mode with a disable switch.

## Authorised route and product limits

Paytm's [17 December 2025 disclosure](https://paytm.com/document/ir/stock-exchange-submissions/fy2025-26/dec/Disclosure_Reg_30_LODR_17_Dec_2025.pdf#page=1) reports PPSL's authorisation for inward and outward cross-border aggregation. Before enabling a particular export flow, PPSL and its AD Category-I bank must verify the applicable route, eligibility, collection account, customer due diligence, limits, reporting and responsibilities under the [RBI Payment Aggregator Directions](https://rbi.org.in/SCRIPTS/BS_ViewMasDirections.aspx?id=12896) and current requirements. The prototype does not claim that any given merchant or shipment qualifies.

The standard [Initiate Transaction API](https://www.paytmpayments.com/docs/api/initiate-transaction-api/) lists INR. A foreign cardholder's payment currency in [international checkout](https://www.paytmpayments.com/docs/internationalpayments/) is distinct from the seller's evidence of export realisation. Keep Meera's USD buyer receipt and the INR payout exercise separate. No funds move, messages leave the app automatically, or government records change.

For pilot design and the primary success measure, see [the judge runbook](JUDGE-RUNBOOK.md).
