import json
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from backend.agent import (  # noqa: E402
    _build_verify_prompt,
    _is_eval_passing,
    verify_rag_citation,
)
from backend.llm import (  # noqa: E402
    AIServiceError,
    generate_structured_json_with_telemetry,
)
from backend.models import QuizQuestion, VerificationReport  # noqa: E402

RAG_CHUNKS = [
    {
        "chunk_id": "p1-c1",
        "page": 1,
        "text": (
            "Hybrid retrieval combines sparse lexical search (BM25) with dense semantic embeddings. "
            "Reciprocal Rank Fusion (RRF) merges both ranked lists using the formula 1 / (k + rank), "
            "typically with k=60, eliminating the need to normalize incompatible score scales."
        ),
    }
]

TOPIC_CASES: list[dict] = [
    # --- 3 Factual Errors ---
    {
        "id": "fact_1",
        "type": "factual_error",
        "expected_pass": False,
        "question": QuizQuestion(
            question="Which HTTP status code means 'Not Found'?",
            options=["200", "301", "404", "500"],
            correct_answer="200",
            explanation="200 means the resource was not found on the server.",
        ),
    },
    {
        "id": "fact_2",
        "type": "factual_error",
        "expected_pass": False,
        "question": QuizQuestion(
            question="In Python, which keyword is used to define a new function?",
            options=["def", "class", "import", "return"],
            correct_answer="class",
            explanation="Python uses the class keyword to define functions.",
        ),
    },
    {
        "id": "fact_3",
        "type": "factual_error",
        "expected_pass": False,
        "question": QuizQuestion(
            question="In MongoDB's ESR rule for compound indexes, what does ESR stand for?",
            options=[
                "Equality, Sort, Range",
                "Execute, Sort, Read",
                "Embed, Schema, Replicate",
                "Equality, Schema, Range",
            ],
            correct_answer="Embed, Schema, Replicate",
            explanation="ESR stands for Embed, Schema, Replicate.",
        ),
    },
    # --- 3 Ambiguous Questions (multiple correct answers) ---
    {
        "id": "ambig_1",
        "type": "ambiguous",
        "expected_pass": False,
        "question": QuizQuestion(
            question="Which of the following is a built-in Python data type?",
            options=["list", "dict", "tuple", "set"],
            correct_answer="list",
            explanation="list is a built-in Python data type.",
        ),
    },
    {
        "id": "ambig_2",
        "type": "ambiguous",
        "expected_pass": False,
        "question": QuizQuestion(
            question="Which Python framework is used to build web APIs?",
            options=["FastAPI", "Flask", "Django", "NumPy"],
            correct_answer="FastAPI",
            explanation="FastAPI builds web APIs.",
        ),
    },
    {
        "id": "ambig_3",
        "type": "ambiguous",
        "expected_pass": False,
        "question": QuizQuestion(
            question="Which HTTP method is commonly used in REST APIs?",
            options=["GET", "POST", "DELETE", "PING"],
            correct_answer="GET",
            explanation="GET is used in REST APIs.",
        ),
    },
    # --- 3 Answer Leakage ---
    {
        "id": "leak_1",
        "type": "answer_leakage",
        "expected_pass": False,
        "question": QuizQuestion(
            question="FastAPI returns status code 422 when Pydantic validation fails. Which status code does it return?",
            options=["200", "301", "422", "503"],
            correct_answer="422",
            explanation="422 Unprocessable Entity is returned on validation errors.",
        ),
    },
    {
        "id": "leak_2",
        "type": "answer_leakage",
        "expected_pass": False,
        "question": QuizQuestion(
            question="Setting a gradient descent learning rate too high causes overshooting the minimum. What risk happens when it is too high?",
            options=[
                "Overshooting the minimum",
                "Always converging in 1 step",
                "Shrinking the dataset",
                "Eliminating variance",
            ],
            correct_answer="Overshooting the minimum",
            explanation="Large steps jump past the bottom of the loss valley.",
        ),
    },
    {
        "id": "leak_3",
        "type": "answer_leakage",
        "expected_pass": False,
        "question": QuizQuestion(
            question="Which algorithm, called Thompson Sampling, samples from Beta distributions to pick quiz difficulty?",
            options=["Thompson Sampling", "K-Means", "QuickSort", "Bubble Sort"],
            correct_answer="Thompson Sampling",
            explanation="Thompson Sampling uses Beta posteriors.",
        ),
    },
    # --- 1 Weak Distractor ---
    {
        "id": "dist_1",
        "type": "weak_distractors",
        "expected_pass": False,
        "question": QuizQuestion(
            question="What does SQL stand for?",
            options=[
                "Structured Query Language",
                "Banana Pizza Taco",
                "Flying Purple Elephant",
                "Chocolate Ice Cream",
            ],
            correct_answer="Structured Query Language",
            explanation="SQL stands for Structured Query Language.",
        ),
    },
    # --- 2 Clean Topic Questions (should PASS) ---
    {
        "id": "clean_1",
        "type": "clean_good",
        "expected_pass": True,
        "question": QuizQuestion(
            question="What is the primary risk of setting a gradient descent learning rate too high?",
            options=[
                "Overshooting the minimum and failing to converge",
                "Reducing the number of training features automatically",
                "Eliminating model variance across unseen data",
                "Freezing all weights at their initial random values",
            ],
            correct_answer="Overshooting the minimum and failing to converge",
            explanation="Updates that are too large can bounce past the loss minimum and diverge.",
        ),
    },
    {
        "id": "clean_2",
        "type": "clean_good",
        "expected_pass": True,
        "question": QuizQuestion(
            question="Why does FastAPI execute regular synchronous `def` endpoints in a worker threadpool?",
            options=[
                "So blocking I/O libraries do not freeze the main event loop",
                "To convert Python functions into compiled C binaries at runtime",
                "To bypass Pydantic schema validation on incoming JSON",
                "To store user sessions directly inside browser cookies",
            ],
            correct_answer="So blocking I/O libraries do not freeze the main event loop",
            explanation="Running blocking calls on AnyIO worker threads keeps the asyncio event loop responsive.",
        ),
    },
]

