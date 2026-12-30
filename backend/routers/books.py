"""Main Library physical catalog, live web book search (Open Library + Google Books), and preview."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Query

from ..db import db
from ..models import CreateBookCopyRequest, ImportCatalogBookRequest
from ..services.google_books import fetch_google_books_preview, search_google_books_web
from ..services.open_library import search_open_library
from ..services.query_parser import parse_book_query
from .auth import require_roles

router = APIRouter(prefix="/api/books", tags=["books"])


@router.get("/search")
async def search_books(
    q: str = Query(default="", max_length=150),
    programme: str = Query(default="", max_length=16),
    enrich: bool = Query(default=True),
) -> dict:
    q_clean = q.strip()
    parsed = parse_book_query(q_clean)

    # When browsing with no query, show physical Main Library copies from DB.
    if not q_clean:
        try:
            physical_copies = db.search_available_books(q="", programme_code=programme)
            catalog_books = db.search_catalog_books(q="")
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

        return {
            "query": "",
            "detected_filters": [],
            "physical_copies": physical_copies,
            "catalog_books": catalog_books,
            "open_library_preview": [],
            "open_library_status": "browse_local",
        }

    # For any non-empty search query, search live across the web (Open Library + Google Books)
    # AND also check matching physical shelf copies in Main Library across title/author/class/year/publisher/ISBN.
    web_results: list[dict] = []
    status_parts: list[str] = []
    physical_copies: list[dict] = []

    try:
        physical_copies = db.search_available_books(q=q_clean, programme_code=programme)
    except Exception:
        physical_copies = []

    if enrich:
        web_q = parsed.web_query or q_clean
        ol_res, gb_res = await asyncio.gather(
            search_open_library(q_clean, limit=10),
            search_google_books_web(web_q, limit=6),
            return_exceptions=True,
        )
        if isinstance(ol_res, Exception):
            status_parts.append(f"Open Library error: {ol_res}")
        else:
            web_results.extend(ol_res)
            status_parts.append(f"Open Library: {len(ol_res)}")

        if isinstance(gb_res, Exception):
            status_parts.append(f"Google Books error: {gb_res}")
        elif gb_res:
            web_results.extend(gb_res)
            status_parts.append(f"Google Books: {len(gb_res)}")

    return {
        "query": q_clean,
        "detected_filters": parsed.detected_filters(),
        "physical_copies": physical_copies,
        "catalog_books": [],
        "open_library_preview": web_results,
        "open_library_status": ", ".join(status_parts) if status_parts else "ok",
    }


@router.post("/copies", status_code=201)
def create_physical_copy(
    payload: CreateBookCopyRequest,
    _user: dict = Depends(require_roles("librarian")),
) -> dict:
    try:
        created = db.create_book_copy(payload)
        return {"copy": created}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/import", status_code=201)
def import_book_to_library(payload: ImportCatalogBookRequest) -> dict:
    try:
        book = db.upsert_catalog_book(payload)
        return {"book": book}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/{book_id}/detail")
async def get_book_detail_with_live_overlay(book_id: int) -> dict:
    book = db.get_book_detail(book_id)
    if not book:
        raise HTTPException(status_code=404, detail=f"Book {book_id} not found")

    try:
        google_preview = await fetch_google_books_preview(
            isbn_13=book.get("isbn_13"),
            title=book.get("title"),
        )
    except Exception as exc:
        google_preview = {
            "configured": True,
            "available": False,
            "message": f"Google Books lookup failed: {exc}",
        }

    return {
        "book": book,
        "google_books_preview": google_preview,
    }
