import json
import sys
import time
from pathlib import Path

from google.genai import types
from rank_bm25 import BM25Okapi

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from backend.rag import (  # noqa: E402
    EMBEDDING_DIMS,
    EMBEDDING_MODEL,
    RRF_K,
    RAGError,
    _cosine_similarity,
    _get_genai_client,
    _tokenize,
    embed_document_chunks,
)

# 15-page synthetic technical handbook (each page = 1 chunk)
HANDBOOK_PAGES = [
    (
        1,
        "REST API Error Semantics & HTTP Codes. FastAPI returns HTTP 422 Unprocessable Entity "
        "automatically whenever incoming JSON fails Pydantic schema validation. Public AI routes "
        "return HTTP 429 Too Many Requests when a client exceeds the per-IP sliding-window quota. "
        "Upstream model failures return 502 Bad Gateway, while database outages surface as 503 Service Unavailable.",
    ),
    (
        2,
        "MongoDB Document Modeling: Embedding vs Referencing. Embedding nested arrays works best "
        "for bounded one-to-few relationships accessed together, providing single-document atomicity. "
        "Referencing across collections is preferred when child arrays grow unbounded, risking the "
        "16 MB BSON document size limit or requiring updates shared across many parent records.",
    ),
    (
        3,
        "Compound Indexing & the ESR Rule. In MongoDB Atlas compound indexes, place fields tested "
        "for exact Equality first, Sort fields second, and Range filters last. Checking explain() "
        "plans reveals whether a query performs a slow full collection scan (COLLSCAN) or uses an "
        "efficient index scan (IXSCAN) matching the index prefix.",
    ),
    (
        4,
        "Python Asyncio & FastAPI Concurrency. Endpoints defined with async def run directly on the "
        "single-threaded event loop and pause cooperatively using the await keyword during non-blocking I/O. "
        "Standard synchronous def endpoints are dispatched by FastAPI to an external AnyIO worker threadpool "
        "so blocking database drivers like PyMongo never freeze concurrent traffic.",
    ),
    (
        5,
        "Password Hashing with bcrypt. Plaintext passwords are never stored in the database. Instead, "
        "each password is hashed using bcrypt with 12 salt rounds and a unique random per-user salt, "
        "making brute-force attacks intentionally slow and neutralizing precomputed rainbow table lookups. "
        "Login verification compares inputs via bcrypt.checkpw.",
    ),
    (
        6,
        "JWT Session Authentication. After login, the server issues a stateless token signed with HS256 "
        "containing sub (user ID), email, name, iat, and an exp claim set to expire after 7 days. "
        "Clients send this token in the Authorization: Bearer header so protected routes can verify "
        "identity without looking up session rows in MongoDB.",
    ),
    (
        7,
        "Sparse Lexical Search with BM25. BM25Okapi scores documents by exact word overlap inspired by "
        "TF-IDF, applying term-frequency saturation (parameter k1) and document length normalization "
        "(parameter b). It excels on exact error codes, identifiers, acronyms, and rare technical terms.",
    ),
    (
        8,
        "Dense Semantic Embeddings. Using gemini-embedding-001 with output_dimensionality=768, passages "
        "are encoded with task_type=RETRIEVAL_DOCUMENT while search queries use task_type=RETRIEVAL_QUERY. "
        "Cosine similarity ranks chunks by conceptual meaning, matching paraphrases and synonyms even when "
        "no exact words overlap.",
    ),
    (
        9,
        "Reciprocal Rank Fusion (RRF). Hybrid retrieval merges sparse and dense ranked lists using the "
        "formula score = 1 / (k + rank_sparse) + 1 / (k + rank_dense), typically with k=60. Operating purely "
        "on rank positions eliminates the need to calibrate or normalize incompatible BM25 and cosine score scales.",
    ),
    (
        10,
        "Indirect Prompt Injection Defenses. Malicious instructions embedded inside uploaded PDFs can hijack "
        "unprotected LLM pipelines. Defense-in-depth pairs Layer 1 regex sanitization of override phrases and "
        "special tokens with Layer 2 XML delimiter isolation using <document_context> tags plus explicit "
        "instructions treating retrieved text strictly as passive data.",
    ),
    (
        11,
        "Multi-Step Quiz Verification Agent. The generate -> verify -> regenerate pipeline drafts questions, "
        "audits each item for factual grounding, ambiguity, distractor quality, and answer leakage, and "
        "rewrites or drops flagged items. Full latency in milliseconds, token counts, and estimated USD cost "
        "per step are recorded inside agent_trace.",
    ),
    (
        12,
        "Contextual Thompson Sampling Bandit. To personalize quiz difficulty, the system groups learners "
        "into four contexts: cold_start, struggling, developing, and proficient. Each context maintains a "
        "Beta(alpha, beta) posterior per difficulty arm and samples theta to balance exploring uncertain "
        "arms against exploiting the best-performing arm.",
    ),
    (
        13,
        "Zone-of-Proximal-Development (ZPD) Reward Function. Optimal learning occurs in the 60% to 89% "
        "score band, peaking at 75% (reward 1.0). Scoring 90% or higher on Beginner returns only 0.45 so "
        "the bandit advances the learner, scoring 90%+ on Intermediate returns 0.65, and scoring 80%+ on "
        "Advanced yields full reward 1.0.",
    ),
    (
        14,
        "Gradient Descent & Optimization Dynamics. Gradient descent iteratively moves parameters opposite "
        "the loss gradient, scaled by a learning rate. If the learning rate is set too high, parameter "
        "updates overshoot the valley floor and diverge. Stochastic gradient descent (SGD) estimates "
        "gradients using mini-batches to reduce memory cost and escape flat saddle points.",
    ),
    (
        15,
        "Docker Container Hardening. Production images build from python:3.11-slim with "
        "PYTHONDONTWRITEBYTECODE=1 and PYTHONUNBUFFERED=1. Dependencies install before copying application "
        "code, .dockerignore strips secrets and node_modules, and the server runs under a non-root user "
        "named appuser (UID 1000) for smaller attack surface.",
    ),
]