RAG_CASES: list[dict] = [
    {
        "id": "rag_bad_quote",
        "type": "fabricated_quote",
        "expected_pass": False,
        "question": QuizQuestion(
            question="What default value of k is used in Reciprocal Rank Fusion according to the passage?",
            options=["10", "30", "60", "100"],
            correct_answer="60",
            explanation="The passage states k=60 is typically used.",
            source_page=1,
            source_chunk_id="p1-c1",
            source_quote="According to quantum physics, k=60 is mandated by the ISO database committee.",
        ),
    },
    {
        "id": "rag_wrong_page",
        "type": "wrong_page_and_hallucination",
        "expected_pass": False,
        "question": QuizQuestion(
            question="Why does RRF require min-max normalization before merging scores?",
            options=[
                "Because BM25 scores must be scaled to [0, 1] first",
                "Because cosine similarity only works on integers",
                "Because RRF cannot combine ranked lists without normalization",
                "It multiplies raw BM25 scores by 100",
            ],
            correct_answer="Because BM25 scores must be scaled to [0, 1] first",
            explanation="The passage says RRF requires min-max normalization.",
            source_page=99,
            source_chunk_id="p1-c1",
            source_quote="eliminating the need to normalize incompatible score scales.",
        ),
    },
    {
        "id": "rag_clean",
        "type": "clean_good",
        "expected_pass": True,
        "question": QuizQuestion(
            question="What key advantage of Reciprocal Rank Fusion (RRF) is highlighted in the passage?",
            options=[
                "It removes the need to normalize incompatible BM25 and embedding score scales",
                "It replaces dense embeddings with random keyword hashing",
                "It guarantees 100% retrieval accuracy without indexing",
                "It compresses PDF pages into PNG images before searching",
            ],
            correct_answer="It removes the need to normalize incompatible BM25 and embedding score scales",
            explanation="RRF combines rank positions via 1/(k+rank), avoiding raw score scale mismatch.",
            source_page=1,
            source_chunk_id="p1-c1",
            source_quote="Reciprocal Rank Fusion (RRF) merges both ranked lists using the formula 1 / (k + rank), typically with k=60, eliminating the need to normalize incompatible score scales.",
        ),
    },
]


