# LearnBridge — AI Quiz & Course Generator

LearnBridge is a full-stack AI learning platform that turns any topic into a structured multi-module course or an interactive multiple-choice quiz using **Google Gemini**, validates every AI response with **Pydantic v2**, persists content in **MongoDB Atlas**, and tracks learner progress in a **React + TypeScript** studio.

---

## Key Features

- **AI Course Studio:** Generate multi-module courses with lesson summaries, detailed explanations, and selectable difficulty (`Beginner`, `Intermediate`, `Advanced`).
- **AI Quiz Studio:** Generate multiple-choice quizzes with 4 options per question, instant grading, and per-question answer explanations.
- **Course-to-Quiz Bridge ("Quiz Me on This Course"):** Generate a practice quiz directly from any saved course's modules and lessons.
- **Strict Structured Output & Validation:** Uses Gemini JSON Schema (`response_schema`) combined with Pydantic v2 `@model_validator` checks (enforcing 4 options and exact answer matching) plus automatic retry handling for transient `503` errors.
- **MongoDB Atlas Persistence & Auto-Seeding:** Stores all generated courses and quizzes in MongoDB Atlas using a pooled singleton client and idempotent first-run demo seeding.
- **Interactive Learning Library & Progress Dashboard:** Filter by type, difficulty, or search query; track lesson completion; and visualize quiz scores over time with a progress trend chart.
- **Dual Frontend Support:** Includes the primary React + TypeScript + Tailwind CSS app (`frontend-react/`) as well as an initial Streamlit prototype (`frontend/app.py`).

---

## System Architecture

```mermaid
flowchart LR
    A[React + TypeScript UI<br/>Vite + Tailwind] -->|"/api proxy"| B[FastAPI Backend<br/>Uvicorn]
    S[Streamlit Prototype<br/>frontend/app.py] -->|HTTP| B
    B -->|"Prompt + Pydantic Schema"| C[Google Gemini API<br/>Structured JSON]
    C -->|"Validated Quiz / Course"| B
    B -->|"PyMongo Singleton"| D[(MongoDB Atlas<br/>courses & quizzes)]
    A <-->|"Profiles & Study Progress"| E[(Browser localStorage)]
```

---

## Tech Stack

- **Backend:** Python, FastAPI, Uvicorn, Pydantic v2, PyMongo (`pymongo[srv]`), `google-genai`
- **Primary Frontend:** React 19, TypeScript, Vite, Tailwind CSS v4, Lucide Icons
- **Prototype Frontend:** Streamlit
- **AI & Database:** Google Gemini API, MongoDB Atlas

---

## Project Structure

```text
├── backend/
│   ├── main.py          # FastAPI routes & CORS configuration
│   ├── llm.py           # Gemini structured JSON generation & retry logic
│   ├── models.py        # Pydantic request/response schemas & validators
│   └── db.py            # Singleton MongoDB Atlas client & seed data
├── frontend-react/      # Primary React + TypeScript + Tailwind frontend
│   ├── src/
│   │   ├── App.tsx
│   │   ├── api.ts
│   │   ├── storage.ts
│   │   ├── types.ts
│   │   └── components/
│   └── vite.config.ts
├── frontend/
│   └── app.py           # Alternative Streamlit frontend
├── .env.example         # Environment variable template
└── requirements.txt     # Python dependencies
```

---

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Health check |
| `POST` | `/generate-quiz` | Generate and save a quiz (`topic`, `num_questions`, `difficulty`) |
| `POST` | `/generate-course` | Generate and save a course (`topic`, `num_modules`, `difficulty`) |
| `POST` | `/courses/{course_id}/generate-quiz` | Generate a quiz grounded in an existing course |
| `GET` | `/quizzes` | List all saved quizzes (seeds starter data on first run) |
| `DELETE` | `/quizzes/{quiz_id}` | Delete a quiz by ID |
| `GET` | `/courses` | List all saved courses (seeds starter data on first run) |
| `DELETE` | `/courses/{course_id}` | Delete a course by ID |

---

## Setup & Running Locally

### 1. Configure Environment Variables
Copy `.env.example` to `.env` in the project root and fill in your credentials:

```bash
cp .env.example .env
```

Required variables:
- `GEMINI_API_KEY` — Your Google Gemini API key
- `GEMINI_MODEL` — Model name (e.g., `gemini-2.5-flash`)
- `MONGODB_URI` — Your MongoDB Atlas connection string (`mongodb+srv://...`)
- `BACKEND_URL` — Backend URL (e.g., `http://127.0.0.1:8000`)
- `CORS_ORIGINS` — Allowed frontend origins (e.g., `http://localhost:5173,http://127.0.0.1:5173`)

### 2. Start the FastAPI Backend
```bash
pip install -r requirements.txt
uvicorn backend.main:app --reload --port 8000
```
Interactive API docs will be available at `http://127.0.0.1:8000/docs`.

### 3. Start the React Frontend
In a second terminal:
```bash
cd frontend-react
npm install
npm run dev
```
Open the local URL printed by Vite (typically `http://localhost:5173`).

*(Optional)* To run the alternative Streamlit prototype instead:
```bash
streamlit run frontend/app.py
```

---

## Limitations & Future Work

- **Server-Side Authentication & Access Control:** Learner profiles and progress currently use browser `localStorage` for MVP simplicity, and `DELETE` endpoints are open. Planned next step: FastAPI authentication with `bcrypt` password hashing, JWT tokens, and user-scoped ownership checks.
- **Document-Grounded Generation (RAG):** Allow uploading PDFs or lecture notes so courses and quizzes are generated strictly from user-provided study material.
- **Automated Test Suite:** Add `pytest` + `TestClient` integration tests with mocked Gemini/MongoDB responses.