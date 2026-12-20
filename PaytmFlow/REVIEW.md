# Paytm Flow · Critical review

**Decision — ready for a controlled demonstration with fictional or redacted inputs. Production release remains gated.**

Three parallel reviews covered the product and judging case, payment reasoning, and merchant operations. The priority was preventing a wrong request to a buyer or an unsupported allocation. The app is a local decision aid. It does not establish legal compliance, authenticate a bank record or submit any transaction.

## Final parallel review and Paytm integration

Three additional reviewers tested ambiguous order language, the finance ledger and journey state. The integration review covered gateway status, payout proof, session privacy and the older /classic demo. Together these added 32 test methods to the previous 103. No real funds, messages, filings or merchant credentials were used.

| Judge's challenge | Implemented response | Regression evidence |
|---|---|---|
| “What if the buyer said 100 dozen, changed the account or contradicted a trusted term?” | Ambiguous units, conflicting amounts, changed payer or payment destination and conflicting delivery clauses trigger review. The local model proposes the match. | test_ai_review.py |
| “Your Dubai shipment used to have a Chicago invoice. Would the software catch that?” | Regenerated Panipat to Dubai examples. Contradictory private route and product evidence withholds guidance. An assumption change can invalidate dependent work and reopen reporting. | test_journey_review.py |
| “What if I reverse and reapprove, upload the same transfer with revised goods or have an unlinked credit?” | Recheck history and affected invoices. A disputed record blocks competing approvals. Unlinked cash leaves the order balance uncertain until reviewed. | test_finance_review.py and test_journey_review.py |
| “Can a successful payment attempt be matched to the wrong payout?” | The local SDK exercise compares the signed attempt with the payout row. A wrong ID still fails on a matching deposit. Unsigned, inconsistent or incomplete status is withheld. | test_paytm_bridge.py |
| “What stops double credit or a second demand?” | An attached batch reserves its references against independent approval. Existing credits block conflicting attachment. Used drafts are withdrawn. Payout evidence prevents another full request. Holds and rechecks retain a history. | test_paytm_bridge.py |
| “What happens without Paytm access?” | Independent receipts, AI, document checks, the local SDK exercise and CSV review work offline after setup. Production settlement access remains separate. | [Integration guide](PAYTM-INTEGRATION.md) |

In an isolated browser workspace, file uploads were tested from INR invoice through both payout CSVs, explicit confirmation, reload, dispute and recheck. The practice USD workflow was separately tested with missing proof, proof restoration and disabled AI. The payout PDF downloaded and the phone layout was checked at 390 pixels. These are functional observations, not measured merchant outcomes.

**Remaining exposure.** Heuristics can miss language, legal-name or destination ambiguities. There is no live bank authentication, automatic cross-currency linkage, raw settlement-feed integration, webhook ingestion or independent production audit. The staging adapter requires a provider test order for live verification. A corrected batch cannot silently replace saved evidence. Use the documented manual escalation path. The local database and browser scope are suitable for an isolated prototype only.

## Additional controls in the guided journey

- **Wrong request.** A different payer requires bank review. Original evidence, agreements and saved drafts are independent. A matching approved or pending credit suppresses the full request. Customer corrections cannot override an explicit conflicting term. Revisions have preview tickets and stale-write checks.
- **False completion.** The planner records the date, owner and evidence of manual steps. Required dependencies remain fixed. Later plan changes reopen affected evidence. Model suggestions, plans and file hashes cannot establish clearance or authenticity. Automatic money milestones use currently approved linked principal only.
- **Commercial errors.** Estimate versions are linked to the original plan. Actual costs require independent entries. An open principal, dispute, missing cost or mixed currency prevents a complete reported result. Conditional bank fee reimbursement stays separate. Reviews and replies remain in the encrypted order envelope under the existing profile. Original statements and uploaded document bytes are not archived.
- **Limits to validate.** Guided country coverage is narrow and source review is manual. A broker must review actual classifications, restrictions, standards, taxes, importer eligibility and deadlines. There is no live screening, filing, scheduling, freight quote, automatic translation, payments API or delivery confirmation. The risk assistant uses a local semantic model and limited English patterns. Its editable templates and price estimates need independent review. Evidence notes, manually supplied amounts and dates can be wrong. Test against verified multilingual orders, connected bank records and independently assessed outcomes before a pilot.
- **Regression evidence.** The disposable browser rehearsal covered new order confirmation, route and cost previews, DAP/DDP changes, shifted production dates, restored history, a linked receipt, an edited unsent reply, stale-warning behaviour, phone layouts and PDF downloads. Automated checks include private scope, evidence upload and rekeying. Performance on a production portfolio remains unknown.

## What changed

