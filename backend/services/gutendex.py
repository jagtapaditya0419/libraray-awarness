"""Gutendex (Project Gutenberg JSON API) client and safe CORS reader proxy helper."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

import httpx

from ..config import settings


def _is_allowed_reader_host(hostname: str | None) -> bool:
    host = (hostname or "").lower()
    return (
        host == "gutenberg.org"
        or host.endswith(".gutenberg.org")
        or host in {"gutendex.com", "www.gutendex.com"}
    )


def _pick_best_format(formats: dict[str, str], prefixes: list[str]) -> str | None:
    for prefix in prefixes:
        for mime, url in formats.items():
            if mime.lower().startswith(prefix) and url and not url.endswith(".zip"):
                return url
    for prefix in prefixes:
        for mime, url in formats.items():
            if mime.lower().startswith(prefix) and url:
                return url
    return None


async def search_gutendex(query: str, limit: int = 6) -> list[dict[str, Any]]:
    q = query.strip()
    if not q:
        return []

    headers = {"User-Agent": settings.open_library_user_agent}
    async with httpx.AsyncClient(timeout=12.0, headers=headers, follow_redirects=True) as client:
        resp = await client.get("https://gutendex.com/books", params={"search": q})
        resp.raise_for_status()
        data = resp.json()

    items: list[dict[str, Any]] = []
    for book in (data.get("results") or [])[:limit]:
        book_id = book.get("id")
        title = (book.get("title") or "").strip()
        if not book_id or not title:
            continue

        authors = [a.get("name") for a in (book.get("authors") or []) if a.get("name")]
        formats = book.get("formats") or {}
        html_url = _pick_best_format(formats, ["text/html"])
        text_url = _pick_best_format(formats, ["text/plain; charset=utf-8", "text/plain"])
        epub_url = _pick_best_format(formats, ["application/epub+zip"])

        subjects = book.get("subjects") or []
        summary_text = "; ".join(subjects[:3]) if subjects else "Public-domain ebook from Project Gutenberg."

        items.append(
            {
                "external_id": f"gutendex-{book_id}",
                "source_type": "gutendex",
                "title": title,
                "authors_summary": ", ".join(authors[:4]) if authors else "Classic Author",
                "pub_year": None,
                "access_url": html_url or f"https://www.gutenberg.org/ebooks/{book_id}",
                "pdf_or_epub_url": text_url or epub_url,
                "abstract_text": summary_text,
                "programme_id": None,
            }
        )
    return items


async def fetch_safe_reader_text(target_url: str, max_chars: int = 65000) -> dict[str, Any]:
    """Server-side reader proxy strictly allowlisted to Project Gutenberg / Gutendex."""
    parsed = urlparse(target_url)
    if parsed.scheme not in {"http", "https"} or not _is_allowed_reader_host(parsed.hostname):
        raise ValueError("Reader proxy only allows verified Project Gutenberg / Gutendex URLs.")

    headers = {"User-Agent": settings.open_library_user_agent}
    async with httpx.AsyncClient(timeout=15.0, headers=headers, follow_redirects=True) as client:
        resp = await client.get(target_url)
        resp.raise_for_status()
        if not _is_allowed_reader_host(urlparse(str(resp.url)).hostname):
            raise ValueError("Redirect target is outside allowed public-domain hosts.")
        content_type = resp.headers.get("content-type", "text/plain")
        text = resp.text[:max_chars]
        return {
            "url": str(resp.url),
            "content_type": content_type,
            "truncated": len(resp.text) > max_chars,
            "content": text,
        }
