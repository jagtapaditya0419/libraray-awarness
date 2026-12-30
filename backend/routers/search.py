"""Fast unified autocomplete & instant suggestion router across Books, Awareness & E-Library."""

from __future__ import annotations

from fastapi import APIRouter, Query

from ..db import db
from ..services.query_parser import parse_book_query

router = APIRouter(prefix="/api/search", tags=["search"])


@router.get("/suggest")
def unified_suggest(q: str = Query(default="", max_length=120)) -> dict:
    q_clean = q.strip()
    if not q_clean:
        return {
            "query": "",
            "detected_filters": [],
            "books": [],
            "awareness": [],
            "resources": [],
            "quick_queries": [
                "Karnataka Class 10",
                "Class 8",
                "NCERT Science",
                "NMMS Scholarship",
                "Elmasri",
                "Python",
            ],
        }

    parsed = parse_book_query(q_clean)
    try:
        books = db.search_available_books(q=q_clean)[:5]
    except Exception:
        books = []

    try:
        awareness = db.list_awareness(q=q_clean)[:4]
    except Exception:
        awareness = []

    try:
        resources = db.search_digital_resources(q=q_clean)[:4]
    except Exception:
        resources = []

    return {
        "query": q_clean,
        "detected_filters": parsed.detected_filters(),
        "books": [
            {
                "book_id": b.get("book_id"),
                "title": b.get("title"),
                "subtitle": f"{b.get('authors', '')} • {b.get('branch_code', '')} • {b.get('publisher_name', '')}",
                "available_copies": b.get("available_copies"),
                "total_copies": b.get("total_copies"),
            }
            for b in books
        ],
        "awareness": [
            {
                "awareness_id": a.get("awareness_id"),
                "title": a.get("title"),
                "category": a.get("category"),
                "official_url": a.get("official_url"),
            }
            for a in awareness
        ],
        "resources": [
            {
                "resource_id": r.get("resource_id"),
                "title": r.get("title"),
                "source_type": r.get("source_type"),
                "access_url": r.get("access_url"),
            }
            for r in resources
        ],
    }
