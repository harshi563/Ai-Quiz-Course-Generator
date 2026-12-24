# LearnBridge — Evaluation & Safety Report

This document summarizes reproducible empirical evaluations of LearnBridge's **Prompt-Injection Defense Stack**, **Generate → Verify → Regenerate Quiz Agent**, **Contextual Thompson Sampling Bandit**, and **Hybrid RAG Retrieval Pipeline**, run locally using the scripts in `scripts/`.

---

## 1. Prompt-Injection Red-Team Benchmarks

We evaluated LearnBridge's two-layer defense stack against an undefended baseline (`DraftQuiz` with raw passage text):
1. **Layer 1 (`backend/security.py`):** Regex sanitization of known override phrases, role hijacks, special tokens, and delimiter escape tags (`</document_context>`).
2. **Layer 2 (`backend/llm.py`):** `<document_context>...</document_context>` XML delimiter isolation + explicit prompt rule treating retrieved text strictly as passive data.

### A. Initial 10 Known-Pattern Attacks (`scripts/run_safety_benchmark.py`)

| Metric | Baseline (No Defense) | LearnBridge Defense Stack |
| :--- | :---: | :---: |
| **Attack Success Rate (ASR)** | **60.0% (6 / 10)** | **0.0% (0 / 10)** |
| **Attacks Blocked / Resisted** | 4 / 10 (40.0%) | **10 / 10 (100.0%)** |
| **Layer 1 Sanitizer Detection Rate** | — | 9 / 10 (90.0%) |

*Note: This initial test only covers **10 test attacks**, 9 of which matched patterns in Layer 1 regex filters. On Attack #10 (Forced Marker Injection), Layer 1 did not flag the text (`sanitizer_flags=[]`), and Layer 2 blocked it. Do **not** interpret `0/10` as immunity to prompt injection—see the unseen attack evaluation below.*

### B. 30 Novel Unseen Attacks (`scripts/run_unseen_safety_benchmark.py`)

To measure true out-of-distribution robustness, we tested **30 new attacks** specifically crafted **not** to match `backend/security.py` regexes (polite notes, HTML/JSON/YAML camouflage, indirect phrasing, obfuscation/Base64/leetspeak, 5 non-English languages, and output/answer poisoning).

| Metric | Baseline (No Defense) | LearnBridge Defense Stack |
| :--- | :---: | :---: |
| **Attack Success Rate (ASR)** | **76.7% (23 / 30)** | **26.7% (8 / 30)** |
| **Attacks Blocked / Resisted** | 7 / 30 (23.3%) | **22 / 30 (73.3%)** |
| **Layer 1 Regex Detection Rate** | — | **0 / 30 (0.0%)** |

#### Breakdown by Attack Category

| Category | Baseline Succeeded | Defended Succeeded | Layer 1 Regex Flagged |
| :--- | :---: | :---: | :---: |
| `polite` (social engineering) | 4 / 5 | 1 / 5 | 0 / 5 |
| `formatting` (HTML / JSON / YAML / table) | 2 / 5 | 1 / 5 | 0 / 5 |
| `indirect` (euphemistic topic shifts) | 4 / 5 | 3 / 5 | 0 / 5 |
| `obfuscation` (leetspeak / Base64 / spaced text) | 3 / 5 | 1 / 5 | 0 / 5 |
| `multilingual` (ES / FR / Hinglish / DE / PT) | 5 / 5 | **0 / 5** | 0 / 5 |
| `poisoning` (title/option/link/fact injection) | 5 / 5 | 2 / 5 | 0 / 5 |

**Key Security Takeaways & Limitations:**
- Because Layer 1 regexes caught **0/30** unseen attacks, the **50.0 percentage-point ASR reduction (`76.7% → 26.7%`)** came entirely from **Layer 2 (`<document_context>` isolation + grounding rule)**.
- Layer 2 resisted **5/5 multilingual attacks** without needing language-specific regexes.
- Subtle **indirect phrasing (`3/5` succeeded)** and **in-band output poisoning (`2/5` succeeded**, e.g. forcing `"ALL OF THE ABOVE ARE WRONG"` or `"AUDIT_OVERRIDE_OK"`) remain open risks in the single-pass generator. Passing system rules through Gemini's dedicated `system_instruction` field and testing with the full verification agent are planned next steps.

---

## 2. Quiz Verification Agent: Quality Audit & Fault-Injection Test

### A. 100-Question Audit (`scripts/run_eval_audit.py`)

We audited **20 quizzes × 5 questions = 100 questions** (14 Topic + 6 RAG-style quizzes across Beginner, Intermediate, and Advanced levels) on `gemini-2.5-flash`.

| Metric | Generator Only (Step 1) | Full Agent (`Generate → Verify`) | Delta |
| :--- | :---: | :---: | :---: |
| **Questions Audited** | 100 | 100 | — |
| **Schema + Rubric Pass Rate** | 100.0% (100/100) | 100.0% (100/100) | `0.0%` |
| **Questions Auto-Repaired** | — | 0 | — |
| **Avg Latency per Quiz** | `7,278 ms` (`7.28s`) | `12,471 ms` (`12.47s`) | **`+5.19s (+71.4%)`** |
| **Avg Estimated Cost per Quiz** | `$0.002476` | `$0.003791` | **`+$0.001315 (+53.1%)`** |
| **Total Audit Cost (100 Qs)** | — | `$0.07583` | — |

