"""SQL views, branch inventory, and GROUP BY / HAVING analytics endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from ..db import db
from .auth import require_roles

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/summary")
def analytics_summary(
    min_loans: int = Query(default=1, ge=1, le=50),
    _user: dict = Depends(require_roles("teacher", "librarian")),
) -> dict:
    try:
        return db.get_analytics_summary(min_loans=min_loans)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/programmes")
def list_programmes() -> dict:
    try:
        items = db.list_programmes()
        return {"items": items}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
