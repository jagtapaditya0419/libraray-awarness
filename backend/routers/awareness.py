"""Awareness portal endpoints for government school schemes, scholarships, and safety."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from ..db import db
from ..models import CreateAwarenessRequest
from .auth import require_roles

router = APIRouter(prefix="/api/awareness", tags=["awareness"])


@router.get("")
def list_awareness_programs(
    q: str = Query(default="", max_length=120),
    category: str = Query(default="", max_length=40),
    programme: str = Query(default="", max_length=16),
) -> dict:
    try:
        items = db.list_awareness(q=q, category=category, programme_code=programme)
        return {"items": items, "count": len(items)}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("", status_code=201)
def create_awareness_program(
    payload: CreateAwarenessRequest,
    _user: dict = Depends(require_roles("teacher", "librarian")),
) -> dict:
    try:
        item = db.create_awareness(payload)
        return {"item": item}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