| Risk reproduced | Change in the reviewed build | How to verify |
|---|---|---|
| A $300 instalment still asked for $865 after the second payment settled the invoice | Current principal comes from confirmed credits across the invoice. The original approval balance stays in the evidence history. Drafts recheck before copying or saving. | Confirm TX-74 and TX-76. Reopen the first receipt and export the PDF and CSV. |
| A changed bank credit with an existing reference looked like an ordinary duplicate | Matching reviewed fields and message skip a repeat. Changed evidence freezes the review, shows both versions and requires a reason to retain or replace a source. | Import the same reference with different fee and credit values. Inspect the conflict history. |
| A user could type a fee into a blank field and obtain a ready recommendation | Material amount edits block confirmation. A separate matching certificate can explain a missing fee. | Add charges.txt to TX-75 with its fee field left blank. |
| Failure or contradictory evidence outside the first clause could be overlooked | Whole-message checks cover conflicting IDs, goods, figures, currency, future-payment clauses and payment status. Fee terms distinguish transfer fees from freight and caps. | Try the AI challenge with Conflicting ID, then add “Payment failed.” to a positive message. |
| A statement debit, repeated field or ambiguous decimal could be mistaken for a receipt | Intake rejects ambiguous supported labels, invalid monetary formats, mixed currencies and non-final transactions. CSV messages are length-checked. | Run tests/test_intake.py and inspect the synthetic cases. |
| Equal gross and net figures linked to the same line | Field-specific spans track source labels or CSV column and row. Each file gets a SHA-256 fingerprint. | Expand TX-74. The credited value should cite column net, row 2. A fingerprint does not prove authenticity. |
| Two approvals or a previous allocation could reuse a credit | SQLite serialises ledger changes. Revision checks stop stale submissions. Allocation changes trigger rechecks. Reversals require a reason and respect later allocations. | Run test_concurrent_approval, test_parallel_invoice_blocks_double_allocation and test_live_balances_and_reversal. |
| Practice activity could pollute the merchant register | Public replay, original packaged samples and other uploads now have separate records and reset controls. | Import the supplied CSVs and switch between Practice and My uploads. A file edited outside the app has a different fingerprint. |
| Saved text, customer names and references were exposed in the local database | Local records now use authenticated encryption. The private workspace supports optional passphrase protection and manual or idle locking. | Inspect Data & privacy. The test suite covers pre-upgrade migration, lock expiry, private routes, encrypted rows and invalid passphrases using temporary profiles. |
| The original example could be solved by the gross amount alone | The live AI challenge removes shipping evidence and presents two identical totals. Changing the buyer’s words changes the suggested invoice. | Toggle the buyer message, AI and fee evidence. No new case is saved. |

## What was measured

Run `python tests/run_all.py` in the prepared environment. The local verification passed all 17 suites. The original 18 decision scenarios and OCR/PDF/API checks passed. The sixteen other suites passed 135 test methods, including table-driven checks. The browser was exercised at laptop and phone widths. These checks are complementary and overlap. They are not an independent accuracy sample.

**Decision checks** runs the engine locally on 18 hand-written cases after document extraction. Each target is either an invoice ID or a hold. The simple comparison rule only suggests a unique same-currency invoice whose face amount equals the net credit.

| Method | Expected decisions matched | Unsafe suggestions |
|---|---:|---:|
| Local MiniLM plus evidence and ledger checks | 17 / 18 | 0 |
| Unique net-credit match | 6 / 18 | 8 |

Flow abstained 10 times. Nine of those holds were expected. The missed case named an invoice ID without goods. The current model requires the product to be identifiable. An unsafe suggestion means a positive recommendation contradicted the expected invoice or ignored an expected hold. No inference about production accuracy, zero risk, prevalence or AI-only uplift follows from these designed examples. The comparison rule is intentionally basic. A serious pilot needs stronger rules-only and human baselines.

## What a production owner still needs

1. **Measurement.** Test representative, permissioned, independently labelled receipts from unseen exporters and institutions. Measure OCR and reconciliation separately, including missed matches, false approvals, time spent correcting fields and conflicting evidence. Compare with manual and rules-only review.
2. **Identity and audit.** Bind the ledger to verified merchants and authorised staff, add role separation for approval and reversal, central key management, secure recovery, independent audit retention and monitoring. This profile-bound prototype cannot share an authoritative balance across devices. Clearing the cookie can lose access.
3. **Data controls.** Review intake, retention, consent, deletion, exports, provider contracts and incident procedures. Isolate file parsing and scan untrusted documents. Apply storage and processing controls to uploaded files, logs and backups. Downloads are unencrypted. Inactive legacy profiles may still contain old plaintext data.
4. **Reconciliation scope.** Validate provider-specific identifiers, payer aliases, repeated invoice numbers, reversals, amended fee terms, one-to-many payments, FX and nonstandard decimal currencies. The prototype deliberately holds unsupported or ambiguous cases. Rules cannot capture all language, fraud or OCR errors. Source fingerprints identify bytes, not issuing institutions.
5. **Provider and regulatory route.** Validate collection eligibility, partner bank processes and current legal obligations before moving funds. Never equate a manual allocation with bank realisation, Customs approval or EDPMS closure. The optional Jev path remains a separate unverified hosted exercise. No Paytm account or government service is connected.
6. **Reliability.** Move beyond the single-process, loopback-only store with managed backups, recovery tests, request queues, rate limits, load tests and observability before customer deployment. The current data sizes and local timings do not establish production throughput.

See [JUDGE-RUNBOOK.md](JUDGE-RUNBOOK.md) for the evidence links, presentation sequence and a proposed 45-day pilot. See [README.md](README.md) before enabling a passphrase or using the examples.
