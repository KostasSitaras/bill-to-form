# Bill to Form

### From an electricity bill to a reviewable form.

A document-to-form application built with **React, TypeScript, FastAPI and Pydantic**. It separates AI suggestions from the human decision: inspect the document, review the evidence, edit the fields and explicitly confirm the submission.

[![Verification](https://github.com/KostasSitaras/bill-to-form/actions/workflows/verify-and-publish.yml/badge.svg)](https://github.com/KostasSitaras/bill-to-form/actions/workflows/verify-and-publish.yml)

**[Portfolio demo](https://kostassitaras.github.io/bill-to-form/)** · [Greek setup guide](docs/local-run.el.md) · [Architecture & production plan](docs/part-b.md) · [Verification record](docs/verification.md)

> **Project status:** the offline application is implemented and tested. Real model accuracy, latency and token costs have **not** been benchmarked. The public demo uses original synthetic examples; it does not call an AI API.

---

## Why this project exists

Reading the most prominent address on a bill is not enough. A customer's mailing address can differ from the electricity supply address. A syntactically valid JSON response can therefore still produce a wrong contract form.

Bill to Form makes that distinction explicit. It keeps field evidence and warnings next to editable inputs, preserves the supply number as text and requires a human to confirm the final values.

## What you can try

| Feature | Public GitHub Pages demo | Local full application |
| --- | --- | --- |
| Original synthetic examples | Yes | Yes |
| Edit and confirm a form | In-memory simulation | SQLite persistence |
| Preview a selected image/PDF | In your browser | In your browser |
| Extract a new document with AI | No | Optional; disabled by default |
| Upload documents to a server | No | Only when live extraction is enabled |
| API key / payment needed for demo | No | No |
| Model benchmark evidence | Not claimed | Script available; real runs pending |

**Public demo:** choose an example, inspect the address warning, change a field and confirm. A simulated submission disappears on reload. It creates no electricity contract and stores nothing in a backend.

**Local application:** FastAPI performs validation, makes the optional provider request and stores confirmed submissions. The API key stays on the server.

## Stack

| Layer | Technology | Purpose |
| --- | --- | --- |
| Interface | React 19, TypeScript, Vite | Editable form and explicit UI states |
| Document preview | PDF.js, image previews | Read the source beside the fields |
| HTTP API | FastAPI | Upload validation, extraction and submission endpoints |
| Data contracts | Pydantic | Structured model output and validated submissions |
| Persistence | SQLite | Local drafts and idempotent submissions |
| Model integration | OpenAI Responses via HTTPX | Image/PDF input and strict JSON schema |
| Delivery | Docker, GitHub Actions, GitHub Pages | Reproducible app and static portfolio demo |

## Architecture

```mermaid
flowchart LR
  B[Browser: preview and editable form] -->|Optional upload| A[FastAPI]
  A --> V[File validation]
  V -->|Live mode only| M[OpenAI Responses API]
  M -->|Structured result and usage| A
  A -->|Draft result| D[(SQLite)]
  A -->|Evidence and warnings| B
  B -->|Human-confirmed fields| A
  A -->|Idempotent submission| D
```

GitHub Pages runs a separate, static adapter. It uses synthetic fixtures and browser memory instead of the API and database. It cannot run FastAPI or protect a server-side API key.

## Quick start

Requires **Python 3.12** and **Node.js 24 LTS**.

```bash
git clone https://github.com/KostasSitaras/bill-to-form.git
cd bill-to-form
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
cd frontend
npm ci
npm run build
cd ..
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. Keep `ENABLE_LIVE_API=false` for the free, offline demo. The repository includes original synthetic sample illustrations, so no email attachments are needed.

### Windows PowerShell

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
cd frontend
npm ci
npm run build
cd ..
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

For frontend development, run `npm run dev` in `frontend` and open http://127.0.0.1:5173. Vite proxies `/api` to the backend on port 8000.

## Docker

```bash
docker compose up --build
```

Open http://127.0.0.1:8000. Compose binds the port to loopback, uses a named database volume and explicitly keeps live API calls disabled. It does not pass an API key to the container.

The image has a multi-stage frontend build and a non-root Python runtime. GitHub Actions builds it and exercises the three demo examples, confirmed submissions and duplicate protection. Check the workflow result for the Docker verification status; a Dockerfile by itself is not evidence that a container passed.

## Optional live extraction

Live use is deliberately opt-in. Set these **only in your local server environment**:

```dotenv
ENABLE_LIVE_API=true
OPENAI_API_KEY=<your authorized provider key>
OPENAI_MODEL=gpt-5.4-mini-2026-03-17
USD_TO_EUR=<documented EUR received per USD>
FX_SOURCE=<exchange rate source and date>
```

Restart the backend after changes. Never put a real key in a `VITE_` variable, the browser, a GitHub commit or the Pages workflow. The public demo requires no secret. A company deployment must use the company's own account and credentials.

The backend sends PDFs as `input_file` and images as `input_image`, requests strict JSON-schema output and uses `store=false`. This is not a promise of zero provider retention. Read the current [provider data controls](https://developers.openai.com/api/docs/guides/your-data) before processing personal data.

## Evaluation and honest measurement

The benchmark script compares identical files, preprocessing, prompt and schema. It records file hash, prompt version, model, response ID, latency, usage and the cost calculation. Running it can incur provider charges and requires two explicit opt-ins:

```bash
python scripts/benchmark.py --allow-paid-calls
```

The default benchmark is **3 documents × 2 models = 6 calls**. It stops on the first failure and never silently retries. Only run it when you have authorized funding and the corresponding input PDFs. Three examples are a smoke test, not evidence of accuracy across the Greek electricity market.

Private evaluation labels can be supplied as ignored `evaluation/private_ground_truth.json`, with the corresponding PDFs in the repository root. They override the public fixtures for local evaluation. Neither those labels nor the source PDFs are included in this public repository.

The checked-in labels are **manually authored synthetic expectations**, not AI results. `mode=demo` and `metrics=null` make this distinction machine-readable.

### Cost calculation

```text
USD = ((input_tokens - cached_tokens) × input_rate
       + cached_tokens × cached_rate
       + output_tokens × output_rate) / 1,000,000
EUR = USD × documented USD_TO_EUR
```

Rates, cache rules, regional surcharges and exchange rates must be verified for the actual run. The production cost scenario in the architecture document is a budget estimate, not an observed invoice.

## Validation and failure handling

- Accepts PDF/JPG/PNG; checks file content as well as extension.
- Limits uploads to 15 MB, PDFs to 10 pages and images to 25 megapixels.
- Corrects EXIF orientation, flattens transparency and normalizes images before live extraction.
- Preserves supply numbers as strings, including zeros and the separately printed final digit.
- Returns missing/unreadable values as `null`; does not fill a form from an unrelated or multi-supply document.
- Handles refusal, malformed/incomplete output, authentication errors, 429 and timeouts.
- Does not automatically retry potentially charged requests.
- Requires human confirmation and prevents duplicate local submissions with a unique request ID.

The 8–12 digit check is a broad format check. It does **not** verify an actual supply, its holder or a DEDDIE checksum.

## Tests

```bash
.venv/bin/python -m pytest
cd frontend
npm run build
```

On Windows use `.venv\Scripts\python.exe`. The offline suite includes **28 tests** and makes no provider calls. HTTP mocks verify the provider request contract and failure paths; they do not measure model accuracy.

To smoke-test a running local/container server:

```bash
python scripts/smoke_http.py
```

To build the static Pages version yourself (PowerShell):

```powershell
cd frontend
$env:VITE_PUBLIC_DEMO='true'
$env:PAGES_BASE_PATH='/bill-to-form/'
npm run build
npm run preview
```

## Privacy, performance and accessibility

The interface includes privacy/cookie notices, demo-use information, creator attribution and dependency notices. No tracking cookies, analytics or browser local/session storage are added by the application. GitHub Pages has its own hosting/privacy behavior, described in the public-demo notice.

The UI is responsive and was inspected at 360 px, 768 px and 1366 px. PDF rendering and legal information load on demand. The local backend compresses responses, caches hashed static assets and marks API responses `no-store`. These measures do not establish performance on every physical device or slow network. See the [verification record](docs/verification.md) for the scope of the checks.

For local persistence, drafts expire after 24 hours and confirmed submissions after 30 days when cleanup runs. Schedule `scripts/cleanup.py` for idle-period cleanup. Browser-only Pages submissions are not persistent. See [privacy and production requirements](docs/privacy-and-release.md).

## Project map

```text
backend/              Validation, provider integration, API and SQLite
frontend/src/         React form, PDF viewer, legal notices, static adapter
frontend/public/demo/ Original synthetic sample illustrations
evaluation/           Public expected values; optional ignored private labels
scripts/              Benchmarks, HTTP checks, license inventory and packaging
tests/                Offline API, data and failure-path tests
docs/                 Architecture, verification and Greek instructions
.github/workflows/    Tests, Docker smoke check and Pages deployment
```

## Current limitations

This is a portfolio/local demonstration, not a production energy-sales platform. It has no production login, tenant isolation or cloud queue. The production document describes those as future infrastructure. Real model benchmarks, operational load testing and a company-specific legal/privacy review remain required before production use.

## Author and third-party rights

**Κωνσταντίνος Σιταράς / Konstantinos Sitaras** — [GitHub](https://github.com/KostasSitaras)

No open-source license or transfer of rights has been selected for the original application code. See [COPYRIGHT.txt](COPYRIGHT.txt). Third-party software retains its own licenses and attributions: [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt). Publishing the code does not change those upstream terms.