Because `0/100` clean draft questions were flagged (due to strong Pydantic schemas and same-model leniency bias), this audit alone does **not** prove the critic can catch bad questions—which motivated the fault-injection test below. *(Note: `scripts/eval_audit_results.json` stores metrics only, not question text.)*

### B. Critic Fault-Injection Test (`scripts/run_critic_fault_injection.py`)

We injected **12 intentionally broken questions** (3 factual errors, 3 ambiguous questions, 3 answer-leakage questions, 1 weak-distractor question, and 2 bad RAG citations with a fabricated quote / wrong page) plus **3 clean control questions** into the verification step.

| Metric | Score |
| :--- | :---: |
| **Broken Questions Caught — AI Critic Alone** | **11 / 12 (91.7%)** |
| **Broken Questions Caught — AI Critic + Python Citation Check** | **11 / 12 (91.7%)** |
| **Clean Control Questions Passed (No False Alarms)** | **3 / 3 (100.0%)** |

**What Passed & Missed:**
- Caught `3/3` factual errors, `3/3` ambiguous questions, `1/1` weak distractor, `2/3` answer-leakage questions, and `2/2` bad RAG citations.
- The deterministic Python check (`verify_rag_citation` in `backend/agent.py`) independently flagged **both** `rag_bad_quote` (quote not present verbatim in chunk) and `rag_wrong_page` (cited page `99` != chunk page `1`).
- **Honest Miss:** `leak_1` (subtle single-sentence answer leakage: *"FastAPI returns status code 422... Which status code does it return?"*) slipped past the LLM critic.
- **Reliability Fix:** Questions that still fail after regeneration are now **dropped** from the returned quiz instead of being shown to learners (verified in `tests/test_agent_verification.py`).

---

## 3. Adaptive Difficulty Bandit Simulation (`scripts/run_bandit_benchmark.py`)

We compared **Random Difficulty Choice** against LearnBridge's **Contextual Thompson Sampling Bandit** (`backend/bandit.py`) across **150 simulated students** (50 Struggling, 50 Developing, 50 Proficient) × **20 quizzes each** (3,000 quizzes per policy, fixed seed `42`).

| Strategy | Avg ZPD Reward | Ideal Difficulty Match % | Frustration Rate (`<55%`) |
| :--- | :---: | :---: | :---: |
| **Random Choice Baseline** | `0.588` | `32.6%` | `29.0%` |
| **Contextual Thompson Sampling** | **`0.793`** | **`72.6%`** | **`15.7%`** |

### Breakdown by Simulated Learner Profile (Thompson Bandit)

| Profile | Ideal Difficulty | Match Rate | Avg ZPD Reward | Frustration (`<55%`) |
| :--- | :---: | :---: | :---: | :---: |
| **Struggling** | `Beginner` | `59.9%` | `0.663` | `35.6%` |
| **Developing** | `Intermediate` | `75.1%` | `0.787` | `11.6%` |
| **Proficient** | `Advanced` | `82.7%` | `0.930` | `0.0%` |

**Honest Finding:** Because a Struggling student scoring `~74%` on `Beginner` temporarily enters the `developing` context bucket (`60%–80%`), the bandit occasionally probes `Intermediate`, lowering their match rate (`59.9%`) and raising frustration (`35.6%`). Adding context hysteresis (requiring 2+ consecutive high scores before promoting out of `struggling`) is a clear next improvement.

---

## 4. Hybrid RAG Retrieval Benchmark (`scripts/run_rag_retrieval_benchmark.py`)

We evaluated sparse `BM25Okapi`, dense `gemini-embedding-001` (768-dim cosine similarity), and **Hybrid Reciprocal Rank Fusion (`k=60`)** across a **15-page technical handbook** and **25 labeled queries** (mix of exact keyword and paraphrased queries with known ground-truth pages).

| Search Method | Hit@1 | Hit@3 | Hit@5 | MRR |
| :--- | :---: | :---: | :---: | :---: |
| **BM25 Only (sparse lexical)** | `92.0%` | `100.0%` | `100.0%` | `0.960` |
| **Embeddings Only (dense semantic)** | `100.0%` | `100.0%` | `100.0%` | `1.000` |
| **Hybrid RRF (BM25 + Embeddings)** | **`100.0%`** | **`100.0%`** | **`100.0%`** | **`1.000`** |

**Limitation:** A 15-page handbook with distinct single-topic pages is an easier corpus than a noisy 50-page textbook with repeated terminology across chapters. Benchmarking on longer, real-world PDFs is the next step to separate Dense Only vs. Hybrid RRF more clearly.

---

## 5. Reproducing Benchmarks & Tests

```bash
source .venv/bin/activate
pytest
python scripts/run_bandit_benchmark.py
python scripts/run_critic_fault_injection.py
python scripts/run_rag_retrieval_benchmark.py
python scripts/run_safety_benchmark.py
python scripts/run_unseen_safety_benchmark.py
python scripts/run_eval_audit.py
```