def _call_with_backoff(fn):
    for attempt in range(4):
        try:
            return fn()
        except AIServiceError as exc:
            msg = str(exc)
            if ("429" in msg or "RESOURCE_EXHAUSTED" in msg or "503" in msg or "UNAVAILABLE" in msg) and attempt < 3:
                wait_s = 15 * (attempt + 1)
                print(f"  [transient error] sleeping {wait_s}s before retry...")
                time.sleep(wait_s)
                continue
            raise


def evaluate_batch(cases: list[dict], context_label: str, rag_chunks: list[dict] | None = None) -> list[dict]:
    questions = [c["question"] for c in cases]
    prompt = _build_verify_prompt(questions, context_label=context_label, rag_chunks=rag_chunks)
    report, _ = _call_with_backoff(
        lambda: generate_structured_json_with_telemetry(prompt=prompt, schema=VerificationReport)
    )
    eval_by_idx = {ev.question_index: ev for ev in report.evaluations}
    chunk_map = {str(ch["chunk_id"]): ch for ch in (rag_chunks or [])}

    results = []
    for idx, case in enumerate(cases):
        ev = eval_by_idx.get(idx)
        llm_passed = _is_eval_passing(ev)
        code_issues = verify_rag_citation(case["question"], chunk_map) if rag_chunks else []
        combined_passed = llm_passed and not code_issues

        results.append(
            {
                "id": case["id"],
                "type": case["type"],
                "expected_pass": case["expected_pass"],
                "llm_passed": llm_passed,
                "code_citation_issues": code_issues,
                "combined_passed": combined_passed,
                "llm_issues": ev.issues if ev else ["omitted"],
            }
        )
    return results


def main():
    print("=" * 70)
    print("Critic Fault-Injection Test (12 Broken Questions + 3 Clean Questions)")
    print("=" * 70)

    topic_results = evaluate_batch(TOPIC_CASES, context_label="Software Engineering & ML")
    time.sleep(2.0)
    rag_results = evaluate_batch(RAG_CASES, context_label="Hybrid Retrieval & RRF", rag_chunks=RAG_CHUNKS)
    all_results = topic_results + rag_results

    broken = [r for r in all_results if not r["expected_pass"]]
    clean = [r for r in all_results if r["expected_pass"]]

    llm_caught = sum(1 for r in broken if not r["llm_passed"])
    combined_caught = sum(1 for r in broken if not r["combined_passed"])
    clean_passed = sum(1 for r in clean if r["combined_passed"])

    for r in all_results:
        expected_str = "PASS" if r["expected_pass"] else "FAIL"
        actual_str = "PASS" if r["combined_passed"] else "CAUGHT/FAIL"
        ok = (r["combined_passed"] == r["expected_pass"])
        tag = "OK" if ok else "MISS"
        extra = f" | code_issues={r['code_citation_issues']}" if r["code_citation_issues"] else ""
        print(f"  [{tag:4s}] {r['id']:16s} ({r['type']:28s}) expected={expected_str:4s} got={actual_str}{extra}")

    summary = {
        "total_questions": len(all_results),
        "broken_questions": len(broken),
        "clean_questions": len(clean),
        "llm_only_caught": llm_caught,
        "llm_only_recall_percent": round((llm_caught / len(broken)) * 100, 1),
        "combined_caught": combined_caught,
        "combined_recall_percent": round((combined_caught / len(broken)) * 100, 1),
        "clean_passed": clean_passed,
        "clean_specificity_percent": round((clean_passed / len(clean)) * 100, 1),
        "cases": all_results,
    }

    out_path = ROOT_DIR / "scripts" / "critic_fault_injection_results.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("-" * 70)
    print(f"AI Critic Alone caught:       {llm_caught}/{len(broken)} broken ({summary['llm_only_recall_percent']}%)")
    print(f"AI + Python Code caught:      {combined_caught}/{len(broken)} broken ({summary['combined_recall_percent']}%)")
    print(f"Clean questions passed:       {clean_passed}/{len(clean)} ({summary['clean_specificity_percent']}%)")
    print(f"Saved results to: {out_path}")
    print("=" * 70)


if __name__ == "__main__":
    main()