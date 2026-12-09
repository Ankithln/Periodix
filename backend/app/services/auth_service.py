"""Authentication, password hashing, token verification, and learner account isolation."""

import base64
import hashlib
import hmac
import json
import secrets
import time
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.learner import ActivityEvent, LearnerProfile
from app.services.achievement_service import compute_rank_from_xp

PBKDF2_ITERATIONS = 80_000
security = HTTPBearer(auto_error=False)


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def hash_password(password: str) -> str:
    """Hash a plaintext password using salted PBKDF2-HMAC-SHA256."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${_b64url_encode(salt)}${_b64url_encode(digest)}"


def verify_password(password: str, stored_hash: str | None) -> bool:
    """Verify plaintext password against stored PBKDF2 hash in constant time."""
    if not stored_hash or "$" not in stored_hash:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
        return False
    try:
        iterations = int(parts[1])
        salt = _b64url_decode(parts[2])
        expected_digest = _b64url_decode(parts[3])
    except (ValueError, TypeError):
        return False

    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(candidate, expected_digest)


def create_access_token(learner: LearnerProfile) -> str:
    """Create a signed HMAC-SHA256 bearer token scoped to one learner account."""
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": str(learner.id),
        "username": learner.username,
        "iat": now,
        "exp": now + settings.auth_token_ttl_seconds,
    }
    signing_input = (
        f"{_b64url_encode(json.dumps(header, separators=(',', ':')).encode('utf-8'))}."
        f"{_b64url_encode(json.dumps(payload, separators=(',', ':')).encode('utf-8'))}"
    )
    signature = hmac.new(
        settings.auth_secret_key.encode("utf-8"),
        signing_input.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    return f"{signing_input}.{_b64url_encode(signature)}"


def decode_access_token(token: str) -> dict:
    """Validate token signature and expiration and return decoded claims."""
    parts = token.split(".")
    if len(parts) != 3:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        )

    signing_input = f"{parts[0]}.{parts[1]}"
    expected_sig = hmac.new(
        settings.auth_secret_key.encode("utf-8"),
        signing_input.encode("utf-8"),
        hashlib.sha256,
    ).digest()

    try:
        actual_sig = _b64url_decode(parts[2])
        if not hmac.compare_digest(actual_sig, expected_sig):
            raise ValueError("Signature mismatch")
        payload = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or corrupted authentication token.",
        ) from exc

    if int(payload.get("exp", 0)) < int(time.time()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
        )
    return payload


def serialize_auth_user(learner: LearnerProfile) -> dict:
    """Return safe public user details and XP rank metadata without password hash."""
    return {
        "id": learner.id,
        "username": learner.username,
        "email": learner.email,
        "display_name": learner.display_name,
        "focus_goal": learner.focus_goal,
        "xp": learner.xp,
        "streak_days": learner.streak_days,
        "rank": compute_rank_from_xp(learner.xp),
        "last_active_at": learner.last_active_at.isoformat() if learner.last_active_at else None,
        "created_at": learner.created_at.isoformat(),
    }


def register_learner_account(
    db: Session,
    username: str,
    email: str,
    password: str,
    display_name: str,
    focus_goal: str = "General Chemistry Mastery",
) -> tuple[LearnerProfile, str]:
    """Create a brand-new student account with an empty initial learning profile."""
    normalized_username = username.strip().lower()
    normalized_email = email.strip().lower()

    existing = db.scalar(
        select(LearnerProfile).where(
            (LearnerProfile.username == normalized_username)
            | (LearnerProfile.email == normalized_email)
        )
    )
    if existing is not None:
        if existing.username == normalized_username:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Username '{normalized_username}' is already taken.",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Email '{normalized_email}' is already registered.",
        )

    learner = LearnerProfile(
        username=normalized_username,
        email=normalized_email,
        password_hash=hash_password(password),
        display_name=display_name.strip(),
        focus_goal=focus_goal.strip() or "General Chemistry Mastery",
        xp=0,
        streak_days=0,
        last_quiz_date=None,
        last_active_at=datetime.now(timezone.utc),
    )
    db.add(learner)
    db.flush()

    db.add(
        ActivityEvent(
            learner_id=learner.id,
            event_type="account_created",
            title="Account Initialized",
            description=f"Created personal PERIODIX learning workspace for {learner.display_name}.",
            xp_delta=0,
        )
    )
    db.commit()
    db.refresh(learner)

    token = create_access_token(learner)
    return learner, token


def authenticate_learner(db: Session, identifier: str, password: str) -> tuple[LearnerProfile, str]:
    """Authenticate an existing student by username or email and return a fresh access token."""
    cleaned = identifier.strip().lower()
    learner = db.scalar(
        select(LearnerProfile).where(
            (LearnerProfile.username == cleaned) | (LearnerProfile.email == cleaned)
        )
    )
    if learner is None or not verify_password(password, learner.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password.",
        )

    if learner.password_hash and f"${PBKDF2_ITERATIONS}$" not in learner.password_hash:
        learner.password_hash = hash_password(password)

    learner.last_active_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(learner)

    token = create_access_token(learner)
    return learner, token


def get_current_learner(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    db: Session = Depends(get_db),
) -> LearnerProfile:
    """FastAPI dependency enforcing authenticated user-level access control."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in.",
        )

    claims = decode_access_token(credentials.credentials)
    try:
        learner_id = int(claims["sub"])
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication subject.",
        ) from exc

    learner = db.scalar(select(LearnerProfile).where(LearnerProfile.id == learner_id))
    if learner is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not found. Please sign in again.",
        )
    return learner
