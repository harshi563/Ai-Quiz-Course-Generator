import io
import math
import os
import re
import time

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pypdf import PdfReader
from rank_bm25 import BM25Okapi

from backend.security import sanitize_document_text

load_dotenv(override=True)

EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIMS = 768
MAX_PDF_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_PDF_PAGES = 60
MAX_CHUNKS = 150
CHUNK_WORDS = 220
OVERLAP_WORDS = 40
RRF_K = 60


class RAGError(Exception):
    """Custom error raised during PDF parsing, embedding, or retrieval."""


def _get_genai_client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RAGError("GEMINI_API_KEY is missing in .env.")
    return genai.Client(api_key=api_key)


def _tokenize(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def extract_pdf_chunks(
    file_bytes: bytes, filename: str, sanitize: bool = True
) -> tuple[str, int, list[dict]]:
    """Extracts text from a PDF page-by-page, sanitizes injections, and splits into overlapping chunks."""
    if not file_bytes:
        raise RAGError("Uploaded PDF file is empty.")
    if len(file_bytes) > MAX_PDF_BYTES:
        raise RAGError("PDF exceeds the 10 MB size limit.")

    try:
        reader = PdfReader(io.BytesIO(file_bytes))
    except Exception as exc:
        raise RAGError(f"Could not read PDF file: {exc}") from exc

    page_count = len(reader.pages)
    if page_count == 0:
        raise RAGError("PDF has 0 pages.")
    if page_count > MAX_PDF_PAGES:
        raise RAGError(
            f"PDF has {page_count} pages. Please upload a PDF with {MAX_PDF_PAGES} pages or fewer."
        )

    raw_title = ""
    if reader.metadata and getattr(reader.metadata, "title", None):
        raw_title = str(reader.metadata.title).strip()
    title = (
        raw_title
        or os.path.splitext(filename)[0].replace("_", " ").replace("-", " ").strip()
        or "Uploaded PDF"
    )

    chunks: list[dict] = []
    step = max(1, CHUNK_WORDS - OVERLAP_WORDS)

    for page_idx, page in enumerate(reader.pages, start=1):
        try:
            page_text = page.extract_text() or ""
        except Exception:
            page_text = ""

        cleaned = re.sub(r"\s+", " ", page_text).strip()
        if sanitize and cleaned:
            cleaned, _ = sanitize_document_text(cleaned)

        if not cleaned:
            continue

        words = cleaned.split(" ")
        if len(words) <= CHUNK_WORDS:
            chunks.append(
                {
                    "chunk_id": f"p{page_idx}-c1",
                    "page": page_idx,
                    "text": cleaned,
                }
            )
        else:
            chunk_num = 1
            for start in range(0, len(words), step):
                window = words[start : start + CHUNK_WORDS]
                if len(window) < 20 and chunk_num > 1:
                    break
                chunks.append(
                    {
                        "chunk_id": f"p{page_idx}-c{chunk_num}",
                        "page": page_idx,
                        "text": " ".join(window),
                    }
                )
                chunk_num += 1
                if start + CHUNK_WORDS >= len(words):
                    break

        if len(chunks) >= MAX_CHUNKS:
            chunks = chunks[:MAX_CHUNKS]
            break

    if not chunks:
        raise RAGError(
            "No extractable text found in this PDF. Scanned image-only PDFs are not supported."
        )

    return title, page_count, chunks


def embed_document_chunks(chunks: list[dict]) -> list[dict]:
    """Generates 768-dim Gemini embeddings for every document chunk in batches."""
    client = _get_genai_client()
    batch_size = 25
    all_embeddings: list[list[float]] = []

    for i in range(0, len(chunks), batch_size):
        batch_texts = [c["text"] for c in chunks[i : i + batch_size]]
        response = None
        last_exc: Exception | None = None

        for attempt in range(3):
            try:
                response = client.models.embed_content(
                    model=EMBEDDING_MODEL,
                    contents=batch_texts,
                    config=types.EmbedContentConfig(
                        task_type="RETRIEVAL_DOCUMENT",
                        output_dimensionality=EMBEDDING_DIMS,
                    ),
                )
                break
            except Exception as exc:
                last_exc = exc
                if (
                    "503" in str(exc) or "429" in str(exc) or "UNAVAILABLE" in str(exc)
                ) and attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise RAGError(f"Failed to embed PDF chunks: {exc}") from exc

        if response is None or not response.embeddings:
            raise RAGError(f"Gemini returned empty embeddings: {last_exc}")

        for emb in response.embeddings:
            all_embeddings.append(list(emb.values))

    enriched: list[dict] = []
    for chunk, vec in zip(chunks, all_embeddings):
        enriched.append({**chunk, "embedding": vec})
    return enriched


def _embed_query(query: str) -> list[float]:
    client = _get_genai_client()
    last_exc: Exception | None = None

    for attempt in range(3):
        try:
            response = client.models.embed_content(
                model=EMBEDDING_MODEL,
                contents=query,
                config=types.EmbedContentConfig(
                    task_type="RETRIEVAL_QUERY",
                    output_dimensionality=EMBEDDING_DIMS,
                ),
            )
            if response.embeddings:
                return list(response.embeddings[0].values)
            raise RAGError("Empty query embedding returned by Gemini.")
        except Exception as exc:
            last_exc = exc
            if (
                "503" in str(exc) or "429" in str(exc) or "UNAVAILABLE" in str(exc)
            ) and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise RAGError(f"Failed to embed search query: {exc}") from exc

    raise RAGError(f"Failed to embed search query: {last_exc}")


def retrieve_relevant_chunks(
    chunks: list[dict], query: str, top_k: int = 8
) -> list[dict]:
    """
    Hybrid Retrieval using Dense Cosine Similarity (Gemini Embeddings) + Sparse BM25,
    combined via Reciprocal Rank Fusion (RRF).
    """
    if not chunks:
        return []
    if len(chunks) <= top_k:
        return sorted(chunks, key=lambda c: (c["page"], c["chunk_id"]))

    effective_query = (
        query.strip()
        or "key concepts definitions principles architecture mechanisms examples summary"
    )

    # 1. Dense ranking (Gemini embeddings)
    query_vec = _embed_query(effective_query)
    dense_scores = [
        _cosine_similarity(query_vec, c.get("embedding", [])) for c in chunks
    ]
    dense_order = sorted(
        range(len(chunks)), key=lambda idx: dense_scores[idx], reverse=True
    )
    dense_ranks = {idx: rank for rank, idx in enumerate(dense_order, start=1)}

    # 2. Sparse ranking (BM25)
    tokenized_corpus = [_tokenize(c["text"]) for c in chunks]
    query_tokens = _tokenize(effective_query)
    if query_tokens and any(tokenized_corpus):
        bm25 = BM25Okapi(tokenized_corpus)
        bm25_scores = list(bm25.get_scores(query_tokens))
    else:
        bm25_scores = [0.0] * len(chunks)

    bm25_order = sorted(
        range(len(chunks)), key=lambda idx: bm25_scores[idx], reverse=True
    )
    bm25_ranks = {idx: rank for rank, idx in enumerate(bm25_order, start=1)}

    # 3. Reciprocal Rank Fusion (RRF)
    rrf_scores = {
        idx: (1.0 / (RRF_K + dense_ranks[idx])) + (1.0 / (RRF_K + bm25_ranks[idx]))
        for idx in range(len(chunks))
    }

    top_indices = sorted(
        range(len(chunks)), key=lambda idx: rrf_scores[idx], reverse=True
    )[:top_k]

    selected = [chunks[idx] for idx in top_indices]
    return sorted(selected, key=lambda c: (c["page"], c["chunk_id"]))