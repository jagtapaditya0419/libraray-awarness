"""QR-assisted circulation desk, loans ledger, and student registry endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from ..db import db
from ..models import CreateStudentRequest, ScanLendingRequest
from .auth import get_current_user, require_roles

router = APIRouter(prefix="/api/lending", tags=["lending"])


@router.post("/scan")
def scan_qr_lending(
    payload: ScanLendingRequest,
    _user: dict = Depends(get_current_user),
) -> dict:
    try:
        result = db.scan_lending(qr_code_token=payload.qr_code_token, usn=payload.usn)
        return result
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        msg = str(exc)
        status = 409 if "No available copies" in msg else 400
        raise HTTPException(status_code=status, detail=msg) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/loans")
def list_loans(
    active_only: bool = Query(default=False),
    overdue_only: bool = Query(default=False),
    _user: dict = Depends(require_roles("teacher", "librarian")),
) -> dict:
    try:
        items = db.list_loans(active_only=active_only, overdue_only=overdue_only)
        return {"items": items, "count": len(items)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/students")
def list_students() -> dict:
    try:
        items = db.list_students()
        return {"items": items, "count": len(items)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/students", status_code=201)
def create_student(
    payload: CreateStudentRequest,
    _user: dict = Depends(require_roles("librarian", "teacher")),
) -> dict:
    try:
        student = db.create_student(payload)
        return {"student": student}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        msg = str(exc)
        status = 409 if "unique" in msg.lower() or "duplicate" in msg.lower() else 400
        raise HTTPException(status_code=status, detail=msg) from exc
