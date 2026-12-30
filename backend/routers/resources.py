"""Live web-first Open-Access E-Library router (OpenAlex, DOAB, Gutendex, NDLI/SWAYAM/DIKSHA)."""

from __future__ import annotations

import asyncio
from urllib.parse import quote_plus

from fastapi import APIRouter, HTTPException, Query

from ..db import db
from ..services.doab import search_doab
from ..services.gutendex import fetch_safe_reader_text, search_gutendex
from ..services.openalex import check_openalex_rate_limit, search_openalex

router = APIRouter(prefix="/api/resources", tags=["resources"])


def _build_indian_portal_links(query: str) -> list[dict]:
    q_clean = query.strip() or "NCERT Science"
    encoded = quote_plus(q_clean)
    return [
        {
            "portal": "KTBS (Karnataka Textbook Society)",
            "description": "Free Class 1-10 Karnataka State Board textbooks (Kannada, English, Urdu & more)",
            "url": "https://ktbs.kar.nic.in/",
            "badge": "Karnataka Board",
        },
        {
            "portal": "DIKSHA Karnataka (DSERT)",
            "description": "QR-linked Karnataka State Board video lessons & textbooks",
            "url": "https://diksha.gov.in/ka/",
            "badge": "KA School Hub",
        },
        {
            "portal": "SWAYAM / NPTEL",
            "description": f"Search free IIT/NCERT MOOCs for '{q_clean}'",
            "url": f"https://swayam.gov.in/explorer?searchText={encoded}",
            "badge": "MOOCs",
        },
        {
            "portal": "NDLI (National Digital Library of India)",
            "description": "Open India's 5.5 Lakh+ national digital repository",
            "url": "https://ndl.iitkgp.ac.in/ch_search",
            "badge": "National Library",
        },
        {
            "portal": "DIKSHA (NCERT QR Textbooks)",
            "description": "Free Class 1-12 school textbooks, videos & quizzes",
            "url": "https://diksha.gov.in/explore",
            "badge": "School Hub",
        },
        {
            "portal": "NCERT ePathshala",
            "description": "Download chapter-wise NCERT textbooks in PDF/ePub",
            "url": "https://epathshala.nic.in/",
            "badge": "NCERT PDFs",
        },
    ]


@router.get("/search")
async def search_resources(
    q: str = Query(default="", max_length=150),
    source: str = Query(default="", max_length=24),
    programme: str = Query(default="", max_length=16),
    refresh: bool = Query(default=False),
) -> dict:
    source_clean = source.strip().lower()
    q_clean = q.strip()
    indian_only_sources = {"nptel", "ndli", "diksha", "ncert", "swayam"}

    # When browsing with no query (or filtering Indian-only portals), show curated DB starter links.
    if not q_clean or source_clean in indian_only_sources:
        try:
            starter_items = db.search_digital_resources(
                q=q_clean, source_type=source_clean, programme_code=programme
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

        return {
            "query": q_clean,
            "source_filter": source_clean,
            "cache_hit_count": len(starter_items),
            "external_status": {},
            "indian_portal_links": _build_indian_portal_links(q_clean),
            "items": starter_items,
        }

    # For any non-empty search query, search live across OpenAlex, DOAB, and Gutendex.
    external_status: dict[str, str] = {}
    tasks: list[tuple[str, asyncio.Future]] = []
    if source_clean in {"", "openalex"}:
        tasks.append(("openalex", asyncio.ensure_future(search_openalex(q_clean, limit=6))))
    if source_clean in {"", "doab"}:
        tasks.append(("doab", asyncio.ensure_future(search_doab(q_clean, limit=6))))
    if source_clean in {"", "gutendex"}:
        tasks.append(("gutendex", asyncio.ensure_future(search_gutendex(q_clean, limit=6))))

    live_items: list[dict] = []
    if tasks:
        results = await asyncio.gather(*(t[1] for t in tasks), return_exceptions=True)
        for (provider_name, _), res in zip(tasks, results):
            if isinstance(res, Exception):
                external_status[provider_name] = f"error: {res}"
            else:
                external_status[provider_name] = f"fetched {len(res)} live results"
                live_items.extend(res)

    return {
        "query": q_clean,
        "source_filter": source_clean,
        "cache_hit_count": len(live_items),
        "external_status": external_status,
        "indian_portal_links": _build_indian_portal_links(q_clean),
        "items": live_items,
    }


@router.get("/reader-proxy")
async def reader_proxy(url: str = Query(..., min_length=12, max_length=500)) -> dict:
    try:
        return await fetch_safe_reader_text(url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not load reader content: {exc}") from exc


@router.get("/openalex-budget")
async def openalex_budget() -> dict:
    try:
        return await check_openalex_rate_limit()
    except Exception as exc:
        return {"configured": False, "error": str(exc)}
