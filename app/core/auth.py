import sqlite3
import time
from datetime import datetime, timedelta
from threading import Lock
from typing import Any

from fastapi import Cookie, HTTPException, Request

from app.core.crypto import sanitize_details, token_hash
from app.core.db import SESSION_COOKIE, db_conn, now_utc
from app.core.security import get_int_setting

_SESSIONS_CLEANUP_LOCK = Lock()
_LAST_SESSIONS_CLEANUP_TS = 0.0
_SESSIONS_CLEANUP_INTERVAL_SECONDS = 60.0


def audit_log(user_id: int | None, action: str, details: Any, ip: str | None = None) -> None:
    with db_conn() as conn:
        conn.execute(
            """
            INSERT INTO audit_logs (user_id, action, details, ip_address, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, action, sanitize_details(details), ip or "unknown", now_utc().isoformat()),
        )


def user_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "username": row["username"],
        "full_name": row["full_name"],
        "role": row["role"],
        "is_active": bool(row["is_active"]),
        "position": row["position"] or "",
        "department": row["department"] or "",
        "org_unit_id": row["org_unit_id"] if "org_unit_id" in row.keys() else None,
        "org_unit_name": (row["org_unit_name"] if "org_unit_name" in row.keys() else "") or "",
        "headed_units_count": int(row["headed_units_count"] or 0) if "headed_units_count" in row.keys() else 0,
        "is_org_head": bool(int(row["headed_units_count"] or 0)) if "headed_units_count" in row.keys() else False,
        "bio": row["bio"] or "",
        "hire_date": row["hire_date"] or "",
        "hire_position": row["hire_position"] or "",
        "force_password_change": bool(int(row["force_password_change"] or 0)) if "force_password_change" in row.keys() else False,
    }


def clear_expired_sessions(force: bool = False) -> None:
    global _LAST_SESSIONS_CLEANUP_TS
    now_ts = time.monotonic()
    if not force and (now_ts - _LAST_SESSIONS_CLEANUP_TS) < _SESSIONS_CLEANUP_INTERVAL_SECONDS:
        return

    if not _SESSIONS_CLEANUP_LOCK.acquire(blocking=False):
        return
    try:
        now_ts = time.monotonic()
        if not force and (now_ts - _LAST_SESSIONS_CLEANUP_TS) < _SESSIONS_CLEANUP_INTERVAL_SECONDS:
            return
        try:
            with db_conn() as conn:
                conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now_utc().isoformat(),))
            _LAST_SESSIONS_CLEANUP_TS = now_ts
        except sqlite3.OperationalError:
            # Не блокируем авторизацию из-за временного lock в SQLite.
            return
    finally:
        _SESSIONS_CLEANUP_LOCK.release()


def auth_user_from_token(token: str | None) -> sqlite3.Row:
    if not token:
        raise HTTPException(status_code=401, detail="Не авторизован")

    clear_expired_sessions()
    with db_conn() as conn:
        row = conn.execute(
            """
            SELECT
                u.id,
                u.username,
                u.full_name,
                u.role,
                u.is_active,
                u.position,
                u.department,
                u.org_unit_id,
                ou.name AS org_unit_name,
                (
                    SELECT COUNT(*)
                    FROM org_units ouh
                    WHERE ouh.head_user_id = u.id
                ) AS headed_units_count,
                u.bio,
                u.hire_date,
                u.hire_position,
                u.force_password_change
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            LEFT JOIN org_units ou ON ou.id = u.org_unit_id
            WHERE s.token_hash = ?
            """,
            (token_hash(token),),
        ).fetchone()

    if not row or row["is_active"] != 1:
        raise HTTPException(status_code=401, detail="Сессия недействительна")
    return row


def require_admin(user: sqlite3.Row) -> None:
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Доступ только для администратора")


def extract_session_token(request: Request, cookie_token: str | None) -> str | None:
    auth = request.headers.get("authorization", "").strip()
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()
        if token:
            return token
    x_token = request.headers.get("x-session-token", "").strip()
    if x_token:
        return x_token
    return cookie_token


def current_user(request: Request, session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> sqlite3.Row:
    user = auth_user_from_token(extract_session_token(request, session_token))
    if bool(int(user["force_password_change"] or 0)):
        allowed_paths = {
            "/api/auth/me",
            "/api/auth/logout",
            "/api/profile/password",
            "/api/profile/password/force",
            "/api/profile/me",
            "/",
        }
        if request.url.path not in allowed_paths:
            raise HTTPException(status_code=403, detail="Требуется обязательная смена пароля")
    return user


def check_rate_limit(username: str, ip: str) -> None:
    with db_conn() as conn:
        record = conn.execute(
            "SELECT attempts, blocked_until FROM auth_attempts WHERE username = ? AND ip_address = ?",
            (username, ip),
        ).fetchone()

    if record and record["blocked_until"]:
        blocked_until = datetime.fromisoformat(record["blocked_until"])
        if blocked_until > now_utc():
            raise HTTPException(status_code=429, detail="Слишком много попыток. Попробуйте позже.")


def register_failed_attempt(username: str, ip: str) -> None:
    failed_limit = get_int_setting("failed_limit")
    block_minutes = get_int_setting("block_minutes")
    with db_conn() as conn:
        record = conn.execute(
            "SELECT attempts FROM auth_attempts WHERE username = ? AND ip_address = ?",
            (username, ip),
        ).fetchone()
        attempts = 1 if not record else int(record["attempts"]) + 1
        blocked = None
        if attempts >= failed_limit:
            blocked = (now_utc() + timedelta(minutes=block_minutes)).isoformat()
            attempts = 0

        conn.execute(
            """
            INSERT INTO auth_attempts (username, ip_address, attempts, blocked_until, last_attempt_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(username, ip_address) DO UPDATE SET
                attempts=excluded.attempts,
                blocked_until=excluded.blocked_until,
                last_attempt_at=excluded.last_attempt_at
            """,
            (username, ip, attempts, blocked, now_utc().isoformat()),
        )


def clear_failed_attempts(username: str, ip: str) -> None:
    with db_conn() as conn:
        conn.execute("DELETE FROM auth_attempts WHERE username = ? AND ip_address = ?", (username, ip))
