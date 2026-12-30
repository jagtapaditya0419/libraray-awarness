"""DOAB (Directory of Open Access Books / OAPEN) REST client.

Follows the August 2026 v1.0 DSpace REST guide:
- Requests JSON via Accept: application/json.
- Appends &expand=metadata,bitstreams so metadata and PDF/EPUB files are returned.
- Falls back to canonical https://directory.doabooks.org/handle/... URL when bitstreams is empty.
"""

from __future__ import annotations

import re
from typing import Any

import httpx

from ..config import settings


def _meta_values(metadata: list[dict[str, Any]], key: str) -> list[str]:
    return [
        str(entry["value"]).strip()
        for entry in metadata
        if entry.get("key") == key and entry.get("value")
    ]


def _extract_year(values: list[str]) -> int | None:
    for val in values:
        match = re.search(r"(19|20)\d{2}", val)
        if match:
            return int(match.group(0))
    return None


async def search_doab(query: str, limit: int = 6) -> list[dict[str, Any]]:
    q = query.strip()
    if not q:
        return []

    headers = {
        "Accept": "application/json",
        "User-Agent": settings.open_library_user_agent,
    }
    params = {
        "query": q,
        "expand": "metadata,bitstreams",
        "limit": str(min(max(limit, 1), 15)),
    }

    async with httpx.AsyncClient(timeout=12.0, headers=headers) as client:
        resp = await client.get("https://directory.doabooks.org/rest/search", params=params)
        resp.raise_for_status()
        payload = resp.json()

    items: list[dict[str, Any]] = []
    if not isinstance(payload, list):
        return items

    for record in payload[:limit]:
        metadata = record.get("metadata") or []
        bitstreams = record.get("bitstreams") or []
        handle = record.get("handle")
        item_uuid = record.get("uuid") or handle

        titles = _meta_values(metadata, "dc.title")
        title = titles[0] if titles else (record.get("name") or "").strip()
        if not title or not item_uuid:
            continue

        authors = _meta_values(metadata, "dc.contributor.author") or _meta_values(metadata, "dc.contributor.editor")
        abstracts = _meta_values(metadata, "dc.description.abstract")
        issued = _meta_values(metadata, "dc.date.issued")

        canonical_url = (
            f"https://directory.doabooks.org/handle/{handle}"
            if handle
            else f"https://directory.doabooks.org/rest/items/{item_uuid}"
        )

        pdf_or_epub_url: str | None = None
        for bs in bitstreams:
            mime = (bs.get("mimeType") or "").lower()
            retrieve = bs.get("retrieveLink")
            if retrieve and ("pdf" in mime or "epub" in mime):
                pdf_or_epub_url = (
                    retrieve if retrieve.startswith("http") else f"https://directory.doabooks.org{retrieve}"
                )
                break

        items.append(
            {
                "external_id": f"doab:{handle or item_uuid}",
                "source_type": "doab",
                "title": title,
                "authors_summary": ", ".join(authors[:4]) if authors else "DOAB Open Textbook",
                "pub_year": _extract_year(issued),
                "access_url": canonical_url,
                "pdf_or_epub_url": pdf_or_epub_url,
                "abstract_text": abstracts[0][:900] if abstracts else "Peer-reviewed open-access textbook on DOAB.",
                "programme_id": None,
            }
        )
    return items
