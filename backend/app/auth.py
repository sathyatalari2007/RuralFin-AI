"""Strict 8-member authentication & session management for RuralFin AI.

Security controls:
- Strictly 8 authorized institutional members (no public signup, no guest access).
- Passwords hashed with salted PBKDF2-HMAC-SHA256 (210,000 iterations).
- Constant-time hash verification (hmac.compare_digest).
- Server-side opaque session tokens stored in SQLite with 24-hour expiration.
- Automatic 60-second temporary lock after 5 consecutive failed login attempts.
- Every login, logout, failed attempt, and lockout is recorded in audit_logs.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, Header, HTTPException, Request

from app.db.database import get_conn, log_audit, row_to_dict, rows_to_dicts, utc_now

PBKDF2_ITERATIONS = 210_000
SESSION_TTL_HOURS = 24
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 60

# Strictly 8 authorized cooperative bank members (demo/simulated credentials).
AUTHORIZED_ROSTER: list[dict[str, str]] = [
    {"member_id": "BNK_EMP_001", "name": "T. Sathya Teja", "role": "Chief Branch Officer", "department": "Lending Oversight", "password": "S6767@123"},
    {"member_id": "BNK_EMP_002", "name": "S. Aleena Anam", "role": "Senior Credit Analyst", "department": "Evidence Review", "password": "A6767@123"},
    {"member_id": "BNK_EMP_003", "name": "S. Alfaid", "role": "Field Verification Officer", "department": "Rural Operations", "password": "K6767@123"},
    {"member_id": "BNK_EMP_004", "name": "B. Vivek", "role": "Compliance & Audit Officer", "department": "Internal Audit", "password": "V6767@123"},
    {"member_id": "BNK_EMP_005", "name": "D.MD.Musharraf", "role": "Agri-Finance Reviewer", "department": "Agricultural Desk", "password": "M6767@123"},
    {"member_id": "BNK_EMP_006", "name": "P. Jaya Shourinath", "role": "Documentation Officer", "department": "Records & OCR", "password": "N6767@123"},
    {"member_id": "BNK_EMP_007", "name": "S.G. Aathira Afsheen", "role": "Reconciliation Officer", "department": "Treasury & UPI", "password": "Z6767@123"},
    {"member_id": "BNK_EMP_008", "name": "Y. Shabarish Kumar", "role": "System Administrator", "department": "Security & IT", "password": "Y6767@123"},
]


def _hash_password(password: str, salt_hex: str | None = None) -> str:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, iters_s, salt_hex, hash_hex = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iters_s),
        )
        return hmac.compare_digest(dk.hex(), hash_hex)
    except Exception:
        return False


def ensure_auth_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS authorized_members (
            member_id           TEXT PRIMARY KEY,
            name                TEXT NOT NULL,
            role                TEXT NOT NULL,
            department          TEXT NOT NULL,
            password_hash       TEXT NOT NULL,
            is_active           INTEGER NOT NULL DEFAULT 1,
            failed_attempts     INTEGER NOT NULL DEFAULT 0,
            locked_until        TEXT,
            last_login_at       TEXT,
            created_at          TEXT NOT NULL
        );
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS auth_sessions (
            token_hash          TEXT PRIMARY KEY,
            member_id           TEXT NOT NULL REFERENCES authorized_members(member_id) ON DELETE CASCADE,
            created_at          TEXT NOT NULL,
            expires_at          TEXT NOT NULL,
            revoked             INTEGER NOT NULL DEFAULT 0
        );
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_member ON auth_sessions(member_id);")


def seed_authorized_members(conn: sqlite3.Connection) -> int:
    """Ensure strictly the 8 fixed authorized members exist (passwords hashed)."""
    ensure_auth_tables(conn)
    now = utc_now()
    allowed_ids = {m["member_id"] for m in AUTHORIZED_ROSTER}
    # Enforce hard cap of exactly the 8 registered members
    placeholders = ",".join("?" for _ in allowed_ids)
    conn.execute(
        f"DELETE FROM authorized_members WHERE member_id NOT IN ({placeholders})",
        tuple(allowed_ids),
    )
    for m in AUTHORIZED_ROSTER:
        existing = conn.execute(
            "SELECT member_id FROM authorized_members WHERE member_id = ?",
            (m["member_id"],),
        ).fetchone()
        if not existing:
            conn.execute(
                """
                INSERT INTO authorized_members (
                    member_id, name, role, department, password_hash,
                    is_active, failed_attempts, created_at
                ) VALUES (?, ?, ?, ?, ?, 1, 0, ?)
                """,
                (
                    m["member_id"],
                    m["name"],
                    m["role"],
                    m["department"],
                    _hash_password(m["password"]),
                    now,
                ),
            )
    return len(AUTHORIZED_ROSTER)


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def authenticate_member(conn: sqlite3.Connection, member_id: str, password: str) -> dict[str, Any]:
    ensure_auth_tables(conn)
    mid = member_id.strip().upper()
    row = row_to_dict(
        conn.execute("SELECT * FROM authorized_members WHERE member_id = ?", (mid,)).fetchone()
    )
    now_dt = datetime.now(timezone.utc)
    now_s = utc_now()

    if not row or not row.get("is_active"):
        log_audit(conn, None, "AUTH_FAILED_LOGIN", mid or "UNKNOWN", f"Rejected sign-in for unregistered ID '{mid}'.")
        conn.commit()
        raise HTTPException(status_code=401, detail="Invalid Member ID or password.")

    locked_until = _parse_iso(row.get("locked_until"))
    if locked_until and locked_until > now_dt:
        secs = int((locked_until - now_dt).total_seconds()) + 1
        raise HTTPException(
            status_code=429,
            detail=f"Account temporarily locked after repeated failed attempts. Retry in {secs}s.",
        )

    if not verify_password(password, row["password_hash"]):
        fails = int(row.get("failed_attempts") or 0) + 1
        if fails >= MAX_FAILED_ATTEMPTS:
            lock_ts = (now_dt + timedelta(seconds=LOCKOUT_SECONDS)).isoformat(timespec="seconds").replace("+00:00", "Z")
            conn.execute(
                "UPDATE authorized_members SET failed_attempts = ?, locked_until = ? WHERE member_id = ?",
                (fails, lock_ts, mid),
            )
            log_audit(conn, None, "AUTH_LOCKED", mid, f"Locked {mid} for {LOCKOUT_SECONDS}s after {fails} failed attempts.")
            conn.commit()
            raise HTTPException(
                status_code=429,
                detail=f"Account locked for {LOCKOUT_SECONDS}s after {MAX_FAILED_ATTEMPTS} failed sign-in attempts.",
            )
        conn.execute(
            "UPDATE authorized_members SET failed_attempts = ? WHERE member_id = ?",
            (fails, mid),
        )
        log_audit(conn, None, "AUTH_FAILED_LOGIN", mid, f"Failed sign-in attempt ({fails}/{MAX_FAILED_ATTEMPTS}) for {mid}.")
        conn.commit()
        raise HTTPException(status_code=401, detail="Invalid Member ID or password.")

    # Success: reset lockout counters & issue opaque session token
    raw_token = secrets.token_urlsafe(32)
    expires_at = (now_dt + timedelta(hours=SESSION_TTL_HOURS)).isoformat(timespec="seconds").replace("+00:00", "Z")
    conn.execute(
        "UPDATE authorized_members SET failed_attempts = 0, locked_until = NULL, last_login_at = ? WHERE member_id = ?",
        (now_s, mid),
    )
    conn.execute(
        "INSERT INTO auth_sessions (token_hash, member_id, created_at, expires_at, revoked) VALUES (?, ?, ?, ?, 0)",
        (_hash_token(raw_token), mid, now_s, expires_at),
    )
    log_audit(conn, None, "AUTH_LOGIN", mid, f"Authorized member {mid} ({row['name']} — {row['role']}) signed in.")

    return {
        "access_token": raw_token,
        "token_type": "bearer",
        "expires_at": expires_at,
        "member": {
            "member_id": row["member_id"],
            "name": row["name"],
            "role": row["role"],
            "department": row["department"],
            "last_login_at": now_s,
        },
    }


def _extract_token(request: Request, authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    q_token = request.query_params.get("token")
    if q_token:
        return q_token.strip()
    return None


def resolve_member_from_token(conn: sqlite3.Connection, raw_token: str | None) -> dict[str, Any] | None:
    if not raw_token:
        return None
    ensure_auth_tables(conn)
    row = row_to_dict(
        conn.execute(
            """
            SELECT s.token_hash, s.expires_at, s.revoked, m.member_id, m.name, m.role, m.department, m.is_active, m.last_login_at
            FROM auth_sessions s
            JOIN authorized_members m ON m.member_id = s.member_id
            WHERE s.token_hash = ?
            """,
            (_hash_token(raw_token),),
        ).fetchone()
    )
    if not row or row["revoked"] or not row["is_active"]:
        return None
    exp = _parse_iso(row["expires_at"])
    if not exp or exp <= datetime.now(timezone.utc):
        return None
    return {
        "member_id": row["member_id"],
        "name": row["name"],
        "role": row["role"],
        "department": row["department"],
        "last_login_at": row["last_login_at"],
        "expires_at": row["expires_at"],
    }


def require_member(
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    token = _extract_token(request, authorization)
    with get_conn() as conn:
        member = resolve_member_from_token(conn, token)
    if not member:
        raise HTTPException(
            status_code=401,
            detail="Authentication required. Please sign in with an authorized Member ID.",
        )
    return member


def revoke_session(conn: sqlite3.Connection, raw_token: str | None, member_id: str | None = None) -> None:
    if not raw_token:
        return
    ensure_auth_tables(conn)
    conn.execute("UPDATE auth_sessions SET revoked = 1 WHERE token_hash = ?", (_hash_token(raw_token),))
    if member_id:
        log_audit(conn, None, "AUTH_LOGOUT", member_id, f"Member {member_id} signed out and session revoked.")


def list_roster_safe(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Return the 8 registered members with zero password hashes exposed."""
    ensure_auth_tables(conn)
    rows = conn.execute(
        "SELECT member_id, name, role, department, is_active, last_login_at FROM authorized_members ORDER BY member_id"
    ).fetchall()
    return rows_to_dicts(rows)
