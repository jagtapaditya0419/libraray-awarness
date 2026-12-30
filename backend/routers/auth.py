"""Real authentication & authorization router (register, login, token verification)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException

from ..config import settings
from ..models import AuthLoginRequest, AuthRegisterRequest
from ..services.auth_service import (
    authenticate_user,
    create_access_token,
    register_user,
    verify_access_token,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

PURPOSE_TO_TAB = {
    "scholarships": "awareness",
    "books": "library",
    "elibrary": "elibrary",
    "analytics": "analytics",
}


def get_current_user(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Authentication required. Please sign in.")
    token = authorization.split(" ", 1)[1].strip()
    payload = verify_access_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Session expired or invalid token. Please sign in again.")
    return payload


def require_roles(*allowed_roles: str):
    def _checker(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        if user.get("role") not in allowed_roles:
            raise HTTPException(
                status_code=403,
                detail=f"Requires role: {', '.join(allowed_roles)}. You are signed in as '{user.get('role')}'.",
            )
        return user

    return _checker


def _build_auth_response(user: dict[str, Any], purpose: str, custom_note: str | None) -> dict[str, Any]:
    note = (custom_note or "").strip()
    token = create_access_token(user, purpose=purpose, custom_note=note)
    recommended_tab = PURPOSE_TO_TAB.get(purpose.lower(), "awareness")
    return {
        "authenticated": True,
        "access_token": token,
        "token_type": "bearer",
        "user_id": user["user_id"],
        "email": user["email"],
        "role": user["role"],
        "display_name": user["full_name"],
        "usn": user.get("usn"),
        "purpose": purpose,
        "custom_note": note,
        "recommended_tab": recommended_tab,
    }


@router.post("/register", status_code=201)
def register(payload: AuthRegisterRequest) -> dict[str, Any]:
    if payload.role == "librarian":
        if not payload.librarian_pin or payload.librarian_pin.strip() != settings.librarian_pin:
            raise HTTPException(
                status_code=403,
                detail="Valid Librarian Registration PIN is required to register as Librarian (demo: LIB2026).",
            )
    try:
        user = register_user(
            email=payload.email,
            password=payload.password,
            full_name=payload.full_name,
            role=payload.role,
            usn=payload.usn,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _build_auth_response(user, payload.purpose, payload.custom_note)


@router.post("/login")
def login(payload: AuthLoginRequest) -> dict[str, Any]:
    try:
        user = authenticate_user(email=payload.email, password=payload.password)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    return _build_auth_response(user, payload.purpose, payload.custom_note)


@router.get("/me")
def me(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    return {"authenticated": True, "user": user}
