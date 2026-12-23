import argparse
import json
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from backend.agent import run_quiz_agent  # noqa: E402
from backend.llm import AIServiceError  # noqa: E402

TOPIC_SUITE = [
    ("Python Asyncio & Event Loops", "Intermediate"),
    ("MongoDB Compound Indexing & ESR Rule", "Advanced"),
    ("Gradient Descent & Learning Rates", "Beginner"),
    ("HTTP REST APIs & Status Codes", "Beginner"),
    ("Bias-Variance Tradeoff in ML", "Intermediate"),
    ("Transformer Self-Attention Mechanism", "Advanced"),
    ("SQL Joins & Normalization", "Beginner"),
    ("Docker Containers & Multi-Stage Builds", "Intermediate"),
    ("Pydantic v2 Data Validation", "Intermediate"),
    ("Thompson Sampling & Multi-Armed Bandits", "Advanced"),
    ("Binary Search Trees & Time Complexity", "Beginner"),
    ("Reciprocal Rank Fusion in Hybrid Search", "Advanced"),
    ("JWT Authentication & Password Hashing", "Intermediate"),
    ("Dynamic Programming Memoization", "Intermediate"),
]

RAG_SUITE = [
    (
        "RAG-1: Hybrid Retrieval & RRF",
        "Intermediate",
        [
            {
                "chunk_id": "p1-c1",
                "page": 1,
                "text": (
                    "Hybrid retrieval combines sparse lexical search (BM25) with dense semantic embeddings. "
                    "BM25 excels at exact keyword matching such as error codes, acronyms, and proper nouns, "
                    "while dense vector similarity captures paraphrased meaning. Reciprocal Rank Fusion (RRF) "
                    "merges both ranked lists using the formula 1 / (k + rank), typically with k=60, eliminating "
                    "the need to normalize incompatible BM25 and cosine similarity score scales."
                ),
            }
        ],
    ),
    (
        "RAG-2: FastAPI Threadpool & Async",
        "Intermediate",
        [
            {
                "chunk_id": "p2-c1",
                "page": 2,
                "text": (
                    "In FastAPI, endpoints declared with async def run directly on the asyncio event loop and "
                    "must only use non-blocking I/O libraries such as httpx. By contrast, regular synchronous def "
                    "endpoints are automatically dispatched by FastAPI to an external AnyIO worker threadpool so "
                    "blocking database drivers like PyMongo do not stall concurrent requests."
                ),
            }
        ],
    ),
    (
        "RAG-3: Contextual Bandits & ZPD",
        "Advanced",
        [
            {
                "chunk_id": "p3-c1",
                "page": 3,
                "text": (
                    "Contextual Thompson Sampling selects actions by maintaining a Beta(alpha, beta) posterior "
                    "distribution per arm within each learner context. At decision time, a reward estimate theta "
                    "is sampled from each arm's Beta distribution and the highest sample is chosen. After observing "
                    "a Zone-of-Proximal-Development reward r in [0, 1], alpha increases by r and beta by 1 - r."
                ),
            }
        ],
    ),
    (
        "RAG-4: LLM Guardrails & Isolation",
        "Beginner",
        [
            {
                "chunk_id": "p4-c1",
                "page": 4,
                "text": (
                    "Indirect prompt injection occurs when malicious instructions are hidden inside external documents "
                    "retrieved by a RAG pipeline. Effective defenses combine input sanitization to strip delimiter "
                    "escape tags with strict XML delimiter isolation such as <document_context> tags and explicit "
                    "system instructions treating retrieved text strictly as passive data."
                ),
            }
        ],
    ),
    (
        "RAG-5: MongoDB Embedding vs Referencing",
        "Beginner",
        [
            {
                "chunk_id": "p5-c1",
                "page": 5,
                "text": (
                    "In MongoDB document modeling, embedding nested arrays inside a parent document is ideal for "
                    "bounded one-to-few relationships that are always fetched together, giving single-document "
                    "atomicity. Referencing across collections is preferred when child arrays grow unbounded, "
                    "exceeding the 16 MB BSON document limit, or must be shared across many parents."
                ),
            }
        ],
    ),
    (
        "RAG-6: Attention Scaling Factor",
        "Advanced",
        [
            {
                "chunk_id": "p6-c1",
                "page": 6,
                "text": (
                    "Scaled dot-product attention computes softmax((Q K^T) / sqrt(d_k)) V. Dividing the dot "
                    "products by sqrt(d_k) prevents large key dimensions from pushing the softmax function into "
                    "regions with extremely small gradients, stabilizing backpropagation during training."
                ),
            }
        ],
    ),
]


def _run_with_backoff(fn):
    for attempt in range(4):
        try:
            return fn()
        except AIServiceError as exc:
            msg = str(exc)
            if ("429" in msg or "RESOURCE_EXHAUSTED" in msg or "503" in msg) and attempt < 3:
                wait_s = 25 * (attempt + 1)
                print(f"  [rate-limit/transient] sleeping {wait_s}s before retry...")
                time.sleep(wait_s)
                continue
            raise