# 25 labeled queries: (query_text, expected_page, query_style)
BENCHMARK_QUERIES = [
    ("Which HTTP status code is returned for Pydantic JSON validation errors?", 1, "exact"),
    ("What error fires when someone hits the API too fast in one minute?", 1, "paraphrase"),
    ("Why shouldn't you nest millions of growing comments inside a single MongoDB record?", 2, "paraphrase"),
    ("When is embedding nested arrays better than referencing collections?", 2, "exact"),
    ("In what order should compound index fields follow the ESR rule?", 3, "exact"),
    ("How do you detect a slow full-table scan versus using an index shortcut?", 3, "paraphrase"),
    ("How does FastAPI avoid freezing when running a blocking database library?", 4, "paraphrase"),
    ("Which Python keyword pauses a coroutine during non-blocking network I/O?", 4, "exact"),
    ("How many salt rounds does bcrypt use here?", 5, "exact"),
    ("What prevents precomputed lookup tables from cracking identical passwords?", 5, "paraphrase"),
    ("What signing algorithm and expiry claim control JWT tokens?", 6, "exact"),
    ("How can the server recognize logged-in users without storing session rows?", 6, "paraphrase"),
    ("Which BM25 parameter controls document length normalization?", 7, "exact"),
    ("Which retrieval style handles literal error codes and rare acronyms best?", 7, "paraphrase"),
    ("What task_type values are passed to gemini-embedding-001?", 8, "exact"),
    ("How do you match passages that mean the same thing with zero shared words?", 8, "paraphrase"),
    ("What value of k is used in the Reciprocal Rank Fusion formula?", 9, "exact"),
    ("How do you combine two ranked lists whose raw numeric scores use different scales?", 9, "paraphrase"),
    ("What threat occurs when sneaky commands are hidden inside uploaded PDFs?", 10, "paraphrase"),
    ("Which XML tag isolates untrusted source material from instructions?", 10, "exact"),
    ("What metrics are recorded inside agent_trace for every pipeline step?", 11, "exact"),
    ("How does the adaptive engine balance trying uncertain levels vs picking the winner?", 12, "paraphrase"),
    ("What ZPD reward score does a learner get for scoring 95% on Beginner?", 13, "exact"),
    ("Why might training error oscillate and diverge instead of settling smoothly?", 14, "paraphrase"),
    ("Which non-root UID and slim base image harden the backend Dockerfile?", 15, "exact"),
]


def _embed_queries_batch(queries: list[str]) -> list[list[float]]:
    client = _get_genai_client()
    for attempt in range(4):
        try:
            response = client.models.embed_content(
                model=EMBEDDING_MODEL,
                contents=queries,
                config=types.EmbedContentConfig(
                    task_type="RETRIEVAL_QUERY",
                    output_dimensionality=EMBEDDING_DIMS,
                ),
            )
            if response.embeddings:
                return [list(emb.values) for emb in response.embeddings]
            raise RAGError("Empty batch query embeddings returned by Gemini.")
        except Exception as exc:
            msg = str(exc)
            if ("503" in msg or "429" in msg or "UNAVAILABLE" in msg) and attempt < 3:
                wait_s = 15 * (attempt + 1)
                print(f"  [transient error] sleeping {wait_s}s before retry...")
                time.sleep(wait_s)
                continue
            raise
    raise RAGError("Failed to embed benchmark queries.")


