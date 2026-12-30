"""Real user authentication service with PBKDF2 password hashing and HMAC-SHA256 tokens."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from pathlib import Path
from typing import Any

from ..config import DATA_DIR, settings

AUTH_DB_PATH = DATA_DIR / "auth_users.db"
TOKEN_SECRET = (os.getenv("AUTH_SECRET") or settings.supabase_key or "vidyasetu-dev-secret-2026").encode("utf-8")
TOKEN_TTL_SECONDS = 60 * 60 * 24  # 24 hours


def hash_password(password: str, salt: str | None = None) -> str:
    salt_hex = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_hex.encode("utf-8"), 120_000)
    return f"{salt_hex}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_hex, expected_hex = stored_hash.split("$", 1)
    except ValueError:
        return False
    computed = hash_password(password, salt_hex).split("$", 1)[1]
    return hmac.compare_digest(computed, expected_hex)


def create_access_token(user: dict[str, Any], purpose: str, custom_note: str = "") -> str:
    payload = {
        "sub": user["email"],
        "user_id": user["user_id"],
        "role": user["role"],
        "full_name": user["full_name"],
        "usn": user.get("usn"),
        "purpose": purpose,
        "custom_note": custom_note,
        "exp": int(time.time()) + TOKEN_TTL_SECONDS,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(TOKEN_SECRET, b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_access_token(token: str) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    b64, sig = token.split(".", 1)
    expected_sig = hmac.new(TOKEN_SECRET, b64.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        return None
    padded = b64 + "=" * (-len(b64) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
    except Exception:
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    return payload


def _init_auth_db() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(AUTH_DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS portal_users (
                user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                full_name TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('student', 'teacher', 'librarian')),
                usn TEXT,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        count = conn.execute("SELECT COUNT(*) FROM portal_users").fetchone()[0]
        if count == 0:
            seeds = [
                ("aarav@govtschool.edu.in", "Aarav Kulkarni", "student", "GS26CLS1001", hash_password("student123")),
                ("teacher@govtschool.edu.in", "School Mentor", "teacher", None, hash_password("teacher123")),
                ("librarian@govtschool.edu.in", "Head Librarian", "librarian", None, hash_password("admin123")),
            ]
            conn.executemany(
                "INSERT INTO portal_users (email, full_name, role, usn, password_hash) VALUES (?, ?, ?, ?, ?)",
                seeds,
            )
        conn.commit()


def _conn() -> sqlite3.Connection:
    _init_auth_db()
    conn = sqlite3.connect(AUTH_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def get_user_by_email(email: str) -> dict[str, Any] | None:
    with _conn() as conn:
        row = conn.execute(
            "SELECT user_id, email, full_name, role, usn, password_hash FROM portal_users WHERE LOWER(email) = LOWER(?)",
            (email.strip(),),
        ).fetchone()
        return dict(row) if row else None


def register_user(email: str, password: str, full_name: str, role: str, usn: str | None = None) -> dict[str, Any]:
    email_clean = email.strip().lower()
    if get_user_by_email(email_clean):
        raise ValueError(f"An account with email '{email_clean}' already exists.")
    pw_hash = hash_password(password)
    usn_clean = (usn or "").strip().upper() or None
    with _conn() as conn:
        cur = conn.execute(
            "INSERT INTO portal_users (email, full_name, role, usn, password_hash) VALUES (?, ?, ?, ?, ?)",
            (email_clean, full_name.strip(), role, usn_clean, pw_hash),
        )
        conn.commit()
        user_id = cur.lastrowid
    return {
        "user_id": user_id,
        "email": email_clean,
        "full_name": full_name.strip(),
        "role": role,
        "usn": usn_clean,
    }


def authenticate_user(email: str, password: str) -> dict[str, Any]:
    user = get_user_by_email(email)
    if not user or not verify_password(password, user["password_hash"]):
        raise PermissionError("Invalid email or password.")
    return {
        "user_id": user["user_id"],
        "email": user["email"],
        "full_name": user["full_name"],
        "role": user["role"],
        "usn": user.get("usn"),
    }
