"""Open Library API client obeying 2026 integration rules with smart multi-field search.

Rules implemented:
- Descriptive User-Agent header (qualifies for 3 req/s vs 1 req/s).
- Strict fields= whitelist on /search.json to prevent massive edition ISBN bloat.
- Cover URLs always built from numeric Cover ID (/b/id/...) or OLID (/b/olid/...),
  never /b/isbn/... (which is capped at 100 req / 5 min / IP).
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

import httpx

from ..config import settings
from .query_parser import ParsedBookQuery, parse_book_query

SEARCH_FIELDS = (
    "key,title,author_name,first_publish_year,publish_year,"
    "cover_i,cover_edition_key,isbn,publisher,subject"
)


def _build_cover_url(cover_i: Any = None, cover_olid: str | None = None) -> str | None:
    if cover_i:
        return f"https://covers.openlibrary.org/b/id/{cover_i}-M.jpg"
    if cover_olid:
        return f"https://covers.openlibrary.org/b/olid/{cover_olid}-M.jpg"
    return None


def _pick_isbn13(isbns: list[str] | None) -> str | None:
    if not isbns:
        return None
    for raw in isbns:
        cleaned = re.sub(r"[^0-9Xx]", "", raw)
        if len(cleaned) == 13 and cleaned.isdigit():
            return cleaned
    for raw in isbns:
        cleaned = re.sub(r"[^0-9Xx]", "", raw)
        if len(cleaned) in {10, 13}:
            return cleaned[:13]
    return None


def _normalize_doc(doc: dict[str, Any]) -> dict[str, Any] | None:
    title = (doc.get("title") or "").strip()
    if not title:
        return None
    authors = doc.get("author_name") or ["Unknown Author"]
    publishers = doc.get("publisher") or []
    subjects = doc.get("subject") or []
    cover_url = _build_cover_url(doc.get("cover_i"), doc.get("cover_edition_key"))
    isbn_13 = _pick_isbn13(doc.get("isbn"))
    pub_year = doc.get("first_publish_year")
    publish_years = doc.get("publish_year") or []
    if not pub_year and publish_years:
        pub_year = publish_years[0]

    return {
        "external_key": doc.get("key"),
        "title": title[:255],
        "authors": [str(a)[:150] for a in authors[:5]],
        "authors_text": ", ".join(str(a) for a in authors[:4]),
        "pub_year": pub_year,
        "publish_years": publish_years[:10],
        "publisher_name": str(publishers[0])[:150] if publishers else "Open Library",
        "publishers_all": " ".join(str(p) for p in publishers[:5]),
        "subjects_text": ", ".join(str(s) for s in subjects[:4]),
        "isbn_13": isbn_13,
        "cover_url": cover_url,
        "source_provider": "openlibrary",
        "open_library_url": f"https://openlibrary.org{doc.get('key')}" if doc.get("key") else None,
    }


def _score_result(item: dict[str, Any], parsed: ParsedBookQuery) -> int:
    score = 0
    title_l = (item.get("title") or "").lower()
    haystack = " ".join(
        [
            title_l,
            item.get("authors_text") or "",
            item.get("publishers_all") or item.get("publisher_name") or "",
            item.get("subjects_text") or "",
            str(item.get("pub_year") or ""),
            item.get("isbn_13") or "",
        ]
    ).lower()

    for tok in parsed.expanded_tokens:
        if tok in haystack:
            score += 3
        if tok in title_l:
            score += 3
        if tok in (item.get("authors_text") or "").lower():
            score += 2

    if parsed.class_label and parsed.class_label.lower() in title_l:
        score += 6
    if "textbook" in title_l or "ncert" in haystack or "school" in haystack:
        score += 4

    # Deprioritize irrelevant legal/police manuals unless user searched for them
    raw_l = parsed.raw.lower()
    if any(noise in title_l for noise in ("police manual", "laws, etc", "penal code", "gazette")) and not any(
        w in raw_l for w in ("law", "police", "legal", "code")
    ):
        score -= 15

    if parsed.year:
        years = set(item.get("publish_years") or [])
        if item.get("pub_year"):
            years.add(item["pub_year"])
        if parsed.year in years:
            score += 8

    if parsed.isbn and item.get("isbn_13") == parsed.isbn:
        score += 20
    if item.get("cover_url"):
        score += 1
    return score


async def _fetch_ol(client: httpx.AsyncClient, params: dict[str, str]) -> list[dict[str, Any]]:
    resp = await client.get("https://openlibrary.org/search.json", params=params)
    resp.raise_for_status()
    return resp.json().get("docs", [])


async def search_open_library(query: str, limit: int = 10) -> list[dict[str, Any]]:
    parsed = parse_book_query(query)
    if not parsed.raw:
        return []

    headers = {"User-Agent": settings.open_library_user_agent}
    base_params = {"fields": SEARCH_FIELDS, "limit": str(min(max(limit, 1), 15))}
    queries_to_run: list[dict[str, str]] = []

    if parsed.isbn:
        queries_to_run.append({**base_params, "isbn": parsed.isbn})
        queries_to_run.append({**base_params, "q": parsed.isbn})
    else:
        if parsed.title_hint or parsed.author_hint or parsed.publisher_hint:
            fielded = dict(base_params)
            if parsed.title_hint:
                fielded["title"] = parsed.title_hint
            if parsed.author_hint:
                fielded["author"] = parsed.author_hint
            if parsed.publisher_hint:
                fielded["publisher"] = parsed.publisher_hint
            if parsed.clean_keywords:
                fielded["q"] = parsed.clean_keywords
            queries_to_run.append(fielded)

        main_q = parsed.web_query or parsed.clean_keywords or parsed.raw
        queries_to_run.append({**base_params, "q": main_q})

        # For 1-3 word queries (e.g., "Elmasri" or "NCERT"), also search author & publisher facets
        if len(parsed.subject_tokens) <= 3 and not parsed.author_hint and not parsed.publisher_hint and not parsed.programme_code:
            queries_to_run.append({**base_params, "author": main_q, "limit": "5"})
            queries_to_run.append({**base_params, "publisher": main_q, "limit": "5"})

    docs: list[dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=12.0, headers=headers) as client:
        batches = await asyncio.gather(
            *(_fetch_ol(client, p) for p in queries_to_run),
            return_exceptions=True,
        )
        for batch in batches:
            if isinstance(batch, list):
                docs.extend(batch)

    seen: set[str] = set()
    normalized: list[dict[str, Any]] = []
    for doc in docs:
        item = _normalize_doc(doc)
        if not item:
            continue
        dedupe_key = item.get("external_key") or f"{item['title'].lower()}::{item['authors_text'].lower()}"
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        normalized.append(item)

    normalized.sort(key=lambda it: _score_result(it, parsed), reverse=True)
    for item in normalized:
        item.pop("publish_years", None)
        item.pop("publishers_all", None)
    return normalized[:limit]
