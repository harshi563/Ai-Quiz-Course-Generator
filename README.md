# LearnBridge — Adaptive AI Quiz & Course Platform

**Live Demo:** [https://learnbridge-h.vercel.app](https://learnbridge-h.vercel.app) 

LearnBridge is a full-stack LLM engineering & adaptive learning platform built with **FastAPI**, **React + TypeScript**, **Google Gemini**, and **MongoDB Atlas**. It combines **Hybrid RAG (BM25 + Gemini Embeddings + Reciprocal Rank Fusion)** with code-verified page-level citations, a **Generate → Verify → Regenerate Multi-Step Agent**, a **Contextual Thompson Sampling Bandit** for adaptive quiz difficulty, **Prompt-Injection Defenses**, and **`bcrypt` + JWT Authentication with Private Ownership & Guest Isolation**.

---

## Key ML & AI Engineering Features

- **PDF Upload & Hybrid RAG with Code-Verified Citations:**
  - Extracts PDF text page-by-page (`pypdf`), sanitizes prompt-injection patterns, and indexes 768-dim **`gemini-embedding-001`** vectors + text chunks in MongoDB Atlas.
  - Retrieves passages using **Dense Cosine Similarity + Sparse `BM25Okapi`**, merged via **Reciprocal Rank Fusion (RRF)**.
  - Verifies **`source_chunk_id`**, **`source_page`**, and verbatim **`source_quote`** in Python code (`verify_rag_citation`) in addition to the AI critic, displaying citations below explanations in `QuizView`.
- **Multi-Step Quiz Verification Agent (`generate → verify → regenerate`):**
  - Step 1 drafts questions; Step 2 audits every question for **factual grounding (1–5), ambiguity (1–5), distractor quality (1–5), answer leakage, and PDF citation accuracy**; Step 3 regenerates flagged questions; Step 4 re-verifies and **drops any rewritten question that still fails**.
  - Logs step-by-step **latency (ms), token counts, and estimated USD cost** (`agent_trace`).
- **Adaptive Learning & Contextual Thompson Sampling Bandit:**
  - Persists per-user/per-guest quiz attempts in MongoDB Atlas, detects **Weak Topics** (`< 70%` avg or `< 65%` latest), and maintains per-context **Beta(α, β)** posteriors (`cold_start`, `struggling`, `developing`, `proficient`) updated via a **Zone-of-Proximal-Development (ZPD)** reward function.
- **Prompt-Injection Defenses & Rate Limiting:**
  - Two-layer defense: regex sanitization + `<document_context>` XML delimiter isolation.
  - Per-IP sliding-window rate limiter (`HTTP 429`) protecting AI generation, PDF upload, and auth endpoints.
- **Private Ownership, Auth & Isolated Guest Mode:**
  - Server-side `POST /auth/signup`, `POST /auth/login`, and `GET /auth/me` using **`bcrypt` (12 salt rounds)** + **HS256 JWT**.
  - `DELETE` routes require authentication (`401`) and matching ownership (`403`).
  - Uploaded PDFs are strictly private (`owner_id` enforced on list/generate/delete). Quizzes and courses show only the owner's items plus public starter demos (`is_public: true`). Guests receive isolated per-browser IDs (`X-Guest-Id` → `guest:<uuid>`).

---

## System Architecture

```mermaid
flowchart LR
    A[React 19 + TypeScript UI<br/>Vite + Tailwind] -->|HTTPS / JWT + X-Guest-Id| B[FastAPI Backend<br/>Auth + Ownership + Rate Limiter]
    B -->|"Hybrid RAG: BM25 + gemini-embedding-001 + RRF"| D[(MongoDB Atlas<br/>users, courses, quizzes,<br/>documents, chunks, attempts, bandit_states)]
    B -->|"Agent: Generate -> Verify -> Regenerate -> Drop<br/>+ Thompson Sampling Bandit"| C[Google Gemini 2.5 Flash<br/>Structured JSON]
```

---

## Project Structure

```text
├── backend/
│   ├── main.py          # FastAPI routes, CORS, auth, ownership & rate limiting
│   ├── auth.py          # bcrypt hashing, PyJWT auth & guest ID isolation
│   ├── agent.py         # Multi-step generate -> verify -> regenerate + quote checker
│   ├── rag.py           # PDF parsing, Gemini embeddings, BM25 + RRF retrieval
│   ├── bandit.py        # Contextual Thompson Sampling & weak-topic detection
│   ├── security.py      # Prompt-injection sanitizer & sliding-window rate limiter
│   ├── llm.py           # Gemini structured JSON client & token/cost telemetry
│   ├── models.py        # Pydantic v2 schemas & validators
│   └── db.py            # Pooled MongoDB Atlas persistence with owner filtering
├── frontend-react/      # Primary React 19 + TypeScript + Tailwind v4 app
├── tests/               # Automated pytest suite (11 unit, API security & agent tests)
│   ├── test_core.py
│   ├── test_api_security.py
│   └── test_agent_verification.py
├── scripts/
│   ├── run_bandit_benchmark.py         # Thompson Bandit vs. Random simulation
│   ├── run_critic_fault_injection.py   # 12 broken + 3 clean critic recall test
│   ├── run_rag_retrieval_benchmark.py  # 15-page / 25-query Hybrid RAG Hit@K & MRR
│   ├── run_safety_benchmark.py         # Initial 10 known-pattern injection tests
│   ├── run_unseen_safety_benchmark.py  # 30 novel unseen prompt-injection attacks
│   └── run_eval_audit.py               # 100-question latency & cost audit
├── .env.example         # Safe environment variable template
├── pytest.ini           # Pytest configuration
├── EVALUATION.md        # Full reproducible evaluation & safety report
├── Dockerfile           # Lightweight non-root container
└── frontend/app.py      # Initial Streamlit prototype
```

---

## Setup & Running Locally

### 1. Environment Variables
Copy `.env.example` to `.env` in the root folder and fill in:
- `GEMINI_API_KEY` — Google Gemini API key
- `GEMINI_MODEL` — e.g. `gemini-2.5-flash`
- `MONGODB_URI` — MongoDB Atlas connection string (`mongodb+srv://...`)
- `JWT_SECRET` — Random secret key for signing JWT tokens (e.g. `openssl rand -hex 32`)
- `BACKEND_URL` — e.g. `http://127.0.0.1:8000`
- `CORS_ORIGINS` — e.g. `http://localhost:5173,http://127.0.0.1:5173`

### 2. Start Backend & Frontend
```bash
# Terminal 1 (Backend)
source .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn backend.main:app --reload --port 8000

# Terminal 2 (React Frontend)
cd frontend-react
npm install
npm run dev
```

### 3. Run Automated Tests
```bash
source .venv/bin/activate
pip install pytest
pytest
```

---

## Evaluation Highlights

See **[`EVALUATION.md`](./EVALUATION.md)** for full tables, methodology, and honest limitations:
- **Prompt-Injection (10 initial test attacks):** Baseline ASR **60.0% (6/10)** → Defended **0.0% (0/10)**
- **Prompt-Injection (30 novel unseen attacks, 0/30 caught by regex):** Baseline ASR **76.7% (23/30)** → Defended **26.7% (8/30)** via `<document_context>` isolation alone (**5/5 → 0/5** on multilingual attacks)
- **Critic Fault-Injection (12 broken + 3 clean Qs):** Caught **11/12 (91.7%)** broken questions with **3/3 (100.0%)** clean pass rate; Python checker caught **2/2** bad RAG citations
- **Adaptive Bandit Simulation (150 fake students × 20 quizzes):** Ideal difficulty match **32.6% (Random) → 72.6% (Bandit)**; Avg ZPD reward **0.588 → 0.793**; Frustration `<55%` **29.0% → 15.7%**
- **Hybrid RAG Retrieval (15 pages × 25 queries):** Hit@1 **92.0% (BM25) → 100.0% (Hybrid RRF)**; MRR **0.960 → 1.000**
- **100-Question Audit (`gemini-2.5-flash`):** Avg latency `7.28s` (generator) vs `12.47s` (full agent); avg cost `$0.00248` vs `$0.00379` per 5-question quiz