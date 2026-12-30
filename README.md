# Full-Stack RAG Q&A Assistant

![Backend Tests](https://github.com/jediluke789/full_stack_RAG_app/actions/workflows/tests.yml/badge.svg)

## Live Demo
- **Frontend:** [https://full-stack-rag-app-xi.vercel.app](https://full-stack-rag-app-xi.vercel.app)
- **API Docs (Swagger):** [https://3-147-130-96.sslip.io/docs](https://3-147-130-96.sslip.io/docs)

*(You can use **Continue as Guest** to try the app immediately without creating an account.)*

A multi-tenant Retrieval-Augmented Generation (RAG) web application built with FastAPI, PostgreSQL (`pgvector`), Google Gemini, and React. Users can upload documents, images, or web pages, ask grounded questions with multi-turn chat history, and inspect the exact cited sources behind each answer.

---

## Features

- **Multi-format ingestion:** Supports `.txt`, `.md`, `.pdf`, `.csv`, images (`.png`, `.jpg`, `.jpeg`, `.webp` via Gemini Vision), and public URLs (`http`/`https`).
- **Scoped vector search:** Every document, chunk, conversation, and message is scoped by `user_id` so users only retrieve and manage their own data.
- **Grounded multi-turn chat:** Sends the last 8 messages (`HISTORY_WINDOW`) alongside retrieved `pgvector` chunks and returns clickable source pills that open the source document viewer.
- **Authentication & guest mode:** Account signup/login with Argon2 password hashing and HS256 JWTs, plus one-click temporary guest sessions that clean up their rows on tab close via `navigator.sendBeacon()`.
- **API hardening:** Per-IP rate limiting (`slowapi`), a 10 MB upload cap that rejects oversized files before buffering the full payload, and standardized `413` / `429` / `503` JSON error handling.

---

## Architecture

```mermaid
flowchart LR
    React["React + Vite Frontend"] -->|JWT + REST| API["FastAPI Backend"]
    API -->|Argon2 / JWT| Auth["Auth Middleware"]
    API -->|Chunking & Extraction| Ingest["Ingest Pipeline"]
    Ingest -->|Embeddings / Vision| Gemini["Google Gemini API"]
    API -->|Vector Search & History| DB[("PostgreSQL + pgvector")]
    API -->|Grounded Prompting| Gemini
```

| Layer | Stack |
| :--- | :--- |
| **Backend** | Python 3.12, FastAPI, `psycopg` (v3), `slowapi`, PyJWT, Argon2 |
| **Database** | PostgreSQL with `pgvector` (`vector(3072)`) |
| **AI / Embeddings** | Google Gemini (`google-genai` SDK) |
| **Frontend** | React, Vite (modularized into `api.js` and `components/`) |
| **Testing & CI** | Python `unittest` (mocked DB/API), GitHub Actions |
| **Deployment** | Vercel (frontend), AWS Lightsail + Docker + Caddy (backend & HTTPS), Neon (PostgreSQL) |

---

## Engineering Decisions & Tradeoffs

- **Title-prefixed embeddings for disambiguation:** Small chunks lost entity context when competing documents covered similar topics. Prepending `Document: {title}` before embedding solved this without adding a separate reranker model (see [Retrieval Evaluation](#retrieval-evaluation)).
- **Closing DB transactions before LLM calls:** In `/ask`, the user message is committed before calling Gemini so database connections aren't held open during slow external API requests.
- **Bounded upload reads:** `/upload` reads `MAX_UPLOAD_BYTES + 1` bytes rather than buffering arbitrarily large files into memory before rejecting them with HTTP `413`.
- **CORS-aware error handlers:** Custom exception handling for `slowapi` `429` responses and Gemini `503` / `429` `APIError` responses attaches CORS headers and returns FastAPI's standard `{"detail": "..."}` format so the React client doesn't misreport upstream errors as network failures.
- **Guest cleanup via `sendBeacon`:** Browsers cancel standard async `fetch` calls when a tab closes. `/guest/cleanup` accepts a `POST` body containing the guest JWT so `navigator.sendBeacon()` can reliably trigger cascaded deletion on `visibilitychange`/`pagehide`.
- **Username enumeration prevention:** `/login` returns the same `401` message whether the username is missing or the password is wrong.

---

## Project Structure

```text
├── .github/workflows/tests.yml   # CI pipeline running backend unit tests
├── backend/
│   ├── api.py                    # FastAPI routes, rate limits, error handling
│   ├── auth.py                   # Argon2 hashing & JWT helpers
│   ├── gemini_rag.py             # pgvector retrieval & Gemini answer generation
│   ├── ingest.py                 # PDF/CSV/image/URL extraction & chunking
│   ├── eval_retrieval.py         # Offline Hit Rate@K and MRR@K benchmark
│   ├── schema.sql                # Reproducible PostgreSQL + pgvector schema
│   ├── .env.example              # Required backend environment variables
│   └── tests/                    # unittest suite (test_api, test_ingest, test_eval_retrieval)
├── frontend/
│   ├── .env.example              # Frontend API base URL config
│   └── src/
│       ├── api.js                # API URL, formatting, error normalization
│       ├── App.jsx               # State management & request handlers
│       └── components/           # AuthCard, Sidebar, ChatPanel, DocumentsPanel, DocumentModals
├── requirements.txt
├── Dockerfile                    # Container image for the FastAPI backend
└── .dockerignore                 # Excludes local files, venv, and frontend from build context
```

---

## Deployment
- **Frontend:** Deployed on **Vercel** from the `frontend/` directory as a Vite production build, configured with `VITE_API_URL` pointing to the HTTPS backend.
- **Backend:** Containerized with **Docker** (`Dockerfile` and `.dockerignore`) and running on an **AWS Lightsail** Ubuntu 24.04 instance.
- **Reverse Proxy & HTTPS:** **Caddy** handles automatic TLS certificates and reverse-proxies HTTPS traffic (ports 80/443) to the FastAPI container using `sslip.io` for DNS.
- **Database:** Hosted on **Neon** (managed PostgreSQL with `pgvector`).
- **CORS & Security:** Only ports 80 and 443 are exposed publicly (direct container port 8000 is closed in the Lightsail firewall), and `ALLOWED_ORIGINS` restricts API access to the production Vercel origin.

## Local Setup

### Prerequisites
- Python 3.12+
- Node.js 18+
- PostgreSQL with the `pgvector` extension enabled
- A Google Gemini API key

### 1. Database
Create a database and apply the schema:

```bash
psql "$DATABASE_URL" -f backend/schema.sql
```

*(If you use a different embedding dimension than `3072`, update `vector(3072)` in `backend/schema.sql` before running it.)*

### 2. Backend
```bash
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

cp backend/.env.example .env     # Fill in DATABASE_URL, GEMINI_API_KEY, JWT_SECRET_KEY
cd backend
uvicorn api:app --reload
```

### 3. Frontend
```bash
cd frontend
cp .env.example .env             # Defaults VITE_API_URL to [http://127.0.0.1:8000](http://127.0.0.1:8000)
npm install
npm run dev
```

---

## API Endpoints

| Method | Path | Auth | Rate Limit | Description |
| :--- | :--- | :---: | :---: | :--- |
| `POST` | `/signup` | No | — | Register a user and return a JWT |
| `POST` | `/login` | No | — | Authenticate and return a JWT |
| `POST` | `/guest` | No | `5/min` | Create a temporary guest session |
| `POST` | `/guest/cleanup` | Token in body | — | Delete a guest user and cascaded data |
| `POST` | `/ask` | JWT | `15/min` | Run RAG query and persist turn |
| `GET` | `/conversations` | JWT | — | List user's conversations |
| `GET` | `/conversations/{id}/messages` | JWT | — | Fetch messages for a conversation |
| `DELETE` | `/conversations/{id}` | JWT | — | Delete a conversation |
| `POST` | `/upload` | JWT | `10/min` | Upload and index a file (max 10 MB) |
| `POST` | `/upload-url` | JWT | `10/min` | Scrape and index a public webpage |
| `GET` | `/documents` | JWT | — | List user's uploaded documents |
| `GET` | `/documents/{id}` | JWT | — | View a document's stored chunks |
| `DELETE` | `/documents/{id}` | JWT | — | Delete a document and its chunks |

---

## Retrieval Evaluation

To measure search quality objectively rather than relying on spot-checks in the UI, this project includes an offline retrieval evaluation script (`backend/eval_retrieval.py`) backed by unit tests for its scoring logic (`backend/tests/test_eval_retrieval.py`).

### Metrics
- **Hit Rate@K:** The percentage of test questions where the expected document and keyword appear anywhere in the top `K` retrieved chunks.
- **MRR@K (Mean Reciprocal Rank):** Measures how high the right chunk is ranked (`1.0` for Rank 1, `0.5` for Rank 2, `0.33` for Rank 3, and `0.0` on a miss), averaged across all questions.

### Test Corpus & Methodology
The golden dataset (`17` questions across `4` documents) was built to exercise every supported ingestion format while testing **entity disambiguation**:
- **Two competing employee handbooks** (*Byte Bistro* and *Oak & Bean Roasters*) covering nearly identical topics—hours, alarm codes, Wi-Fi, pet policies, espresso maintenance, sick leave, and payroll—to prevent easy keyword matching.
- **An inventory CSV** (*SKU, product, price, stock, warehouse location, supplier*) testing structured row retrieval.
- **An invoice image** (*Cascade Cloud Inc.*) processed via Gemini Vision to validate multimodal ingestion end to end.

Each benchmark run adjusts one variable at a time (`TOP_K`, `chunk_size`/`overlap`, or title-prefixed embeddings) and queries PostgreSQL (`pgvector`) scoped to a single `user_id`.

### Key Takeaways
- **Distractor documents reveal real ranking pressure:** On the initial 3-document corpus, `chunk_size=800, overlap=150` at `TOP_K=3` achieved `12/12` (100.0%) Hit Rate and `0.958` MRR. Adding the second, nearly identical handbook dropped `MRR@3` to `0.882` and surfaced 1 miss (`16/17`, `94.1%`).
- **Increasing `TOP_K` recovered the miss:** Moving from `TOP_K=3` to `TOP_K=5` restored `17/17` (`100.0%`) Hit Rate and raised MRR to `0.897`.
- **Smaller chunks lost document context:** Lowering `chunk_size` from `800` to `400` (`overlap=80`) kept `100.0%` Hit Rate@5 but dropped `MRR@5` from `0.897` to `0.721`, as chunks from later sections no longer contained the business name.
- **Title-prefixed embeddings fixed disambiguation:** Prepending `Document: {title}` to each chunk text before generating embeddings improved `400/80` by **+0.147 MRR** (`0.721` → `0.868`) and brought `800/150` to the best overall result of **`0.912` MRR@5** (`+0.015` over the plain baseline).

> **Note:** Because this benchmark runs on a small 4-document corpus, the numbers primarily validate the ingestion, chunking, and `pgvector` ranking pipeline rather than large-scale retrieval performance.

### Running the Evaluation
```bash
cd backend

# Run the live retrieval benchmark (requires DATABASE_URL and uploaded test docs)
python eval_retrieval.py

# Run offline unit tests for the scoring and ranking helpers
python -m unittest discover -s tests -v
```

### Retrieval Evaluation Results

| Corpus | Configuration | Questions | Hit Rate | MRR |
| :--- | :--- | :---: | :---: | :---: |
| 3 docs (no distractor) | `chunk=800, overlap=150`, `TOP_K=3` | 12 | 12/12 (100.0%) | 0.958 |
| 4 docs (with distractor) | `chunk=800, overlap=150`, `TOP_K=3` | 17 | 16/17 (94.1%) | 0.882 |
| 4 docs (with distractor) | `chunk=800, overlap=150`, `TOP_K=5` | 17 | 17/17 (100.0%) | 0.897 |
| 4 docs (with distractor) | `chunk=400, overlap=80`, `TOP_K=5` | 17 | 17/17 (100.0%) | 0.721 |
| 4 docs (with distractor) | `chunk=400, overlap=80` + title prefix, `TOP_K=5` | 17 | 17/17 (100.0%) | 0.868 |
| 4 docs (with distractor) | **`chunk=800, overlap=150` + title prefix, `TOP_K=5`** | **17** | **17/17 (100.0%)** | **0.912** |

```mermaid
xychart-beta
    title "MRR Comparison (4-Document Distractor Corpus, 17 Questions)"
    x-axis ["800/150 (K=3)", "800/150 (K=5)", "400/80 (K=5)", "400/80+Title(K=5)", "800/150+Title(K=5)"]
    y-axis "MRR" 0.6 --> 1.0
    bar [0.882, 0.897, 0.721, 0.868, 0.912]
```

---

## Testing & CI

Unit tests live in `backend/tests/` and mock PostgreSQL and Gemini calls so they run offline in under a second:

```bash
cd backend
python -m unittest discover -s tests -v
```

GitHub Actions (`.github/workflows/tests.yml`) runs this suite on every push and pull request to `main`.

---

## Known Limitations & Next Steps

- **In-memory rate limiting:** `slowapi` counters live in process memory, which works for a single worker but would need Redis (`storage_uri`) to scale horizontally.
- **Per-request DB connections:** Endpoints currently open connections with `psycopg.connect()`; switching to a connection pool (`psycopg_pool`) would reduce overhead under concurrent load.
- **No HNSW/IVFFlat index yet:** Exact vector scan is fast for small document sets, though an approximate index (e.g., HNSW on `vector(768)` or reduced dimensions) would be needed for larger corpora.
- **Streaming responses:** `/ask` returns the full JSON payload once generation finishes rather than streaming tokens via SSE.