<img align="right" width="245" src="PaytmFlow/static/voyage.svg" alt="A textile shipment from India to Dubai">

# Paytm Flow

**Which shipment did the buyer pay for?**

Paytm Flow helps Indian exporters turn a buyer's message into an order, check proposed changes, and reconcile the final bank credit with the right invoice. The merchant can trace a recommendation back to the original evidence before recording a decision.

**Team CONGNIVISTA** · Aadityaa H, Pulkit Jain and Kanak Malpani

Paytm Build for India AI Hackathon · Cross-Border and International · SMB imports and exports

[Run locally](#run-locally) · [Demo guide](PaytmFlow/JUDGE-RUNBOOK.md) · [Paytm integration](PaytmFlow/PAYTM-INTEGRATION.md) · [Tests](#verification) · [Vercel](#deploy-a-demo-on-vercel)

<br clear="right">

## The $1,165 puzzle

Meera sells textiles in Panipat. Her Dubai buyer has two open invoices, and her bank has just credited **$1,165**. Which invoice should she close?

| Invoice | Goods | Amount |
| --- | --- | ---: |
| [INV-041](PaytmFlow/samples/INV-041.pdf) | Indigo runners | $1,165 |
| [INV-042](PaytmFlow/samples/INV-042.pdf) | Yellow cushion covers | $1,200 |

> TX-73 covers the yellow cushions. The indigo runners will be paid next Friday.

The buyer's words point to **INV-042**. The [bank advice](PaytmFlow/samples/TX-73.pdf) shows $1,200 sent and a $35 deduction. Meera had agreed to bear the charge. After she confirms the allocation, the principal on INV-042 is settled and the $1,165 runners invoice remains open.

### Try it in one minute

1. Open [Practice](http://127.0.0.1:8797/?practice=1) after starting Flow. Choose **Match a payment → Load sample PDFs**.
2. Read the buyer confirmation and select **Analyse receipt**. Compare the candidate invoices and the fee evidence.
3. Choose **Withhold fee proof**. The approval pauses. **Restore fee proof** to recheck the same payment.
4. Choose **Confirm allocation → Confirm in ledger** to record a fictional allocation. For a second run, use **Data & privacy → Clear fictional practice** if you want to discard your practice history.

All examples above are fictional. The separate [Customs replay](PaytmFlow/evidence/knine.json) uses a public order and labels reconstructed evidence. See the [source order, pages 10–11 and 25–26](https://www.kolkatacustoms.gov.in/storage/uploads/custom_notice_order/20251014152345.pdf#page=25).

## Run locally

Use **64-bit Python 3.12**. The model weights are included in the repository. Installation needs internet access. The written demo, matching engine and document review then run offline.

```sh
git clone https://github.com/UKIbash/PaytmFlow.git
cd PaytmFlow/PaytmFlow
```

**Windows** · Run `Setup Flow.cmd` once. Then run `Start Flow.cmd` and keep the server window open.

**Manual setup** · Run these commands from the directory containing `app.py`. On Windows, replace the activation line with `.\.venv\Scripts\Activate.ps1` in PowerShell.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open [the export workspace](http://127.0.0.1:8797/?practice=1). The local server accepts requests on `127.0.0.1:8797`. Press Ctrl+C to stop it.

## Follow a complete export

| Step | What to try | What Flow checks |
| --- | --- | --- |
| Order | **AI Order Desk → Practice examples → Confirmed terms → Read order** | Buyer, payer, goods, currency, due date and fees against the invoice |
| Preflight | Try **Different payer** in a separate rehearsal | A different company needs documentary verification |
| Shipment | **Confirm order → Plan export → Preview Dubai example** | Owners, prerequisites, deadlines and outstanding evidence on a Gantt timeline |
| Negotiation | Save the journey and open **AI risk review → Dubai change** | A proposed DAP to DDP switch reopens import feasibility, cost and timing questions |
| Payment | **Match receipt → Analyse receipt** | Buyer intent, transfer reference, currency, gross amount, deductions and prior allocations |
| Contribution | Compare the approved estimate and reviewed actuals in **Profitability** | A $35 bank fee against a $20 estimate reduces contribution from $310 to $295 |

Use the [full rehearsal sequence](PaytmFlow/JUDGE-RUNBOOK.md) to set up the estimate and actual costs before approving the receipt. The [route guide](PaytmFlow/MARKETS.md) describes coverage for woven cotton cushion covers in the US, Dubai mainland, Sri Lanka and Great Britain.

## How a decision is made

```mermaid
flowchart LR
    A[Buyer message or voice] --> B[Reviewed order]
    B --> C[Shipment plan and quote]
    B --> F
    D[Invoices and bank evidence] --> E[Document extraction]
    E --> F[MiniLM candidate ranking]
    F --> G{Evidence and ledger checks}
    G -->|Missing or conflicting| H[Request proof]
    H --> E
    G -->|Checks pass| I[Merchant review]
    I --> J[Allocation and evidence PDF]
    C --> K[Contribution review]
    J --> K
```

- **Language.** The included [MiniLM encoder](PaytmFlow/encoder.py) compares the payment clause with candidate goods descriptions. The [model card](PaytmFlow/model/README.md) and [Apache 2.0 licence](PaytmFlow/model/LICENSE) accompany the weights.
- **Evidence.** [Document extraction](PaytmFlow/documents.py) reads digital PDFs, scans, images, text and CSV. [Decision checks](PaytmFlow/engine.py) use integer minor units and hold ambiguous or conflicting evidence.
- **History.** The [ledger](PaytmFlow/ledger.py) tracks earlier allocations, partial payments and reversals. The laptop edition uses an encrypted SQLite workspace tied to the browser profile.
- **Paytm.** The INR settlement exercise compares payment attempts, payout rows and bank credits. Try **Paytm settlements → Wrong attempt** to see why a matching amount can still fail. [Integration notes](PaytmFlow/PAYTM-INTEGRATION.md) separate synthetic examples, optional read-only staging and proposed production work.

## Optional services and privacy

No API key is required for the written order or receipt exercises.

| Feature | Configuration |
| --- | --- |
| Gemini voice typing | Follow [voice setup](PaytmFlow/VOICE.md). An explicit transcription request sends the chosen audio to Google. Review every name, digit and fee term. |
| Jev cross-check | Optional in [the classic exercise](http://127.0.0.1:8797/classic). See [local setup](PaytmFlow/README.md#optional-jev-in-the-separate-ai-challenge) for consent and configuration. |
| Paytm staging | Configure a single authorised test transaction using the [merchant integration guide](PaytmFlow/PAYTM-INTEGRATION.md). |

**Use fictional data in the hosted demo.** The prototype records review decisions. It does not transfer funds, send messages, file reports or certify compliance. Keep credentials, database files, private documents and downloaded evidence out of Git.

## Verification

From the app directory, run the 18 isolated test suites with the project's Python environment.

```sh
python tests/run_all.py
```

They cover order interpretation, evidence conflicts, duplicate prevention, partial receipts, reversals, journeys, contribution, PDF exports and voice controls. The [review notes](PaytmFlow/REVIEW.md) explain test limits and production requirements.

## Deploy a demo on Vercel

From the repository root, with the app's Python environment active and the Vercel CLI installed, build the separate web edition and run the local smoke test.

```sh
python PaytmFlow/hosting/prepare.py
python PaytmFlow/hosting/smoke.py
```

Deploy **only** the generated `output/paytm-flow-congnivista` directory. Select the intended account and project when prompted.

```sh
vercel deploy --cwd output/paytm-flow-congnivista
```

The web edition processes documents on Vercel. It retains encrypted state for the browser tab and uses English OCR with a 2.8 MB upload limit. Without a server-side Gemini key, the bundled voice sample displays a clearly labelled prepared transcript. The local application retains its own storage and voice configuration.

For a public deployment, pass its HTTPS origin to `python PaytmFlow/hosting/smoke.py` to exercise the fictional order, preflight, journey, receipt, contribution and PDF flow.
