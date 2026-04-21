from datetime import timedelta
from datetime import timezone

from fastapi import APIRouter, Cookie, HTTPException, Request, Response

from app.core.automation import flag_failed_login_incident, flag_unusual_login_incidents, process_all_automations
from app.core.auth import (
    audit_log,
    auth_user_from_token,
    check_rate_limit,
    clear_failed_attempts,
    extract_session_token,
    register_failed_attempt,
    user_dict,
)
from app.core.crypto import create_token, token_hash, verify_password
from app.core.db import SESSION_COOKIE, db_conn, now_utc
from app.core.security import get_bool_setting, get_int_setting
from app.schemas import LoginPayload

router = APIRouter(prefix="/api/auth", tags=["auth"])
ORENBURG_TZ = timezone(timedelta(hours=5))


def _within_login_window(hour_local: int, start_hour: int, end_hour: int) -> bool:
    if start_hour <= end_hour:
        return start_hour <= hour_local <= end_hour
    return hour_local >= start_hour or hour_local <= end_hour


def _device_id_from_request(request: Request, ip: str, username: str) -> str:
    raw = (request.headers.get("x-device-id") or "").strip()
    if raw:
        return raw[:120]
    ua = (request.headers.get("user-agent") or "").strip()
    return token_hash(f"{username}|{ip}|{ua}")[:32]


@router.post("/login")
def login(payload: LoginPayload, request: Request, response: Response) -> dict:
    ip = request.client.host if request.client else "unknown"
    username = payload.username.strip().lower()
    user_agent = (request.headers.get("user-agent") or "").strip()[:400]
    check_rate_limit(username, ip)

    with db_conn() as conn:
        user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()

    if not user or user["is_active"] != 1 or not verify_password(payload.password, user["password_hash"], user["password_salt"]):
        register_failed_attempt(username, ip)
        flag_failed_login_incident(username, ip)
        audit_log(None, "LOGIN_FAILED", {"username": username}, ip)

        raise HTTPException(status_code=401, detail="Неверный логин или пароль")

    clear_failed_attempts(username, ip)
    token = create_token()
    session_hours = get_int_setting("session_hours")
    login_window_start_hour = get_int_setting("login_window_start_hour")
    login_window_end_hour = get_int_setting("login_window_end_hour")
    single_session_per_user = get_bool_setting("single_session_per_user")
    now_dt = now_utc()
    local_hour = now_dt.astimezone(ORENBURG_TZ).hour
    if not _within_login_window(local_hour, login_window_start_hour, login_window_end_hour):
        audit_log(
            int(user["id"]),
            "LOGIN_BLOCKED_WINDOW",
            {
                "username": user["username"],
                "hour_local": local_hour,
                "timezone": "UTC+5",
                "window_start_hour": login_window_start_hour,
                "window_end_hour": login_window_end_hour,
            },
            ip,
        )
        raise HTTPException(status_code=403, detail="Вход временно запрещен политикой времени доступа")

    expires = now_utc() + timedelta(hours=session_hours)
    device_id = _device_id_from_request(request, ip, username)

    revoked_sessions = 0
    with db_conn() as conn:
        if single_session_per_user:
            deleted = conn.execute("DELETE FROM sessions WHERE user_id = ?", (user["id"],))
            revoked_sessions = int(deleted.rowcount or 0)
        conn.execute(
            """
            INSERT INTO sessions (user_id, token_hash, expires_at, created_at, device_id, ip_address, user_agent)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user["id"],
                token_hash(token),
                expires.isoformat(),
                now_utc().isoformat(),
                device_id,
                ip,
                user_agent,
            ),
        )
    if revoked_sessions > 0:
        audit_log(
            int(user["id"]),
            "SESSION_REVOKED",
            {"scope": "single_session_policy", "sessions_revoked": revoked_sessions},
            ip,
        )

    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        httponly=True,
        samesite="lax",
        secure=False,
        max_age=session_hours * 3600,
    )
    flag_unusual_login_incidents(int(user["id"]), str(user["username"]), ip)
    audit_log(user["id"], "LOGIN_SUCCESS", {"username": user["username"]}, ip)
    process_all_automations()
    return {"user": user_dict(user), "session_token": token}


@router.post("/logout")
def logout(request: Request, response: Response, session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> dict:
    token = extract_session_token(request, session_token)
    if token:
        with db_conn() as conn:
            session = conn.execute("SELECT user_id FROM sessions WHERE token_hash = ?", (token_hash(token),)).fetchone()
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash(token),))
        audit_log(session["user_id"] if session else None, "LOGOUT", {}, request.client.host if request.client else None)

    response.delete_cookie(SESSION_COOKIE)
    return {"message": "Вы вышли из системы"}


@router.get("/me")
def me(request: Request, session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> dict:
    user = auth_user_from_token(extract_session_token(request, session_token))
    process_all_automations()
    return {"user": user_dict(user)}
