"""OpenAlex API client following 2026 rules.

Rules implemented:
- Uses api_key (via Bearer header) when OPENALEX_API_KEY is configured; keyless fallback gets $0.10/day.
- Does NOT pass deprecated mailto= (retired Feb 2026).
- Leaves corpus at default (avoids corpus=all noise) and skips rerank=true ($2/1k calls).
- Reconstructs abstract_inverted_index into readable plain text.
- Prioritizes best_oa_location.pdf_url -> best_oa_location.landing_page_url -> open_access.oa_url.
"""

from __future__ import annotations

from typing import Any

import httpx

from ..config import settings


def reconstruct_abstract(inverted_index: dict[str, list[int]] | None) -> str:
    """Reconstruct plain-text abstract from OpenAlex abstract_inverted_index."""
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    max_pos = -1
    for positions in inverted_index.values():
        if isinstance(positions, list):
            for pos in positions:
                if isinstance(pos, int) and pos > max_pos:
                    max_pos = pos
    if max_pos < 0:
        return ""
    words = [""] * (max_pos + 1)
    for word, positions in inverted_index.items():
        if isinstance(positions, list):
            for pos in positions:
                if isinstance(pos, int) and 0 <= pos <= max_pos:
                    words[pos] = word
    return " ".join(w for w in words if w).strip()


async def search_openalex(query: str, limit: int = 6) -> list[dict[str, Any]]:
    q = query.strip()
    if not q:
        return []

    headers: dict[str, str] = {"User-Agent": settings.open_library_user_agent}
    if settings.openalex_api_key:
        headers["Authorization"] = f"Bearer {settings.openalex_api_key}"

    params = {
        "search": q,
        "filter": "is_oa:true",
        "per-page": str(min(max(limit, 1), 25)),
        "select": "id,title,publication_year,authorships,open_access,best_oa_location,abstract_inverted_index,primary_location",
    }

    async with httpx.AsyncClient(timeout=12.0, headers=headers) as client:
        resp = await client.get("https://api.openalex.org/works", params=params)
        resp.raise_for_status()
        data = resp.json()

    items: list[dict[str, Any]] = []
    for work in data.get("results", []):
        work_id = work.get("id")
        title = (work.get("title") or "").strip()
        if not work_id or not title:
            continue

        authorships = work.get("authorships") or []
        author_names = [
            a.get("author", {}).get("display_name")
            for a in authorships
            if isinstance(a, dict) and a.get("author", {}).get("display_name")
        ]
        authors_summary = ", ".join(author_names[:4]) if author_names else "OpenAlex Author"

        best_oa = work.get("best_oa_location") or {}
        oa_obj = work.get("open_access") or {}
        primary = work.get("primary_location") or {}

        pdf_url = best_oa.get("pdf_url")
        access_url = (
            pdf_url
            or best_oa.get("landing_page_url")
            or oa_obj.get("oa_url")
            or primary.get("landing_page_url")
            or work_id
        )

        abstract = reconstruct_abstract(work.get("abstract_inverted_index"))
        items.append(
            {
                "external_id": f"openalex:{work_id.rstrip('/').split('/')[-1]}",
                "source_type": "openalex",
                "title": title,
                "authors_summary": authors_summary,
                "pub_year": work.get("publication_year"),
                "access_url": access_url,
                "pdf_or_epub_url": pdf_url,
                "abstract_text": abstract or "Open-access scholarly resource indexed via OpenAlex.",
                "programme_id": None,
            }
        )
    return items


async def check_openalex_rate_limit() -> dict[str, Any]:
    """Free OpenAlex endpoint to inspect remaining daily credit budget."""
    if not settings.openalex_api_key:
        return {
            "configured": False,
            "mode": "keyless",
            "note": "No OPENALEX_API_KEY configured (keyless gets $0.10/day at 10 req/s; free key gives $1/day at 30 req/s).",
        }

    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.get(
            "https://api.openalex.org/rate-limit",
            params={"api_key": settings.openalex_api_key},
        )
        if resp.status_code >= 400:
            return {"configured": True, "error": f"HTTP {resp.status_code}: {resp.text[:200]}"}
        return {"configured": True, "mode": "authenticated", "rate_limit": resp.json()}
