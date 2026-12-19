"""Authentication and user management routes."""

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Request, status

from backend.database.db import utc_now_iso
from backend.models.schemas import LoginRequest, TokenResponse, UserCreateRequest
from backend.security.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    require_admin,
    verify_password,
)
from backend.services.audit_service import log_audit_event

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request) -> TokenResponse:
    db = request.app.state.db
    settings = request.app.state.settings

    with db.connect() as conn:
        user = conn.execute(
            "SELECT id, username, password_hash, role, is_active FROM users WHERE username = ?",
            (body.username.strip(),),
        ).fetchone()

    if user is None or not user["is_active"] or not verify_password(body.password, user["password_hash"]):
        log_audit_event(
            db,
            event_type="auth.login_failed",
            actor=body.username.strip()[:64],
            severity="medium",
            details={"reason": "Invalid credentials or inactive account"},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )

    now = utc_now_iso()
    with db.connect() as conn:
        conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now, user["id"]))
        conn.commit()

    token = create_access_token(
        subject=user["username"],
        role=user["role"],
        secret_key=settings.secret_key,
        expire_minutes=settings.token_expire_minutes,
    )
    log_audit_event(
        db,
        event_type="auth.login_success",
        actor=user["username"],
        severity="info",
        details={"role": user["role"]},
    )
    return TokenResponse(
        access_token=token,
        username=user["username"],
        role=user["role"],
        expires_in_minutes=settings.token_expire_minutes,
    )


@router.get("/me")
def get_me(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return user


@router.get("/users")
def list_users(
    request: Request,
    _admin: Dict[str, Any] = Depends(require_admin),
) -> List[Dict[str, Any]]:
    with request.app.state.db.connect() as conn:
        rows = conn.execute(
            "SELECT id, username, role, is_active, created_at, last_login_at FROM users ORDER BY id ASC"
        ).fetchall()
    return [
        {
            "id": r["id"],
            "username": r["username"],
            "role": r["role"],
            "is_active": bool(r["is_active"]),
            "created_at": r["created_at"],
            "last_login_at": r["last_login_at"],
        }
        for r in rows
    ]


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(
    body: UserCreateRequest,
    request: Request,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    db = request.app.state.db
    username = body.username.strip()
    pw_hash = hash_password(body.password)
    now = utc_now_iso()
    try:
        with db.connect() as conn:
            conn.execute(
                """
                INSERT INTO users (username, password_hash, role, is_active, created_at)
                VALUES (?, ?, ?, 1, ?)
                """,
                (username, pw_hash, body.role, now),
            )
            conn.commit()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username already exists.",
        )

    log_audit_event(
        db,
        event_type="auth.user_created",
        actor=admin["username"],
        severity="info",
        details={"created_username": username, "role": body.role},
    )
    return {"username": username, "role": body.role, "created_at": now}
