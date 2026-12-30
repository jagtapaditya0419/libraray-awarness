"""Unified relational repository supporting Supabase PostgreSQL, Supabase REST, and SQLite demo fallback."""

from __future__ import annotations

import re
import sqlite3
import uuid
from contextlib import contextmanager
from typing import Any, Iterator

import httpx

from .config import DATA_DIR, SQL_DIR, settings
from .models import (
    CreateAwarenessRequest,
    CreateBookCopyRequest,
    CreateStudentRequest,
    ImportCatalogBookRequest,
)


def _sanitize_postgrest_term(term: str) -> str:
    """Strip characters that alter PostgREST filter syntax."""
    return re.sub(r"[,()*]", " ", term).strip()


def _make_slug(text: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return f"{base[:75]}-{uuid.uuid4().hex[:6]}" if base else f"notice-{uuid.uuid4().hex[:8]}"


class LibraryDB:
    """Database facade handling PostgreSQL (Supabase), Supabase REST, or SQLite demo mode."""

    def __init__(self) -> None:
        self.mode = settings.db_mode
        self._schema_ready = False
        self._init_error: str | None = None
        self.sqlite_path = DATA_DIR / "demo_library.db"
        self._http_client = httpx.Client(timeout=15.0)

    def initialize(self) -> None:
        """Verify connection and ensure schema & seed records exist where permitted."""
        self.mode = settings.db_mode
        self._init_error = None

        if self.mode == "postgres":
            try:
                import psycopg

                with psycopg.connect(settings.database_url) as conn:
                    with conn.cursor() as cur:
                        cur.execute("SELECT to_regclass('public.books');")
                        exists = cur.fetchone()[0] is not None
                        if not exists:
                            schema_sql = (SQL_DIR / "schema_supabase.sql").read_text(encoding="utf-8")
                            seed_sql = (SQL_DIR / "seed_supabase.sql").read_text(encoding="utf-8")
                            cur.execute(schema_sql)
                            cur.execute(seed_sql)
                        conn.commit()
                self._schema_ready = True
            except Exception as exc:
                self._schema_ready = False
                self._init_error = str(exc)

        elif self.mode == "supabase_rest":
            try:
                resp = self._rest_request("GET", "/programmes", params={"select": "programme_id", "limit": "1"})
                self._schema_ready = resp.status_code == 200
                if not self._schema_ready:
                    self._init_error = (
                        "Supabase connected, but tables are not initialized yet. "
                        "Run sql/schema_supabase.sql and sql/seed_supabase.sql in Supabase SQL Editor."
                    )
            except Exception as exc:
                self._schema_ready = False
                self._init_error = str(exc)

        elif self.mode == "sqlite_demo":
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            with self._sqlite_conn() as conn:
                schema_sql = (SQL_DIR / "schema_sqlite.sql").read_text(encoding="utf-8")
                conn.executescript(schema_sql)
                count = conn.execute("SELECT COUNT(*) FROM programmes").fetchone()[0]
                if count == 0:
                    seed_sql = (SQL_DIR / "seed_sqlite.sql").read_text(encoding="utf-8")
                    conn.executescript(seed_sql)
            self._schema_ready = True

        else:
            self._schema_ready = False
            self._init_error = "No database configured. Provide DATABASE_URL or SUPABASE_URL + SUPABASE_KEY in .env."

    def health_info(self) -> dict[str, Any]:
        if not self._schema_ready:
            self.initialize()
        mode_labels = {
            "postgres": "Supabase PostgreSQL (Direct SQL)",
            "supabase_rest": "Supabase REST API (PostgREST)",
            "sqlite_demo": "Local SQLite Demo (Configure Supabase in .env)",
            "unconfigured": "Unconfigured",
        }
        return {
            "status": "ok" if self._schema_ready else "degraded",
            "db_mode": self.mode,
            "db_label": mode_labels.get(self.mode, self.mode),
            "schema_ready": self._schema_ready,
            "init_error": self._init_error,
            "openalex_key_configured": bool(settings.openalex_api_key),
            "google_books_key_configured": bool(settings.google_books_api_key),
        }

    # ------------------------------------------------------------------
    # Low-level connection helpers
    # ------------------------------------------------------------------
    @contextmanager
    def _pg_conn(self) -> Iterator[Any]:
        import psycopg
        from psycopg.rows import dict_row

        with psycopg.connect(settings.database_url, row_factory=dict_row) as conn:
            yield conn

    @contextmanager
    def _sqlite_conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.sqlite_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _rest_headers(self, prefer: str | None = None) -> dict[str, str]:
        headers = {
            "apikey": settings.supabase_key,
            "Content-Type": "application/json",
            "User-Agent": "VidyaSetuBackend/1.0",
        }
        # Legacy Supabase JWT keys require Authorization: Bearer; modern sb_secret_/sb_publishable_ keys must NOT be sent as Bearer tokens.
        if settings.supabase_key.startswith("eyJ"):
            headers["Authorization"] = f"Bearer {settings.supabase_key}"
        if prefer:
            headers["Prefer"] = prefer
        return headers

    def _rest_request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        json_body: Any = None,
        prefer: str | None = None,
    ) -> httpx.Response:
        url = f"{settings.supabase_url}/rest/v1{path}"
        last_exc: Exception | None = None
        for attempt in range(2):
            try:
                return self._http_client.request(
                    method,
                    url,
                    params=params,
                    json=json_body,
                    headers=self._rest_headers(prefer),
                )
            except (httpx.ConnectError, httpx.TimeoutException) as exc:
                last_exc = exc
        raise ConnectionError(
            f"Cannot reach Supabase ({settings.supabase_url}) — check your internet/DNS connection. ({last_exc})"
        ) from last_exc

    def _rest_json(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        json_body: Any = None,
        prefer: str | None = None,
    ) -> Any:
        resp = self._rest_request(method, path, params=params, json_body=json_body, prefer=prefer)
        if resp.status_code >= 400:
            try:
                err_data = resp.json()
                detail = err_data.get("message") or err_data.get("hint") or resp.text
            except Exception:
                detail = resp.text
            raise ValueError(f"Supabase error ({resp.status_code}): {detail}")
        if not resp.text:
            return None
        return resp.json()

    def _query_all(self, pg_sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        if self.mode == "postgres":
            with self._pg_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(pg_sql, params)
                    return [dict(r) for r in cur.fetchall()]
        if self.mode == "sqlite_demo":
            sqlite_sql = pg_sql.replace("%s", "?")
            with self._sqlite_conn() as conn:
                rows = conn.execute(sqlite_sql, params).fetchall()
                return [dict(r) for r in rows]
        raise RuntimeError("Direct SQL queried in non-SQL mode")

    def _query_one(self, pg_sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        rows = self._query_all(pg_sql, params)
        return rows[0] if rows else None

    # ------------------------------------------------------------------
    # Programmes
    # ------------------------------------------------------------------
    def list_programmes(self) -> list[dict[str, Any]]:
        if self.mode == "supabase_rest":
            return self._rest_json("GET", "/programmes", params={"select": "*", "order": "code.asc"})
        return self._query_all("SELECT programme_id, code, programme_name FROM programmes ORDER BY code ASC")

    def _get_programme_id(self, code: str) -> int:
        code_clean = code.strip().upper()
        if self.mode == "supabase_rest":
            rows = self._rest_json(
                "GET",
                "/programmes",
                params={"select": "programme_id", "code": f"eq.{code_clean}", "limit": "1"},
            )
            if not rows:
                raise LookupError(f"Programme code '{code_clean}' not found")
            return int(rows[0]["programme_id"])

        row = self._query_one("SELECT programme_id FROM programmes WHERE code = %s", (code_clean,))
        if not row:
            raise LookupError(f"Programme code '{code_clean}' not found")
        return int(row["programme_id"])

    # ------------------------------------------------------------------
    # Books & Main Library Copies
    # ------------------------------------------------------------------
    def search_available_books(self, q: str = "", programme_code: str = "") -> list[dict[str, Any]]:
        from .services.query_parser import SYNONYMS, fuzzy_word_match, parse_book_query

        q_clean = q.strip()
        prog_clean = programme_code.strip().upper()
        parsed = parse_book_query(q_clean)
        effective_prog = prog_clean or (parsed.programme_code or "")

        if self.mode == "supabase_rest":
            params: dict[str, str] = {"select": "*", "order": "title.asc", "limit": "120"}
            if prog_clean:
                params["branch_code"] = f"eq.{prog_clean}"
            rows = self._rest_json("GET", "/v_available_books", params=params)
        else:
            clauses = ["1=1"]
            params_list: list[Any] = []
            if prog_clean:
                clauses.append("branch_code = %s")
                params_list.append(prog_clean)
            rows = self._query_all(
                f"SELECT * FROM v_available_books WHERE {' AND '.join(clauses)} ORDER BY title ASC LIMIT 120",
                tuple(params_list),
            )

        if not q_clean:
            return rows[:50]

        # Multi-field smart ranking across title, authors, publisher, year, class/branch, ISBN, QR token
        matched: list[tuple[int, dict[str, Any]]] = []
        for row in rows:
            title_l = str(row.get("title") or "").lower()
            authors_l = str(row.get("authors") or "").lower()
            pub_l = str(row.get("publisher_name") or "").lower()
            branch_l = str(row.get("branch_code") or "").lower()
            prog_name_l = str(row.get("programme_name") or "").lower()
            qr_l = str(row.get("qr_code_token") or "").lower()
            isbn_l = str(row.get("isbn_13") or "").lower()
            year_str = str(row.get("pub_year") or "")

            # Exclude isbn_13 from arbitrary text token matching so "8" never matches "9788174506368"
            searchable_text = f"{title_l} {authors_l} {pub_l} {branch_l} {prog_name_l} {qr_l} {year_str}"
            words = re.findall(r"[a-z0-9]+", searchable_text)

            if parsed.isbn and parsed.isbn == isbn_l:
                matched.append((200, row))
                continue

            if q_clean.lower() == qr_l:
                matched.append((200, row))
                continue

            score = 0
            if effective_prog and branch_l.upper() == effective_prog:
                score += 50
            if parsed.year and year_str == str(parsed.year):
                score += 30
            if parsed.author_hint and parsed.author_hint.lower() in authors_l:
                score += 45
            if parsed.publisher_hint and parsed.publisher_hint.lower() in pub_l:
                score += 40
            if parsed.title_hint and parsed.title_hint.lower() in title_l:
                score += 45

            subject_hits = 0
            for tok in parsed.subject_tokens:
                candidates = [tok] + SYNONYMS.get(tok, [])
                if any(c in title_l for c in candidates):
                    score += 25
                    subject_hits += 1
                elif any(c in authors_l or c in pub_l or c in qr_l for c in candidates):
                    score += 20
                    subject_hits += 1
                elif any(fuzzy_word_match(c, words) for c in candidates):
                    score += 12
                    subject_hits += 1

            # Require subject tokens to match if user entered subject words alongside a class (e.g. "Class 10 Maths")
            if parsed.subject_tokens:
                if subject_hits > 0:
                    matched.append((score, row))
            elif score >= 30:
                matched.append((score, row))

        matched.sort(key=lambda pair: pair[0], reverse=True)
        return [pair[1] for pair in matched[:50]]

    def search_catalog_books(self, q: str = "") -> list[dict[str, Any]]:
        q_clean = q.strip()
        if self.mode == "supabase_rest":
            params: dict[str, str] = {"select": "*", "order": "cached_at.desc", "limit": "40"}
            if q_clean:
                term = _sanitize_postgrest_term(q_clean)
                if term:
                    params["or"] = f"(title.ilike.*{term}*,authors.ilike.*{term}*,isbn_13.ilike.*{term}*)"
            return self._rest_json("GET", "/v_catalog_books", params=params)

        if q_clean:
            like = f"%{q_clean.lower()}%"
            return self._query_all(
                """
                SELECT * FROM v_catalog_books
                WHERE LOWER(title) LIKE %s OR LOWER(authors) LIKE %s OR LOWER(COALESCE(isbn_13, '')) LIKE %s
                ORDER BY cached_at DESC
                LIMIT 40
                """,
                (like, like, like),
            )
        return self._query_all("SELECT * FROM v_catalog_books ORDER BY cached_at DESC LIMIT 40")

    def get_book_detail(self, book_id: int) -> dict[str, Any] | None:
        if self.mode == "supabase_rest":
            rows = self._rest_json("GET", "/v_catalog_books", params={"book_id": f"eq.{book_id}", "limit": "1"})
            if not rows:
                return None
            book = rows[0]
            copies = self._rest_json("GET", "/v_available_books", params={"book_id": f"eq.{book_id}"})
            book["copies"] = copies
            return book

        book = self._query_one("SELECT * FROM v_catalog_books WHERE book_id = %s", (book_id,))
        if not book:
            return None
        book["copies"] = self._query_all("SELECT * FROM v_available_books WHERE book_id = %s", (book_id,))
        return book

    def _ensure_publisher_pg_or_sqlite(self, conn: Any, name: str, country: str | None = "India") -> int:
        pub_name = (name or "Open Library").strip()[:150]
        if self.mode == "postgres":
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO publishers (name, country) VALUES (%s, %s) ON CONFLICT (name) DO NOTHING",
                    (pub_name, country),
                )
                cur.execute("SELECT publisher_id FROM publishers WHERE name = %s", (pub_name,))
                return int(cur.fetchone()["publisher_id"])
        conn.execute("INSERT OR IGNORE INTO publishers (name, country) VALUES (?, ?)", (pub_name, country))
        row = conn.execute("SELECT publisher_id FROM publishers WHERE name = ?", (pub_name,)).fetchone()
        return int(row["publisher_id"])

    def _ensure_publisher_rest(self, name: str, country: str | None = "India") -> int:
        pub_name = (name or "Open Library").strip()[:150]
        existing = self._rest_json("GET", "/publishers", params={"name": f"eq.{pub_name}", "limit": "1"})
        if existing:
            return int(existing[0]["publisher_id"])
        created = self._rest_json(
            "POST",
            "/publishers",
            json_body={"name": pub_name, "country": country},
            prefer="return=representation",
        )
        return int(created[0]["publisher_id"])

    def upsert_catalog_book(self, payload: ImportCatalogBookRequest) -> dict[str, Any]:
        isbn = re.sub(r"[^0-9Xx]", "", payload.isbn_13 or "")[:13] or None
        authors = [a.strip()[:150] for a in payload.authors if a and a.strip()] or ["Unknown Author"]
        title = payload.title.strip()[:255]
        pub_year = payload.pub_year if (payload.pub_year and 1450 <= payload.pub_year <= 2100) else None
        prog_id = self._get_programme_id(payload.programme_code) if (payload.add_physical_copies > 0 and payload.programme_code) else None

        if self.mode == "supabase_rest":
            pub_id = self._ensure_publisher_rest(payload.publisher_name or "Open Library", None)
            existing: list[dict[str, Any]] = []
            if isbn:
                existing = self._rest_json("GET", "/books", params={"isbn_13": f"eq.{isbn}", "limit": "1"})
            if not existing:
                existing = self._rest_json("GET", "/books", params={"title": f"eq.{title}", "limit": "1"})

            if existing:
                book_id = int(existing[0]["book_id"])
            else:
                created = self._rest_json(
                    "POST",
                    "/books",
                    json_body={
                        "isbn_13": isbn,
                        "title": title,
                        "publisher_id": pub_id,
                        "pub_year": pub_year,
                        "cover_url": payload.cover_url,
                        "source_provider": payload.source_provider,
                    },
                    prefer="return=representation",
                )
                book_id = int(created[0]["book_id"])

            self._rest_json(
                "POST",
                "/book_authors",
                json_body=[{"book_id": book_id, "author_name": a} for a in authors],
                prefer="resolution=ignore-duplicates,return=minimal",
            )

            if payload.add_physical_copies > 0 and prog_id is not None:
                token = f"{(payload.programme_code or 'LIB').upper()}-{book_id}-{uuid.uuid4().hex[:4].upper()}"
                self._rest_json(
                    "POST",
                    "/book_copies",
                    json_body={
                        "book_id": book_id,
                        "programme_id": prog_id,
                        "qr_code_token": token,
                        "total_copies": payload.add_physical_copies,
                        "available_copies": payload.add_physical_copies,
                    },
                    prefer="return=representation",
                )
            return self.get_book_detail(book_id) or {"book_id": book_id, "title": title}

        if self.mode == "postgres":
            with self._pg_conn() as conn:
                pub_id = self._ensure_publisher_pg_or_sqlite(conn, payload.publisher_name or "Open Library", None)
                with conn.cursor() as cur:
                    row = None
                    if isbn:
                        cur.execute("SELECT book_id FROM books WHERE isbn_13 = %s", (isbn,))
                        row = cur.fetchone()
                    if not row:
                        cur.execute("SELECT book_id FROM books WHERE LOWER(title) = LOWER(%s) LIMIT 1", (title,))
                        row = cur.fetchone()

                    if row:
                        book_id = int(row["book_id"])
                    else:
                        cur.execute(
                            """
                            INSERT INTO books (isbn_13, title, publisher_id, pub_year, cover_url, source_provider)
                            VALUES (%s, %s, %s, %s, %s, %s)
                            RETURNING book_id
                            """,
                            (isbn, title, pub_id, pub_year, payload.cover_url, payload.source_provider),
                        )
                        book_id = int(cur.fetchone()["book_id"])

                    for author in authors:
                        cur.execute(
                            "INSERT INTO book_authors (book_id, author_name) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                            (book_id, author),
                        )

                    if payload.add_physical_copies > 0 and prog_id is not None:
                        token = f"{(payload.programme_code or 'LIB').upper()}-{book_id}-{uuid.uuid4().hex[:4].upper()}"
                        cur.execute(
                            """
                            INSERT INTO book_copies (book_id, programme_id, qr_code_token, total_copies, available_copies)
                            VALUES (%s, %s, %s, %s, %s)
                            """,
                            (book_id, prog_id, token, payload.add_physical_copies, payload.add_physical_copies),
                        )
                conn.commit()
            return self.get_book_detail(book_id) or {"book_id": book_id, "title": title}

        with self._sqlite_conn() as conn:
            pub_id = self._ensure_publisher_pg_or_sqlite(conn, payload.publisher_name or "Open Library", None)
            row = None
            if isbn:
                row = conn.execute("SELECT book_id FROM books WHERE isbn_13 = ?", (isbn,)).fetchone()
            if not row:
                row = conn.execute("SELECT book_id FROM books WHERE LOWER(title) = LOWER(?) LIMIT 1", (title,)).fetchone()

            if row:
                book_id = int(row["book_id"])
            else:
                cur = conn.execute(
                    """
                    INSERT INTO books (isbn_13, title, publisher_id, pub_year, cover_url, source_provider)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (isbn, title, pub_id, pub_year, payload.cover_url, payload.source_provider),
                )
                book_id = int(cur.lastrowid)

            for author in authors:
                conn.execute(
                    "INSERT OR IGNORE INTO book_authors (book_id, author_name) VALUES (?, ?)",
                    (book_id, author),
                )

            if payload.add_physical_copies > 0 and prog_id is not None:
                token = f"{(payload.programme_code or 'LIB').upper()}-{book_id}-{uuid.uuid4().hex[:4].upper()}"
                conn.execute(
                    """
                    INSERT INTO book_copies (book_id, programme_id, qr_code_token, total_copies, available_copies)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (book_id, prog_id, token, payload.add_physical_copies, payload.add_physical_copies),
                )
        return self.get_book_detail(book_id) or {"book_id": book_id, "title": title}

    def create_book_copy(self, req: CreateBookCopyRequest) -> dict[str, Any]:
        prog_id = self._get_programme_id(req.programme_code)
        isbn = re.sub(r"[^0-9Xx]", "", req.isbn_13 or "")[:13] or None
        authors = [a.strip()[:150] for a in req.authors if a and a.strip()] or ["Unknown Author"]
        token = (req.qr_code_token or "").strip().upper() or f"{req.programme_code.upper()}-{uuid.uuid4().hex[:6].upper()}"

        if self.mode == "supabase_rest":
            pub_id = self._ensure_publisher_rest(req.publisher_name, req.publisher_country)
            existing = self._rest_json("GET", "/books", params={"isbn_13": f"eq.{isbn}", "limit": "1"}) if isbn else []
            if existing:
                book_id = int(existing[0]["book_id"])
            else:
                created = self._rest_json(
                    "POST",
                    "/books",
                    json_body={
                        "isbn_13": isbn,
                        "title": req.title.strip(),
                        "publisher_id": pub_id,
                        "pub_year": req.pub_year,
                        "cover_url": req.cover_url,
                        "source_provider": req.source_provider,
                    },
                    prefer="return=representation",
                )
                book_id = int(created[0]["book_id"])

            self._rest_json(
                "POST",
                "/book_authors",
                json_body=[{"book_id": book_id, "author_name": a} for a in authors],
                prefer="resolution=ignore-duplicates,return=minimal",
            )
            copy_row = self._rest_json(
                "POST",
                "/book_copies",
                json_body={
                    "book_id": book_id,
                    "programme_id": prog_id,
                    "qr_code_token": token,
                    "total_copies": req.total_copies,
                    "available_copies": req.total_copies,
                },
                prefer="return=representation",
            )[0]
            rows = self._rest_json("GET", "/v_available_books", params={"copy_id": f"eq.{copy_row['copy_id']}", "limit": "1"})
            return rows[0] if rows else copy_row

        if self.mode == "postgres":
            with self._pg_conn() as conn:
                pub_id = self._ensure_publisher_pg_or_sqlite(conn, req.publisher_name, req.publisher_country)
                with conn.cursor() as cur:
                    row = None
                    if isbn:
                        cur.execute("SELECT book_id FROM books WHERE isbn_13 = %s", (isbn,))
                        row = cur.fetchone()
                    if row:
                        book_id = int(row["book_id"])
                    else:
                        cur.execute(
                            """
                            INSERT INTO books (isbn_13, title, publisher_id, pub_year, cover_url, source_provider)
                            VALUES (%s, %s, %s, %s, %s, %s)
                            RETURNING book_id
                            """,
                            (isbn, req.title.strip(), pub_id, req.pub_year, req.cover_url, req.source_provider),
                        )
                        book_id = int(cur.fetchone()["book_id"])
                    for a in authors:
                        cur.execute(
                            "INSERT INTO book_authors (book_id, author_name) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                            (book_id, a),
                        )
                    cur.execute(
                        """
                        INSERT INTO book_copies (book_id, programme_id, qr_code_token, total_copies, available_copies)
                        VALUES (%s, %s, %s, %s, %s)
                        RETURNING copy_id
                        """,
                        (book_id, prog_id, token, req.total_copies, req.total_copies),
                    )
                    copy_id = int(cur.fetchone()["copy_id"])
                conn.commit()
            return self._query_one("SELECT * FROM v_available_books WHERE copy_id = %s", (copy_id,)) or {"copy_id": copy_id}

        with self._sqlite_conn() as conn:
            pub_id = self._ensure_publisher_pg_or_sqlite(conn, req.publisher_name, req.publisher_country)
            row = conn.execute("SELECT book_id FROM books WHERE isbn_13 = ?", (isbn,)).fetchone() if isbn else None
            if row:
                book_id = int(row["book_id"])
            else:
                cur = conn.execute(
                    """
                    INSERT INTO books (isbn_13, title, publisher_id, pub_year, cover_url, source_provider)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (isbn, req.title.strip(), pub_id, req.pub_year, req.cover_url, req.source_provider),
                )
                book_id = int(cur.lastrowid)
            for a in authors:
                conn.execute("INSERT OR IGNORE INTO book_authors (book_id, author_name) VALUES (?, ?)", (book_id, a))
            cur = conn.execute(
                """
                INSERT INTO book_copies (book_id, programme_id, qr_code_token, total_copies, available_copies)
                VALUES (?, ?, ?, ?, ?)
                """,
                (book_id, prog_id, token, req.total_copies, req.total_copies),
            )
            copy_id = int(cur.lastrowid)
        return self._query_one("SELECT * FROM v_available_books WHERE copy_id = %s", (copy_id,)) or {"copy_id": copy_id}

    # ------------------------------------------------------------------
    # Digital Resources (Cache-first E-Library)
    # ------------------------------------------------------------------
    def search_digital_resources(
        self, q: str = "", source_type: str = "", programme_code: str = ""
    ) -> list[dict[str, Any]]:
        q_clean = q.strip()
        src_clean = source_type.strip().lower()
        prog_clean = programme_code.strip().upper()

        if self.mode == "supabase_rest":
            params: dict[str, str] = {
                "select": "*,programmes(code,programme_name)",
                "order": "cached_at.desc",
                "limit": "60",
            }
            if src_clean:
                params["source_type"] = f"eq.{src_clean}"
            if prog_clean:
                prog_id = self._get_programme_id(prog_clean)
                params["programme_id"] = f"eq.{prog_id}"
            if q_clean:
                term = _sanitize_postgrest_term(q_clean)
                if term:
                    params["or"] = (
                        f"(title.ilike.*{term}*,authors_summary.ilike.*{term}*,"
                        f"abstract_text.ilike.*{term}*)"
                    )
            rows = self._rest_json("GET", "/digital_resources", params=params)
            for row in rows:
                prog_obj = row.pop("programmes", None)
                row["branch_code"] = prog_obj.get("code") if isinstance(prog_obj, dict) else None
            return rows

        clauses = ["1=1"]
        params_list: list[Any] = []
        if src_clean:
            clauses.append("dr.source_type = %s")
            params_list.append(src_clean)
        if prog_clean:
            clauses.append("pr.code = %s")
            params_list.append(prog_clean)
        if q_clean:
            like = f"%{q_clean.lower()}%"
            clauses.append(
                "(LOWER(dr.title) LIKE %s OR LOWER(COALESCE(dr.authors_summary, '')) LIKE %s OR "
                "LOWER(COALESCE(dr.abstract_text, '')) LIKE %s)"
            )
            params_list.extend([like, like, like])

        sql = f"""
            SELECT dr.*, pr.code AS branch_code
            FROM digital_resources dr
            LEFT JOIN programmes pr ON dr.programme_id = pr.programme_id
            WHERE {' AND '.join(clauses)}
            ORDER BY dr.cached_at DESC, dr.resource_id DESC
            LIMIT 60
        """
        return self._query_all(sql, tuple(params_list))

    def cache_digital_resources(self, items: list[dict[str, Any]]) -> None:
        if not items:
            return

        if self.mode == "supabase_rest":
            rows = [
                {
                    "external_id": item["external_id"][:255],
                    "source_type": item["source_type"],
                    "title": item["title"],
                    "authors_summary": item.get("authors_summary"),
                    "pub_year": item.get("pub_year"),
                    "access_url": item["access_url"],
                    "pdf_or_epub_url": item.get("pdf_or_epub_url"),
                    "abstract_text": item.get("abstract_text"),
                    "programme_id": item.get("programme_id"),
                }
                for item in items
                if item.get("external_id") and item.get("title") and item.get("access_url")
            ]
            if rows:
                self._rest_json(
                    "POST",
                    "/digital_resources",
                    params={"on_conflict": "external_id"},
                    json_body=rows,
                    prefer="resolution=ignore-duplicates,return=minimal",
                )
            return

        if self.mode == "postgres":
            with self._pg_conn() as conn:
                with conn.cursor() as cur:
                    for item in items:
                        if not (item.get("external_id") and item.get("title") and item.get("access_url")):
                            continue
                        cur.execute(
                            """
                            INSERT INTO digital_resources (
                                external_id, source_type, title, authors_summary, pub_year,
                                access_url, pdf_or_epub_url, abstract_text, programme_id
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (external_id) DO NOTHING
                            """,
                            (
                                item["external_id"][:255],
                                item["source_type"],
                                item["title"],
                                item.get("authors_summary"),
                                item.get("pub_year"),
                                item["access_url"],
                                item.get("pdf_or_epub_url"),
                                item.get("abstract_text"),
                                item.get("programme_id"),
                            ),
                        )
                conn.commit()
            return

        with self._sqlite_conn() as conn:
            for item in items:
                if not (item.get("external_id") and item.get("title") and item.get("access_url")):
                    continue
                conn.execute(
                    """
                    INSERT OR IGNORE INTO digital_resources (
                        external_id, source_type, title, authors_summary, pub_year,
                        access_url, pdf_or_epub_url, abstract_text, programme_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["external_id"][:255],
                        item["source_type"],
                        item["title"],
                        item.get("authors_summary"),
                        item.get("pub_year"),
                        item["access_url"],
                        item.get("pdf_or_epub_url"),
                        item.get("abstract_text"),
                        item.get("programme_id"),
                    ),
                )

    # ------------------------------------------------------------------
    # Awareness Portal (Govt School Schemes & Guidance)
    # ------------------------------------------------------------------
    def list_awareness(
        self, q: str = "", category: str = "", programme_code: str = ""
    ) -> list[dict[str, Any]]:
        q_clean = q.strip()
        cat_clean = category.strip().lower()
        prog_clean = programme_code.strip().upper()

        if self.mode == "supabase_rest":
            params: dict[str, str] = {
                "select": "*,programmes(code,programme_name)",
                "order": "is_featured.desc,awareness_id.asc",
            }
            if cat_clean:
                params["category"] = f"eq.{cat_clean}"
            if prog_clean:
                prog_id = self._get_programme_id(prog_clean)
                params["target_programme_id"] = f"eq.{prog_id}"
            if q_clean:
                term = _sanitize_postgrest_term(q_clean)
                if term:
                    params["or"] = (
                        f"(title.ilike.*{term}*,summary.ilike.*{term}*,"
                        f"eligibility.ilike.*{term}*,benefits.ilike.*{term}*)"
                    )
            rows = self._rest_json("GET", "/awareness_programs", params=params)
            for row in rows:
                prog_obj = row.pop("programmes", None)
                row["target_branch_code"] = prog_obj.get("code") if isinstance(prog_obj, dict) else None
                row["target_programme_name"] = prog_obj.get("programme_name") if isinstance(prog_obj, dict) else None
            return rows

        clauses = ["1=1"]
        params_list: list[Any] = []
        if cat_clean:
            clauses.append("ap.category = %s")
            params_list.append(cat_clean)
        if prog_clean:
            clauses.append("pr.code = %s")
            params_list.append(prog_clean)
        if q_clean:
            like = f"%{q_clean.lower()}%"
            clauses.append(
                "(LOWER(ap.title) LIKE %s OR LOWER(ap.summary) LIKE %s OR "
                "LOWER(ap.eligibility) LIKE %s OR LOWER(ap.benefits) LIKE %s)"
            )
            params_list.extend([like, like, like, like])

        sql = f"""
            SELECT ap.*, pr.code AS target_branch_code, pr.programme_name AS target_programme_name
            FROM awareness_programs ap
            LEFT JOIN programmes pr ON ap.target_programme_id = pr.programme_id
            WHERE {' AND '.join(clauses)}
            ORDER BY ap.is_featured DESC, ap.awareness_id ASC
        """
        rows = self._query_all(sql, tuple(params_list))
        for row in rows:
            row["is_featured"] = bool(row.get("is_featured"))
        return rows

    def create_awareness(self, req: CreateAwarenessRequest) -> dict[str, Any]:
        slug = _make_slug(req.title)
        prog_id = self._get_programme_id(req.programme_code) if req.programme_code else None

        if self.mode == "supabase_rest":
            rows = self._rest_json(
                "POST",
                "/awareness_programs",
                json_body={
                    "slug": slug,
                    "title": req.title.strip(),
                    "category": req.category,
                    "target_programme_id": prog_id,
                    "summary": req.summary.strip(),
                    "eligibility": req.eligibility.strip(),
                    "benefits": req.benefits.strip(),
                    "action_steps": req.action_steps.strip(),
                    "official_url": req.official_url.strip(),
                    "is_featured": req.is_featured,
                },
                prefer="return=representation",
            )
            return rows[0]

        if self.mode == "postgres":
            with self._pg_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO awareness_programs (
                            slug, title, category, target_programme_id,
                            summary, eligibility, benefits, action_steps, official_url, is_featured
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        RETURNING *
                        """,
                        (
                            slug,
                            req.title.strip(),
                            req.category,
                            prog_id,
                            req.summary.strip(),
                            req.eligibility.strip(),
                            req.benefits.strip(),
                            req.action_steps.strip(),
                            req.official_url.strip(),
                            req.is_featured,
                        ),
                    )
                    row = dict(cur.fetchone())
                conn.commit()
            return row

        with self._sqlite_conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO awareness_programs (
                    slug, title, category, target_programme_id,
                    summary, eligibility, benefits, action_steps, official_url, is_featured
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    slug,
                    req.title.strip(),
                    req.category,
                    prog_id,
                    req.summary.strip(),
                    req.eligibility.strip(),
                    req.benefits.strip(),
                    req.action_steps.strip(),
                    req.official_url.strip(),
                    1 if req.is_featured else 0,
                ),
            )
            row = dict(
                conn.execute("SELECT * FROM awareness_programs WHERE awareness_id = ?", (cur.lastrowid,)).fetchone()
            )
            row["is_featured"] = bool(row["is_featured"])
            return row

    # ------------------------------------------------------------------
    # Students & QR Lending
    # ------------------------------------------------------------------
    def list_students(self) -> list[dict[str, Any]]:
        if self.mode == "supabase_rest":
            rows = self._rest_json(
                "GET",
                "/students",
                params={"select": "*,programmes(code,programme_name)", "order": "usn.asc"},
            )
            for row in rows:
                prog_obj = row.pop("programmes", None)
                row["branch_code"] = prog_obj.get("code") if isinstance(prog_obj, dict) else None
                row["programme_name"] = prog_obj.get("programme_name") if isinstance(prog_obj, dict) else None
            return rows

        return self._query_all(
            """
            SELECT s.*, pr.code AS branch_code, pr.programme_name
            FROM students s
            JOIN programmes pr ON s.programme_id = pr.programme_id
            ORDER BY s.usn ASC
            """
        )

    def create_student(self, req: CreateStudentRequest) -> dict[str, Any]:
        usn_clean = req.usn.strip().upper()
        prog_id = self._get_programme_id(req.programme_code)

        if self.mode == "supabase_rest":
            rows = self._rest_json(
                "POST",
                "/students",
                json_body={
                    "usn": usn_clean,
                    "full_name": req.full_name.strip(),
                    "email": req.email.strip().lower(),
                    "programme_id": prog_id,
                    "semester": req.semester,
                },
                prefer="return=representation",
            )
            row = rows[0]
            row["branch_code"] = req.programme_code.upper()
            return row

        if self.mode == "postgres":
            with self._pg_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO students (usn, full_name, email, programme_id, semester)
                        VALUES (%s, %s, %s, %s, %s)
                        RETURNING *
                        """,
                        (usn_clean, req.full_name.strip(), req.email.strip().lower(), prog_id, req.semester),
                    )
                    row = dict(cur.fetchone())
                conn.commit()
            row["branch_code"] = req.programme_code.upper()
            return row

        with self._sqlite_conn() as conn:
            conn.execute(
                """
                INSERT INTO students (usn, full_name, email, programme_id, semester)
                VALUES (?, ?, ?, ?, ?)
                """,
                (usn_clean, req.full_name.strip(), req.email.strip().lower(), prog_id, req.semester),
            )
            row = dict(conn.execute("SELECT * FROM students WHERE usn = ?", (usn_clean,)).fetchone())
            row["branch_code"] = req.programme_code.upper()
            return row

    def scan_lending(self, qr_code_token: str, usn: str) -> dict[str, Any]:
        token = qr_code_token.strip().upper()
        usn_clean = usn.strip().upper()

        if self.mode == "supabase_rest":
            return self._rest_json(
                "POST",
                "/rpc/rpc_scan_lending",
                json_body={"p_qr_code_token": token, "p_usn": usn_clean},
            )

        if self.mode == "postgres":
            with self._pg_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1 FROM students WHERE usn = %s", (usn_clean,))
                    if not cur.fetchone():
                        raise LookupError(f"Student ID/USN '{usn_clean}' not found")

                    cur.execute(
                        """
                        SELECT bc.copy_id, b.title, bc.available_copies, bc.total_copies
                        FROM book_copies bc
                        JOIN books b ON bc.book_id = b.book_id
                        WHERE UPPER(bc.qr_code_token) = %s
                        """,
                        (token,),
                    )
                    copy_row = cur.fetchone()
                    if not copy_row:
                        raise LookupError(f"QR code token '{token}' not found")

                    copy_id = int(copy_row["copy_id"])
                    cur.execute(
                        """
                        SELECT lending_id FROM book_lending
                        WHERE copy_id = %s AND usn = %s AND returned_at IS NULL
                        ORDER BY date_out DESC LIMIT 1
                        """,
                        (copy_id, usn_clean),
                    )
                    active = cur.fetchone()

                    if active:
                        lending_id = int(active["lending_id"])
                        cur.execute("UPDATE book_lending SET returned_at = NOW() WHERE lending_id = %s", (lending_id,))
                        action = "returned"
                    else:
                        if int(copy_row["available_copies"]) <= 0:
                            raise ValueError(f"No available copies left for '{copy_row['title']}'")
                        cur.execute(
                            "INSERT INTO book_lending (copy_id, usn) VALUES (%s, %s) RETURNING lending_id",
                            (copy_id, usn_clean),
                        )
                        lending_id = int(cur.fetchone()["lending_id"])
                        action = "checked_out"

                    cur.execute("SELECT available_copies, total_copies FROM book_copies WHERE copy_id = %s", (copy_id,))
                    updated = cur.fetchone()
                conn.commit()

            return {
                "action": action,
                "lending_id": lending_id,
                "copy_id": copy_id,
                "qr_code_token": token,
                "usn": usn_clean,
                "book_title": copy_row["title"],
                "available_copies": int(updated["available_copies"]),
                "total_copies": int(updated["total_copies"]),
            }

        with self._sqlite_conn() as conn:
            student = conn.execute("SELECT 1 FROM students WHERE usn = ?", (usn_clean,)).fetchone()
            if not student:
                raise LookupError(f"Student ID/USN '{usn_clean}' not found")

            copy_row = conn.execute(
                """
                SELECT bc.copy_id, b.title, bc.available_copies, bc.total_copies
                FROM book_copies bc
                JOIN books b ON bc.book_id = b.book_id
                WHERE UPPER(bc.qr_code_token) = ?
                """,
                (token,),
            ).fetchone()
            if not copy_row:
                raise LookupError(f"QR code token '{token}' not found")

            copy_id = int(copy_row["copy_id"])
            active = conn.execute(
                """
                SELECT lending_id FROM book_lending
                WHERE copy_id = ? AND usn = ? AND returned_at IS NULL
                ORDER BY date_out DESC LIMIT 1
                """,
                (copy_id, usn_clean),
            ).fetchone()

            if active:
                lending_id = int(active["lending_id"])
                conn.execute(
                    "UPDATE book_lending SET returned_at = datetime('now') WHERE lending_id = ?",
                    (lending_id,),
                )
                action = "returned"
            else:
                if int(copy_row["available_copies"]) <= 0:
                    raise ValueError(f"No available copies left for '{copy_row['title']}'")
                cur = conn.execute(
                    "INSERT INTO book_lending (copy_id, usn) VALUES (?, ?)",
                    (copy_id, usn_clean),
                )
                lending_id = int(cur.lastrowid)
                action = "checked_out"

            updated = conn.execute(
                "SELECT available_copies, total_copies FROM book_copies WHERE copy_id = ?",
                (copy_id,),
            ).fetchone()

        return {
            "action": action,
            "lending_id": lending_id,
            "copy_id": copy_id,
            "qr_code_token": token,
            "usn": usn_clean,
            "book_title": copy_row["title"],
            "available_copies": int(updated["available_copies"]),
            "total_copies": int(updated["total_copies"]),
        }

    def list_loans(self, active_only: bool = False, overdue_only: bool = False) -> list[dict[str, Any]]:
        if self.mode == "supabase_rest":
            params: dict[str, str] = {"select": "*", "order": "date_out.desc", "limit": "80"}
            if active_only or overdue_only:
                params["returned_at"] = "is.null"
            if overdue_only:
                params["is_overdue"] = "eq.true"
            return self._rest_json("GET", "/v_overdue_loans", params=params)

        clauses = ["1=1"]
        if active_only or overdue_only:
            clauses.append("returned_at IS NULL")
        if overdue_only:
            clauses.append("is_overdue = TRUE" if self.mode == "postgres" else "is_overdue = 1")
        rows = self._query_all(
            f"SELECT * FROM v_overdue_loans WHERE {' AND '.join(clauses)} ORDER BY date_out DESC LIMIT 80"
        )
        for row in rows:
            row["is_overdue"] = bool(row.get("is_overdue"))
        return rows

    # ------------------------------------------------------------------
    # SQL & Analytics Dashboard
    # ------------------------------------------------------------------
    def get_analytics_summary(self, min_loans: int = 1) -> dict[str, Any]:
        min_loans = max(1, min(min_loans, 50))

        if self.mode == "supabase_rest":
            branch_inventory = self._rest_json("GET", "/v_branch_inventory", params={"select": "*"})
            heavy_borrowers = self._rest_json(
                "POST", "/rpc/rpc_heavy_borrowers", json_body={"p_min_loans": min_loans}
            )
            loans = self._rest_json("GET", "/v_overdue_loans", params={"select": "lending_id,returned_at,is_overdue"})
            resources = self._rest_json("GET", "/digital_resources", params={"select": "resource_id"})
            awareness = self._rest_json("GET", "/awareness_programs", params={"select": "awareness_id"})
            students = self._rest_json("GET", "/students", params={"select": "usn"})
            catalog = self._rest_json("GET", "/books", params={"select": "book_id"})

            total_copies = sum(int(b.get("total_copies", 0)) for b in branch_inventory)
            available_copies = sum(int(b.get("available_copies", 0)) for b in branch_inventory)
            active_loans = sum(1 for ln in loans if ln.get("returned_at") is None)
            overdue_loans = sum(1 for ln in loans if ln.get("returned_at") is None and ln.get("is_overdue"))

            return {
                "kpis": {
                    "total_titles": len(catalog),
                    "total_copies": total_copies,
                    "available_copies": available_copies,
                    "active_loans": active_loans,
                    "overdue_loans": overdue_loans,
                    "digital_resources": len(resources),
                    "awareness_programs": len(awareness),
                    "registered_students": len(students),
                },
                "branch_inventory": branch_inventory,
                "heavy_borrowers": heavy_borrowers,
            }

        branch_inventory = self._query_all("SELECT * FROM v_branch_inventory")
        if self.mode == "postgres":
            heavy_borrowers = self._query_all(
                """
                SELECT
                    s.usn,
                    s.full_name,
                    pr.code AS branch_code,
                    COUNT(bl.lending_id) AS total_loans,
                    COUNT(bl.lending_id) FILTER (WHERE bl.returned_at IS NULL) AS active_loans,
                    COUNT(bl.lending_id) FILTER (WHERE bl.returned_at IS NULL AND bl.due_date < NOW()) AS overdue_loans
                FROM students s
                JOIN programmes pr ON s.programme_id = pr.programme_id
                JOIN book_lending bl ON s.usn = bl.usn
                GROUP BY s.usn, s.full_name, pr.code
                HAVING COUNT(bl.lending_id) >= %s
                ORDER BY active_loans DESC, total_loans DESC
                """,
                (min_loans,),
            )
            overdue_cond = "is_overdue = TRUE"
        else:
            heavy_borrowers = self._query_all(
                """
                SELECT
                    s.usn,
                    s.full_name,
                    pr.code AS branch_code,
                    COUNT(bl.lending_id) AS total_loans,
                    SUM(CASE WHEN bl.returned_at IS NULL THEN 1 ELSE 0 END) AS active_loans,
                    SUM(CASE WHEN bl.returned_at IS NULL AND datetime(bl.due_date) < datetime('now') THEN 1 ELSE 0 END) AS overdue_loans
                FROM students s
                JOIN programmes pr ON s.programme_id = pr.programme_id
                JOIN book_lending bl ON s.usn = bl.usn
                GROUP BY s.usn, s.full_name, pr.code
                HAVING COUNT(bl.lending_id) >= %s
                ORDER BY active_loans DESC, total_loans DESC
                """,
                (min_loans,),
            )
            overdue_cond = "is_overdue = 1"

        kpi_row = self._query_one(
            f"""
            SELECT
                (SELECT COUNT(*) FROM books) AS total_titles,
                (SELECT COALESCE(SUM(total_copies), 0) FROM book_copies) AS total_copies,
                (SELECT COALESCE(SUM(available_copies), 0) FROM book_copies) AS available_copies,
                (SELECT COUNT(*) FROM book_lending WHERE returned_at IS NULL) AS active_loans,
                (SELECT COUNT(*) FROM v_overdue_loans WHERE {overdue_cond}) AS overdue_loans,
                (SELECT COUNT(*) FROM digital_resources) AS digital_resources,
                (SELECT COUNT(*) FROM awareness_programs) AS awareness_programs,
                (SELECT COUNT(*) FROM students) AS registered_students
            """
        )

        return {
            "kpis": kpi_row or {},
            "branch_inventory": branch_inventory,
            "heavy_borrowers": heavy_borrowers,
        }


db = LibraryDB()
