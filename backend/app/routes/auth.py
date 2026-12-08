"""Authentication endpoints for student registration, sign-in, logout, and session check."""

import re

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.learner import LearnerProfile
from app.services.auth_service import (
    authenticate_learner,
    get_current_learner,
    register_learner_account,
    serialize_auth_user,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{3,64}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterRequest(BaseModel):
    """Validated payload for registering a new PERIODIX student account."""

    username: str = Field(..., min_length=3, max_length=64)
    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(..., min_length=6, max_length=128)
    display_name: str = Field(..., min_length=2, max_length=100)
    focus_goal: str = Field(default="General Chemistry Mastery", min_length=3, max_length=160)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        stripped = value.strip()
        if not USERNAME_RE.match(stripped):
            raise ValueError("Username must be 3-64 characters using letters, numbers, '.', '_', or '-'.")
        return stripped.lower()

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        stripped = value.strip().lower()
        if not EMAIL_RE.match(stripped):
            raise ValueError("Provide a valid email address.")
        return stripped

    @field_validator("display_name", "focus_goal")
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be blank.")
        return stripped


class LoginRequest(BaseModel):
    """Validated login credentials accepting username or email."""

    identifier: str = Field(..., min_length=3, max_length=160)
    password: str = Field(..., min_length=1, max_length=128)


@router.post("/register", status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> dict:
    """Register a unique student account with its own isolated empty learning workspace."""
    learner, token = register_learner_account(
        db=db,
        username=payload.username,
        email=payload.email,
        password=payload.password,
        display_name=payload.display_name,
        focus_goal=payload.focus_goal,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": serialize_auth_user(learner),
    }


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> dict:
    """Sign into an existing student account using username or email."""
    learner, token = authenticate_learner(
        db=db,
        identifier=payload.identifier,
        password=payload.password,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": serialize_auth_user(learner),
    }


@router.post("/logout")
def logout() -> dict:
    """Acknowledge client sign-out cleanly."""
    return {"status": "logged_out"}


@router.get("/me")
def read_current_user(current_learner: LearnerProfile = Depends(get_current_learner)) -> dict:
    """Return the currently authenticated student profile and XP rank."""
    return {"user": serialize_auth_user(current_learner)}
