# LearnBridge — Adaptive AI Quiz & Course Platform

LearnBridge is a full-stack LLM engineering & adaptive learning platform built with **FastAPI**, **React + TypeScript**, **Google Gemini**, and **MongoDB Atlas**. It combines **Hybrid RAG (BM25 + Gemini Embeddings + Reciprocal Rank Fusion)** with page-level citations, a **Generate → Verify → Regenerate Multi-Step Agent**, a **Contextual Thompson Sampling Bandit** for adaptive quiz difficulty, **Prompt-Injection Defenses**, and **`bcrypt` + JWT Authentication with Guest Mode**.

---

## Key ML & AI Engineering Features

- **PDF Upload & Hybrid RAG with Verifiable Citations:**
  - Extracts PDF text page-by-page (`pypdf`), sanitizes prompt-injection patterns, and indexes 768-dim **`gemini-embedding-001`** vectors + text chunks in MongoDB Atlas.
  - Retrieves passages using **Dense Cosine Similarity + Sparse `BM25Okapi`**, merged via **Reciprocal Rank Fusion (RRF)**.
  - Displays **`source_page`**, **`source_chunk_id`**, and verbatim **`source_quote`** citations below explanations in `QuizView`.
- **Multi-Step Quiz Verification Agent (`generate → verify → regenerate`):**
  - Step 1 drafts questions; Step 2 audits every question for **factual grounding (1–5), ambiguity (1–5), distractor quality (1–5), and answer leakage**; Step 3 auto-regenerates flagged questions.
  - Logs full step-by-step **latency (ms), token counts, and estimated USD cost** (`agent_trace`).
- **Adaptive Learning & Contextual Thompson Sampling Bandit:**
  - Persists quiz attempts in MongoDB Atlas, detects **Weak Topics** (`< 70%` avg or `< 65%` latest) with 1-click adaptive practice, and maintains per-context **Beta(α, β)** posteriors (`cold_start`, `struggling`, `developing`, `proficient`) updated via a **Zone-of-Proximal-Development (ZPD)** reward function.
- **Prompt-Injection Safety & Rate Limiting:**
  - Two-layer defense: regex sanitization + `<document_context>` XML delimiter isolation (reduced Attack Success Rate from **60.0% → 0.0%** in red-team testing; see [`EVALUATION.md`](./EVALUATION.md)).
  - Per-IP sliding-window rate limiter (`HTTP 429`) protecting public AI generation, PDF upload, and auth routes.
- **Encrypted Authentication + Guest Mode:**
  - Server-side `POST /auth/signup`, `POST /auth/login`, and `GET /auth/me` using **`bcrypt` password hashing** (12 salt rounds) in MongoDB Atlas and signed **HS256 JWT** sessions—while keeping **Guest Mode** open so visitors can try all features immediately without signing up.

---

## System Architecture

```mermaid
flowchart LR
    A[React 19 + TypeScript UI<br/>Vite + Tailwind] -->|HTTPS / JWT + Guest Mode| B[FastAPI Backend<br/>Auth + Rate Limiter + Security]
    B -->|"Hybrid RAG: BM25 + gemini-embedding-001 + RRF"| D[(MongoDB Atlas<br/>users, courses, quizzes,<br/>chunks, attempts, bandit_states)]
    B -->|"Agent: Generate -> Verify -> Regenerate<br/>+ Thompson Sampling Bandit"| C[Google Gemini 2.5 Flash<br/>Structured JSON]
```

---

## Project Structure

```text
├── backend/
│   ├── main.py          # FastAPI routes, CORS, auth, and rate limiting
│   ├── auth.py          # bcrypt password hashing & PyJWT session tokens
│   ├── agent.py         # Multi-step generate -> verify -> regenerate agent
│   ├── rag.py           # PDF parsing, Gemini embeddings, BM25 + RRF retrieval
│   ├── bandit.py        # Contextual Thompson Sampling & weak-topic detection
│   ├── security.py      # Prompt-injection sanitizer & sliding-window rate limiter
│   ├── llm.py           # Gemini structured JSON client & token/cost telemetry
│   ├── models.py        # Pydantic v2 schemas & validators
│   └── db.py            # Pooled MongoDB Atlas persistence
├── frontend-react/      # Primary React 19 + TypeScript + Tailwind v4 app
├── scripts/
│   ├── run_safety_benchmark.py   # Prompt-injection ASR red-team benchmark
│   └── run_eval_audit.py         # 100-question quality, latency & cost audit
├── EVALUATION.md        # Reproducible safety & evaluation benchmark results
├── Dockerfile           # Lightweight 512 MB-friendly container
└── frontend/app.py      # Initial Streamlit prototype
```

---

## Setup & Running Locally

### 1. Environment Variables
Copy `.env.example` to `.env` in the root folder and set:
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

---

## Evaluation & Safety Benchmarks

See **[`EVALUATION.md`](./EVALUATION.md)** for full methodology and per-test results:
- **Prompt-Injection Red-Team (10 attacks):** Baseline ASR **60.0%** → Defended ASR **0.0%**
- **100-Question Audit (`gemini-2.5-flash`):** Avg latency `7.28s` (generator) vs `12.47s` (full agent); avg cost `$0.00248` vs `$0.00379` per 5-question quiz.