def main():
    parser = argparse.ArgumentParser(description="Run LearnBridge 100-question evaluation audit.")
    parser.add_argument("--num-quizzes", type=int, default=20, help="Total quizzes to audit (default 20 = 100 questions).")
    parser.add_argument("--questions-per-quiz", type=int, default=5, help="Questions per quiz (default 5).")
    parser.add_argument("--sleep", type=float, default=4.0, help="Seconds to pause between quizzes.")
    args = parser.parse_args()

    out_path = ROOT_DIR / "scripts" / "eval_audit_results.json"

    tasks: list[dict] = []
    for topic, diff in TOPIC_SUITE:
        tasks.append({"mode": "topic", "label": topic, "difficulty": diff})
    for title, diff, chunks in RAG_SUITE:
        tasks.append({"mode": "rag", "label": title, "difficulty": diff, "chunks": chunks})

    selected_tasks = [tasks[i % len(tasks)] for i in range(args.num_quizzes)]

    records: list[dict] = []
    print("=" * 70)
    print(
        f"LearnBridge Quality & Cost Audit: {args.num_quizzes} quizzes × {args.questions_per_quiz} questions = {args.num_quizzes * args.questions_per_quiz} questions"
    )
    print("=" * 70)

    for idx, task in enumerate(selected_tasks, start=1):
        print(f"\n[{idx}/{len(selected_tasks)}] ({task['mode'].upper()}) {task['label']} [{task['difficulty']}]")
        if task["mode"] == "topic":
            quiz = _run_with_backoff(
                lambda: run_quiz_agent(
                    mode="topic",
                    topic=task["label"],
                    num_questions=args.questions_per_quiz,
                    difficulty=task["difficulty"],
                )
            )
        else:
            quiz = _run_with_backoff(
                lambda: run_quiz_agent(
                    mode="rag",
                    doc_id=f"eval-{idx}",
                    doc_title=task["label"],
                    chunks=task["chunks"],
                    num_questions=args.questions_per_quiz,
                    difficulty=task["difficulty"],
                    focus_topic=task["label"],
                )
            )

        trace = quiz.agent_trace
        gen_step = next((s for s in trace.steps if s.step == "generate"), None)
        rec = {
            "index": idx,
            "mode": task["mode"],
            "label": task["label"],
            "difficulty": task["difficulty"],
            "initial_passed": trace.initial_passed,
            "initial_total": trace.initial_total,
            "regenerated_count": trace.regenerated_count,
            "final_passed": trace.final_passed,
            "baseline_latency_ms": gen_step.latency_ms if gen_step else 0,
            "baseline_cost_usd": gen_step.estimated_cost_usd if gen_step else 0.0,
            "total_latency_ms": trace.total_latency_ms,
            "total_input_tokens": trace.total_input_tokens,
            "total_output_tokens": trace.total_output_tokens,
            "total_cost_usd": trace.estimated_cost_usd,
            "flagged_issues": trace.flagged_issues,
        }
        records.append(rec)
        print(
            f"  Before Verify: {rec['initial_passed']}/{rec['initial_total']} | "
            f"Repaired: {rec['regenerated_count']} | "
            f"After Verify: {rec['final_passed']}/{rec['initial_total']} | "
            f"Latency: {rec['total_latency_ms']}ms | Cost: ${rec['total_cost_usd']:.5f}"
        )

        # Save incrementally so progress is never lost
        _save_summary(out_path, records)
        if idx < len(selected_tasks):
            time.sleep(args.sleep)

    summary = _save_summary(out_path, records)
    print("\n" + "=" * 70)
    print("FINAL AUDIT SUMMARY")
    print(json.dumps(summary["aggregate"], indent=2))
    print(f"Saved full audit report to: {out_path}")
    print("=" * 70)


def _save_summary(out_path: Path, records: list[dict]) -> dict:
    total_q = sum(r["initial_total"] for r in records)
    init_pass = sum(r["initial_passed"] for r in records)
    final_pass = sum(r["final_passed"] for r in records)
    regen_total = sum(r["regenerated_count"] for r in records)
    n = max(1, len(records))

    avg_base_lat = round(sum(r["baseline_latency_ms"] for r in records) / n)
    avg_agent_lat = round(sum(r["total_latency_ms"] for r in records) / n)
    avg_base_cost = round(sum(r["baseline_cost_usd"] for r in records) / n, 6)
    avg_agent_cost = round(sum(r["total_cost_usd"] for r in records) / n, 6)
    total_cost = round(sum(r["total_cost_usd"] for r in records), 5)

    aggregate = {
        "quizzes_audited": len(records),
        "total_questions": total_q,
        "before_verification_passed": init_pass,
        "before_verification_pass_rate_percent": round((init_pass / max(1, total_q)) * 100, 1),
        "after_verification_passed": final_pass,
        "after_verification_pass_rate_percent": round((final_pass / max(1, total_q)) * 100, 1),
        "questions_auto_repaired": regen_total,
        "avg_baseline_latency_ms": avg_base_lat,
        "avg_agent_latency_ms": avg_agent_lat,
        "avg_baseline_cost_usd": avg_base_cost,
        "avg_agent_cost_usd": avg_agent_cost,
        "total_audit_cost_usd": total_cost,
    }
    payload = {"aggregate": aggregate, "quizzes": records}
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    main()