def _compute_metrics(ranked_pages_list: list[list[int]], gold_pages: list[int]) -> dict:
    n = len(gold_pages)
    hit1 = hit3 = hit5 = 0
    rr_sum = 0.0

    for ranked, gold in zip(ranked_pages_list, gold_pages):
        if gold in ranked:
            rank = ranked.index(gold) + 1
            if rank == 1:
                hit1 += 1
            if rank <= 3:
                hit3 += 1
            if rank <= 5:
                hit5 += 1
            rr_sum += 1.0 / rank

    return {
        "queries": n,
        "hit_at_1_percent": round((hit1 / n) * 100, 1),
        "hit_at_3_percent": round((hit3 / n) * 100, 1),
        "hit_at_5_percent": round((hit5 / n) * 100, 1),
        "mrr": round(rr_sum / n, 3),
    }


def main():
    print("=" * 72)
    print("Hybrid RAG Retrieval Benchmark (15 Pages x 25 Known-Page Queries)")
    print("=" * 72)

    raw_chunks = [
        {"chunk_id": f"p{page}-c1", "page": page, "text": text}
        for page, text in HANDBOOK_PAGES
    ]
    print("Embedding 15 handbook pages (1 API call)...")
    chunks = embed_document_chunks(raw_chunks)

    query_texts = [q for q, _, _ in BENCHMARK_QUERIES]
    gold_pages = [p for _, p, _ in BENCHMARK_QUERIES]

    print("Embedding 25 benchmark queries (1 API call)...")
    query_vecs = _embed_queries_batch(query_texts)

    tokenized_corpus = [_tokenize(c["text"]) for c in chunks]
    bm25 = BM25Okapi(tokenized_corpus)

    bm25_ranked_all = []
    dense_ranked_all = []
    hybrid_ranked_all = []
    details = []

    for (q_text, gold, style), q_vec in zip(BENCHMARK_QUERIES, query_vecs):
        # 1. Sparse BM25 ranking
        bm25_scores = list(bm25.get_scores(_tokenize(q_text)))
        bm25_order = sorted(range(len(chunks)), key=lambda i: bm25_scores[i], reverse=True)
        bm25_ranks = {i: r for r, i in enumerate(bm25_order, start=1)}
        bm25_pages = [chunks[i]["page"] for i in bm25_order]

        # 2. Dense Gemini Embedding ranking
        dense_scores = [_cosine_similarity(q_vec, c["embedding"]) for c in chunks]
        dense_order = sorted(range(len(chunks)), key=lambda i: dense_scores[i], reverse=True)
        dense_ranks = {i: r for r, i in enumerate(dense_order, start=1)}
        dense_pages = [chunks[i]["page"] for i in dense_order]

        # 3. Hybrid RRF ranking (matches backend/rag.py)
        rrf_scores = {
            i: (1.0 / (RRF_K + dense_ranks[i])) + (1.0 / (RRF_K + bm25_ranks[i]))
            for i in range(len(chunks))
        }
        hybrid_order = sorted(range(len(chunks)), key=lambda i: rrf_scores[i], reverse=True)
        hybrid_pages = [chunks[i]["page"] for i in hybrid_order]

        bm25_ranked_all.append(bm25_pages)
        dense_ranked_all.append(dense_pages)
        hybrid_ranked_all.append(hybrid_pages)

        details.append(
            {
                "query": q_text,
                "style": style,
                "gold_page": gold,
                "bm25_rank": bm25_pages.index(gold) + 1,
                "dense_rank": dense_pages.index(gold) + 1,
                "hybrid_rank": hybrid_pages.index(gold) + 1,
            }
        )

    bm25_metrics = _compute_metrics(bm25_ranked_all, gold_pages)
    dense_metrics = _compute_metrics(dense_ranked_all, gold_pages)
    hybrid_metrics = _compute_metrics(hybrid_ranked_all, gold_pages)

    print("\nAggregate Retrieval Metrics:")
    print(f"{'Method':18s} | {'Hit@1':>7s} | {'Hit@3':>7s} | {'Hit@5':>7s} | {'MRR':>6s}")
    print("-" * 58)
    for label, m in [
        ("BM25 Only", bm25_metrics),
        ("Embeddings Only", dense_metrics),
        ("Hybrid RRF", hybrid_metrics),
    ]:
        print(
            f"{label:18s} | {m['hit_at_1_percent']:6.1f}% | {m['hit_at_3_percent']:6.1f}% | "
            f"{m['hit_at_5_percent']:6.1f}% | {m['mrr']:6.3f}"
        )

    out_path = ROOT_DIR / "scripts" / "rag_benchmark_results.json"
    out_path.write_text(
        json.dumps(
            {
                "pages": len(chunks),
                "queries": len(BENCHMARK_QUERIES),
                "bm25_only": bm25_metrics,
                "dense_only": dense_metrics,
                "hybrid_rrf": hybrid_metrics,
                "details": details,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nSaved results to: {out_path}")
    print("=" * 72)


if __name__ == "__main__":
    main()