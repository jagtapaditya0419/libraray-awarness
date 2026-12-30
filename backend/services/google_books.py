"""Google Books API v1 live UI enrichment client.

Rules implemented:
- Strictly on-demand live overlay (never bulk-persisted in DB due to terms).
- Requires GOOGLE_BOOKS_API_KEY (keyless requests return HTTP 429).
- Implements plain q={isbn} fallback and manual industryIdentifiers check
  in case isbn: field-operator queries return zero results.
"""

from __future__ import annotations

import re
from typing import Any

import httpx

from ..config import settings


def _matches_isbn(volume_info: dict[str, Any], target_isbn: str) -> bool:
    target = re.sub(r"[^0-9Xx]", "", target_isbn)
    for ident in volume_info.get("industryIdentifiers") or []:
        val = re.sub(r"[^0-9Xx]", "", str(ident.get("identifier", "")))
        if val and val == target:
            return True
    return False


async def fetch_google_books_preview(isbn_13: str | None = None, title: str | None = None) -> dict[str, Any]:
    if not settings.google_books_api_key:
        return {
            "configured": False,
            "available": False,
            "message": "GOOGLE_BOOKS_API_KEY is not set in .env. Add a Google Cloud Books API key for live Google Books descriptions & previews.",
        }

    isbn_clean = re.sub(r"[^0-9Xx]", "", isbn_13 or "")
    params_base = {"key": settings.google_books_api_key, "maxResults": "5"}

    async with httpx.AsyncClient(timeout=10.0) as client:
        items: list[dict[str, Any]] = []
        if isbn_clean:
            resp = await client.get(
                "https://www.googleapis.com/books/v1/volumes",
                params={**params_base, "q": f"isbn:{isbn_clean}"},
            )
            resp.raise_for_status()
            items = resp.json().get("items") or []

            # Safeguard for field-operator edge cases: fall back once to plain q={isbn}
            if not items:
                fallback = await client.get(
                    "https://www.googleapis.com/books/v1/volumes",
                    params={**params_base, "q": isbn_clean},
                )
                fallback.raise_for_status()
                raw_items = fallback.json().get("items") or []
                items = [
                    it for it in raw_items if _matches_isbn(it.get("volumeInfo") or {}, isbn_clean)
                ] or raw_items[:1]
        elif title:
            resp = await client.get(
                "https://www.googleapis.com/books/v1/volumes",
                params={**params_base, "q": title.strip()},
            )
            resp.raise_for_status()
            items = resp.json().get("items") or []

    if not items:
        return {
            "configured": True,
            "available": False,
            "message": "No live Google Books preview found for this title.",
        }

    vol = items[0].get("volumeInfo") or {}
    access = items[0].get("accessInfo") or {}
    return {
        "configured": True,
        "available": True,
        "title": vol.get("title"),
        "subtitle": vol.get("subtitle"),
        "authors": vol.get("authors") or [],
        "publisher": vol.get("publisher"),
        "published_date": vol.get("publishedDate"),
        "page_count": vol.get("pageCount"),
        "categories": vol.get("categories") or [],
        "description": vol.get("description") or "No description provided by Google Books.",
        "preview_link": vol.get("previewLink"),
        "info_link": vol.get("infoLink"),
        "viewability": access.get("viewability"),
        "web_reader_link": access.get("webReaderLink"),
    }


async def search_google_books_web(query: str, limit: int = 6) -> list[dict[str, Any]]:
    """Live web search via Google Books API v1 (returns [] gracefully if key is missing/restricted)."""
    q = query.strip()
    if not q or not settings.google_books_api_key:
        return []

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            "https://www.googleapis.com/books/v1/volumes",
            params={
                "q": q,
                "key": settings.google_books_api_key,
                "maxResults": str(min(max(limit, 1), 10)),
            },
        )
        if resp.status_code >= 400:
            return []
        raw_items = resp.json().get("items") or []

    results: list[dict[str, Any]] = []
    for item in raw_items:
        vol = item.get("volumeInfo") or {}
        title = (vol.get("title") or "").strip()
        if not title:
            continue
        authors = vol.get("authors") or ["Unknown Author"]
        isbn_13 = None
        for ident in vol.get("industryIdentifiers") or []:
            if ident.get("type") == "ISBN_13":
                isbn_13 = str(ident.get("identifier"))[:13]
                break
        image_links = vol.get("imageLinks") or {}
        cover = image_links.get("thumbnail") or image_links.get("smallThumbnail")
        if cover and cover.startswith("http://"):
            cover = "https://" + cover[len("http://"):]

        pub_year = None
        pub_date = str(vol.get("publishedDate") or "")
        if len(pub_date) >= 4 and pub_date[:4].isdigit():
            pub_year = int(pub_date[:4])

        results.append(
            {
                "external_key": item.get("id"),
                "title": title[:255],
                "authors": [str(a)[:150] for a in authors[:5]],
                "authors_text": ", ".join(str(a) for a in authors[:4]),
                "pub_year": pub_year,
                "publisher_name": str(vol.get("publisher") or "Google Books")[:150],
                "isbn_13": isbn_13,
                "cover_url": cover,
                "source_provider": "google_books",
                "open_library_url": vol.get("previewLink") or vol.get("infoLink"),
            }
        )
    return results
