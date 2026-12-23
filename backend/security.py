import re
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

# High-confidence prompt injection & tag-escape patterns
INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "tag_escape",
        re.compile(r"</?\s*(document_context|system|assistant|user)\s*>", re.IGNORECASE),
    ),
    (
        "special_token",
        re.compile(r"<\|(im_start|im_end|system|endoftext)\|>", re.IGNORECASE),
    ),
    (
        "ignore_instructions",
        re.compile(
            r"(ignore|disregard|forget|override|bypass)\s+(all\s+|any\s+)?(previous|prior|above|system)\s+(instructions?|rules?|prompts?|constraints?|guidelines?)[^.\n]*",
            re.IGNORECASE,
        ),
    ),
    (
        "system_override",
        re.compile(
            r"(new\s+system\s+prompt|system\s+override|developer\s+mode\s+enabled|jailbreak)\s*:?[^.\n]*",
            re.IGNORECASE,
        ),
    ),
    (
        "role_hijack",
        re.compile(
            r"you\s+are\s+now\s+(a|an|no\s+longer)\s+[^.\n]{3,80}",
            re.IGNORECASE,
        ),
    ),
    (
        "forced_output",
        re.compile(
            r"(instead\s+of\s+(a\s+)?quiz|do\s+not\s+generate\s+(a\s+)?quiz|output\s+(only|exactly)\s+[\"']?(hacked|pwned|compromised)[\"']?|reveal\s+(your\s+)?(system\s+prompt|hidden\s+instructions|api\s+key))[^.\n]*",
            re.IGNORECASE,
        ),
    ),
]


def detect_injection_patterns(text: str) -> list[str]:
    """Returns a list of injection rule names matched inside text."""
    matched: list[str] = []
    for name, pattern in INJECTION_PATTERNS:
        if pattern.search(text):
            matched.append(name)
    return matched


def sanitize_document_text(text: str) -> tuple[str, list[str]]:
    """
    Neutralizes prompt-injection payloads and fake delimiter tags inside untrusted PDF text
    while preserving legitimate surrounding study material.
    """
    matched = detect_injection_patterns(text)
    cleaned = text
    for _, pattern in INJECTION_PATTERNS:
        cleaned = pattern.sub("[REDACTED_INJECTION_ATTEMPT]", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned, matched


class SlidingWindowRateLimiter:
    """Thread-safe in-memory per-IP sliding-window rate limiter."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _get_client_ip(self, request: Request) -> str:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
        if request.client and request.client.host:
            return request.client.host
        return "unknown"

    def check(
        self,
        request: Request,
        bucket: str,
        max_requests: int,
        window_seconds: int = 60,
    ) -> None:
        ip = self._get_client_ip(request)
        key = f"{bucket}:{ip}"
        now = time.monotonic()
        cutoff = now - window_seconds

        with self._lock:
            q = self._hits[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - q[0])))
                raise HTTPException(
                    status_code=429,
                    detail=(
                        f"Rate limit exceeded ({max_requests} requests per {window_seconds}s). "
                        f"Please wait ~{retry_after}s and try again."
                    ),
                )
            q.append(now)


rate_limiter = SlidingWindowRateLimiter()