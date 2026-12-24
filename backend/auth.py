import os
import re
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from dotenv import load_dotenv
from fastapi import HTTPException, Request

load_dotenv()

JWT_ALGORITHM = "HS256"
JWT_EXPIRE_DAYS = 7
_EPHEMERAL_FALLBACK_SECRET = secrets.token_urlsafe(32)


def _get_jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET", "").strip()
    return secret or _EPHEMERAL_FALLBACK_SECRET


def hash_password(password: str) -> str:
    """Hashes a plaintext password using bcrypt with a random salt."""
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12))
    return hashed.decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verifies a plaintext password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"), password_hash.encode("utf-8")
        )
    except ValueError:
        return False


def create_access_token(user_id: str, email: str, name: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "name": name,
        "iat": now,
        "exp": now + timedelta(days=JWT_EXPIRE_DAYS),
    }
    return jwt.encode(payload, _get_jwt_secret(), algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    try:
        return jwt.decode(
            token, _get_jwt_secret(), algorithms=[JWT_ALGORITHM]
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=401, detail="Session expired. Please log in again."
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=401, detail="Invalid authentication token."
        ) from exc


def extract_bearer_token(request: Request) -> str | None:
    auth_header = request.headers.get("authorization", "").strip()
    if not auth_header:
        return None
    parts = auth_header.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1].strip() or None


def get_optional_user(request: Request) -> dict | None:
    """Returns decoded JWT claims if a valid Bearer token is present, otherwise None (Guest Mode)."""
    token = extract_bearer_token(request)
    if not token:
        return None
    try:
        return jwt.decode(
            token, _get_jwt_secret(), algorithms=[JWT_ALGORITHM]
        )
    except jwt.InvalidTokenError:
        return None


def require_authenticated_user(request: Request) -> dict:
    """Requires a valid Bearer JWT token, otherwise raises 401 Unauthorized."""
    token = extract_bearer_token(request)
    if not token:
        raise HTTPException(
            status_code=401,
            detail="Authentication required. Please log in to perform this action.",
        )
    return decode_access_token(token)


def resolve_guest_id(request: Request) -> str:
    """
    Reads an optional per-browser X-Guest-Id header so guests do not share history.
    Always prefixes with 'guest:' so it can never impersonate a user email.
    """
    raw = request.headers.get("x-guest-id", "").strip()
    clean = re.sub(r"[^a-zA-Z0-9_-]", "", raw)[:64]
    if len(clean) >= 8:
        return f"guest:{clean}"
    return "guest"