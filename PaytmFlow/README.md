# Paytm Flow

**Every export payment should come with proof.**

CONGNIVISTA · Aadityaa H, Pulkit Jain, Kanak Malpani  
[Paytm Build for India AI Hackathon](https://devsemble.com/hackathons/paytm-build-for-india-ai-hackathon-bengaluru-by-paytm) · Track 6, Cross-Border and International · SMB imports and exports · Export receipts

## Start on Windows

On the prepared laptop, double-click **Start Flow.cmd** and keep the server window open. Visit [Paytm Flow](http://127.0.0.1:8797/). Use Ctrl+C to stop the server.

On another laptop, extract the ZIP to a writable folder. Install 64-bit Python 3.12 and run **Setup Flow.cmd** with internet once. This creates a virtual environment, installs pinned dependencies and runs all 18 test suites. Run **Start Flow.cmd**. Keep the whole folder together. The included model, local OCR and public case data work offline. Gemini voice typing, external sources, optional Paytm staging and the hosted Jev check require connectivity.

## Voice demo

Open [Practice](http://127.0.0.1:8797/?practice=1) and choose **Try a sample voice note**. Play the 19-second Hindi-English clip, select **Transcribe with Gemini**, check the draft, then choose **Use text** and **Read order**. The app compares it with the practice invoice. No recording goes to Gemini until you select Transcribe. [Voice setup and privacy](VOICE.md) explains the optional server key. The ZIP contains no key.

If internet access is unavailable, choose **AI Order Desk → Practice → Confirmed terms** under **Practice examples**, then **Read order**. Find the Customs exercise under **Reconciliation → Public case**. The extra tools and checks are under **More tools**.

For manual setup, install requirements.txt into a Python 3.12 virtual environment. Run these commands from PaytmFlow with that environment activated.

```powershell
python tests/run_all.py
python app.py
```

See [JUDGE-RUNBOOK.md](JUDGE-RUNBOOK.md) for the demo, evidence, proposal assumptions and pilot. Read [REVIEW.md](REVIEW.md) for findings, what the tests demonstrate and rollout blockers. The main dashboard includes **AI challenge** and **Decision checks**. The [earlier settlement exercise](http://127.0.0.1:8797/classic) retains the equal-amount test, optional Jev cross-check and simulated Paytm settlement.

## Paytm integration

Open **Paytm settlements** in the sidebar. Try **Wrong attempt**. A signed test response says success and the bank amount matches, yet the transaction ID differs. Flow stops. The exercise signs fictional data locally with the Paytm checksum SDK. **My uploads** compares a normalised INR settlement report with a posted bank credit. Link a matching INR order after review, flag discrepancies and export a record. **Gateway status** can query one preconfigured staging order. No credentials are included.

Read [PAYTM-INTEGRATION.md](PAYTM-INTEGRATION.md) for the architecture, trust boundaries, test configuration, API references, proposed Paytm deployment and rollout gates. Keep the USD export and INR payout exercises separate.

## Order to reported contribution

1. **AI Order Desk** opens Practice from the public workspace. Choose **Different payer** to test a hold or **Confirmed terms** to start the Dubai example. The bundled INV-042 is parsed independently. **My uploads** supports a pasted order or local screenshot OCR, and one invoice upload or independent manual invoice entry. Confirm the merchant, payer, goods and quantity, one ISO currency, total, fee agreement and payment dates. Check the original message and invoice snippets. Supported cases include English and selected Latin-script Hinglish phrases. Unread scripts, multiple products, cancellations, mixed currencies and ambiguous instructions need clarification. OCR can omit words.
2. **Payment Preflight** uses a local MiniLM encoder for semantic ranking and goods comparisons, structured extraction and deterministic checks. Enter a schedule as one YYYY-MM-DD amount per line. The sum must equal the order and dates must increase. Missing fields require a verification note. Replace contradictory original sources instead of typing over evidence. Confirming creates an immutable local agreement. Original buyer and invoice terms cannot be replaced by a plan edit. New commercial orders need a new invoice reference.
3. **Plan export** opens a route, costs and evidence timeline for the confirmed order. The Practice clock is 1 December 2026. Sample dates, delivery point, booked amounts and costs are fictional inputs. My uploads uses the computer date and starts blank. **Export journeys** reopens saved orders in that workspace. The internal guidance snapshot covers India-origin ocean B2B shipments of empty, woven 100% cotton indoor cushion covers to the US, mainland Dubai, Sri Lanka or Great Britain. It requires rechecking outside 1 December 2026 through 20 March 2027. This is an internal freshness window. Confirm legal applicability and effective dates with the responsible specialists. [Market rationale and sources](MARKETS.md) explain the scope.
4. **Route checks** identifies the owner, evidence, assumptions, exceptions and source for each issue. **Gantt** and **List** expose the same timeline. Open a task to assign an owner, change planned dates, add a prerequisite or record a dated finding. Required prerequisites remain in place. Plan dates shift by calendar days when blocked by later dates. Explicit delivery and payment targets stay fixed. Forecasts use no automatic lead times, holiday calendars, rate tables, customs predictions or official countdowns. Private evidence uploads retain a 600-character excerpt, name, extraction method and fingerprint after confirmation. An actual date is a merchant assertion. Payment milestones require linked approvals.
5. **AI risk review** compares an English instruction with the order and its current plan. The local encoder ranks buyer clauses. Evidence checks limit proposed term changes to supported patterns. English replies and English/Hindi clarification templates are editable. Drafts remain unsent and are flagged after a version change. **Buyer change** previews a narrow DAP/DDP switch with an explicitly named warehouse, unchanged price and unchanged deadline. Other revisions require human review in **Edit plan**. Saved revisions preserve earlier evidence and flag affected tasks for recheck. Neither route choice nor delivery term proves a banking obligation.
6. **Profitability** locks the first approved estimate and tracks cost reviews. Use documented original-currency amounts. Explicit zero is different from missing. Costs include production and export, transport, applicable import and clearance, separate FX, other and bank charges. The journey shows a subtotal before bank and FX costs. Profitability shows contribution after reported order costs. It cannot determine tax, recoverability, exchange rates, overheads or accounting profit. Actual bank costs come only from linked, approved receipts. Conditional fee follow-up is excluded from income. A new cost review is required after changing the commercial plan. **Deal PDF** summarises the evidence and unsent drafts. Downloaded files are unencrypted.
7. **Match receipt** imports a credit and candidate documents from any provider. The buyer’s original promise never substitutes for payment evidence. Use **Link an existing receipt** for earlier records. Confirming a receipt updates the money timeline and profitability. A withdrawal or dispute reopens dependent checks. Once related receipt evidence exists the original payment-request download becomes an order record. **New review** continues to work independently.

## Inputs

- **Public case** replays published amounts. **Practice** holds the exact packaged sample files. **My uploads** holds other files. Do not mix bundled examples with real records. Edited copies of example files have different fingerprints and will be treated as personal uploads. **AI challenge** runs on demand without creating a stored case.
- Enter **New review**. Add 1–6 invoice records and a bank credit. Invoice and bank CSV templates are included in samples. A statement can have 1–25 credit rows, each with a separate message and transfer reference. For batches, attach supporting documents to individual saved cases after import.
- Add an optional shipping bill and fee certificate. One file represents one record except for batch CSV. Supported formats include PDF, PNG, JPG, WebP, UTF-8 TXT and CSV. Limits are 10 MB, 6 pages, 22 megapixels and 200 KB for text or CSV. Use one original currency with up to two decimal places. Supported codes are USD, EUR, GBP, AUD, CAD, INR, SGD, AED, CHF, NZD and HKD.
- A useful invoice includes invoice number, buyer, goods description, shipping bill, amount, currency and fee terms. Bank advice needs transfer reference, remitter, gross instructed amount, fee (including explicit zero), credit and currency. CSV headers in samples are the most reliable starting point. Use the original buyer message identifying the bank reference and goods. If unsure, leave it blank so the review stays open.
- Expand each extracted record and check the source text. PDF text parsing and label matching work best on English records. Scans use RapidOCR. The viewer displays the extracted text, not an authenticated facsimile. Source locations point to matching text occurrences and can be ambiguous. Verify against your original before confirming. Corrections are marked in the PDF. Material changes such as adding a fee unsupported by the advice will stop approval. Replace inconsistent evidence with a corrected source file. Add a certificate for a fee missing from an otherwise valid bank advice.
- A shipping bill check conservatively holds any FOB mismatch for a person to assess. Foreign exchange, combined credits, unsupported currencies, ambiguous matches, unknown fee terms and unrelated payer cases require separate review. Explicit instalments can update the balance of one invoice across several transfers. Repeated references with the same reviewed fields and message are skipped. Changed records using the same reference start a conflict review. Check the original and incoming evidence independently and record your decision. Invoice identity uses the buyer and invoice ID. Confirmed reviews require a reasoned reversal before a merchant can replace evidence. Reverse any dependent allocations in reverse order first. An invoice’s current principal is shown across its confirmed receipts. The CSV reports open principal once per allocated invoice.
- Drafts, review PDFs and CSV exports are local. No live funds, regulator connections, production Paytm credentials, email, automatic charge write-offs, eligibility checks, official closure or bank-document authentication are involved. The next-order reference is a proposal. The browser contains no provider secrets.

## Data handling and limitations

Use redacted or fictional files, with permission. The server listens on 127.0.0.1 only. There is no production identity service, remote recovery, organisation-wide ledger, secure erasure guarantee or tamper-proof audit.

The dashboard encrypts saved records with [Fernet authenticated encryption](https://cryptography.io/en/latest/fernet/). A random HTTP-only browser credential is used to derive separate keys for each workspace. The database stores opaque profile and reference indexes. On first access by a returning profile, its previous rows are migrated in a transaction. Inactive older profiles and old backups can still contain unencrypted records. Never share a database or an active browser profile. Do not upload sensitive financial records.

**Data & privacy → Add a passphrase** adds a second, local protection layer to My uploads. Use a unique passphrase of at least 12 characters. A salted scrypt derivation uses both the passphrase and browser credential. After setup the private workspace can be locked manually and requires unlocking after server restart or inactivity. There is no password reset. Anyone with access to an unlocked session may access saved records. Public and Practice remain available while locked. Never use your banking password. The browser credential lasts 30 days after the last state request. Clearing cookies or losing that profile can make your records inaccessible, even if you know the passphrase.

Incoming files are parsed locally. Unsaved extractions expire on the next request after 30 minutes or on server shutdown. The sibling .flow-data/desk.sqlite database persists extracted evidence, buyer messages, conflicts, draft details, actions and allocations. Use **Data & privacy** before handing the laptop to someone else. Clearing the public exercise leaves your saved reviews alone. Downloads remain unencrypted on disk. FLOW_DATA selects another data directory before startup. The separate /classic exercise uses temporary memory and its own reset.

For a production pilot, obtain explicit permissions and privacy review, minimise data, implement organisational access control, managed keys, recovery, retention and deletion controls, protect the document parser, authenticate bank sources, replace browser identity with a merchant ledger, and validate matching on independently labelled cases. A human must confirm each recommendation. A confident match does not establish legal validity.

## What runs

The dashboard uses the included [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) encoder under Apache 2.0. The model card and licence are in model. NumPy inference uses the included six-layer weights, tokenizer, approximate GELU and mean pooling. The buyer’s current-payment clause and goods descriptions are embedded locally. Scores rank the candidates. Low similarity, close alternatives and conflicting references block recommendations. Exact amount checks operate on integer minor units. The public order replay is a separate arithmetic exercise.

The 18 suites cover voice input, 18 designed decisions, OCR, PDF and API checks, plus unit and integration tests for storage, language, intake, balances, conflicts and the synthetic comparison. They do not measure real-world accuracy. The demo remains a local prototype.

## Optional Jev in the separate AI challenge

No Jev key is needed for the live local model. To try [Jev Choice](https://docs.typesafe.ai/primitives/choice), supply TYPESAFE_API_KEY and FLOW_ENABLE_JEV=1 through a secure local process environment before starting a fresh server. Do not commit keys. The optional button asks for consent before sending note text, transfer reference, descriptions and the fee term. No document bytes are sent. Use only synthetic data approved for TypeSafe. Calls can cost money. An unknown choice, disagreement, invalid response, confidence below 0.90 or network error blocks the hosted recommendation. Run check explicitly returns to the local engine. The hosted service has not been verified with a live account.
