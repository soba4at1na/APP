from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from app.core.db import db_conn

DEFAULT_SECURITY_SETTINGS: dict[str, str] = {
    "password_min_length": "8",
    "password_require_upper": "1",
    "password_require_digit": "1",
    "session_hours": "8",
    "failed_limit": "6",
    "block_minutes": "15",
    "login_window_start_hour": "0",
    "login_window_end_hour": "23",
    "single_session_per_user": "0",
    "monitor_enforce_mode": "1",
    "dlp_warn_score": "30",
    "dlp_block_score": "70",
    "force_password_change_all": "0",
}


def ensure_security_settings_seeded() -> None:
    with db_conn() as conn:
        for key, value in DEFAULT_SECURITY_SETTINGS.items():
            conn.execute(
                """
                INSERT INTO security_settings (key, value, updated_at)
                VALUES (?, ?, datetime('now'))
                ON CONFLICT(key) DO NOTHING
                """,
                (key, value),
            )
        # Мягкая миграция: ранее стартовое окно было 06:00, переводим дефолт на 00:00.
        row = conn.execute("SELECT value FROM security_settings WHERE key = 'login_window_start_hour'").fetchone()
        if row and str(row["value"]).strip() == "6":
            conn.execute("UPDATE security_settings SET value = '0', updated_at = datetime('now') WHERE key = 'login_window_start_hour'")
        # Если остались старые стандартные DLP-пороги, ужесточаем до новых базовых значений.
        warn_row = conn.execute("SELECT value FROM security_settings WHERE key = 'dlp_warn_score'").fetchone()
        block_row = conn.execute("SELECT value FROM security_settings WHERE key = 'dlp_block_score'").fetchone()
        if warn_row and block_row:
            warn_value = str(warn_row["value"]).strip()
            block_value = str(block_row["value"]).strip()
            if warn_value == "40" and block_value == "80":
                conn.execute("UPDATE security_settings SET value = '30', updated_at = datetime('now') WHERE key = 'dlp_warn_score'")
                conn.execute("UPDATE security_settings SET value = '70', updated_at = datetime('now') WHERE key = 'dlp_block_score'")
        # В проекте отключена политика "одна сессия", чтобы поддерживать вход с нескольких устройств.
        single_row = conn.execute("SELECT value FROM security_settings WHERE key = 'single_session_per_user'").fetchone()
        if single_row and str(single_row["value"]).strip() != "0":
            conn.execute("UPDATE security_settings SET value = '0', updated_at = datetime('now') WHERE key = 'single_session_per_user'")


def get_security_settings() -> dict[str, str]:
    with db_conn() as conn:
        rows = conn.execute("SELECT key, value FROM security_settings").fetchall()
    data = {row["key"]: row["value"] for row in rows}
    for key, value in DEFAULT_SECURITY_SETTINGS.items():
        data.setdefault(key, value)
    return data


def get_int_setting(key: str) -> int:
    raw = get_security_settings().get(key, DEFAULT_SECURITY_SETTINGS[key])
    try:
        return int(raw)
    except ValueError:
        return int(DEFAULT_SECURITY_SETTINGS[key])


def get_bool_setting(key: str) -> bool:
    return get_security_settings().get(key, DEFAULT_SECURITY_SETTINGS[key]) == "1"


def validate_password_policy(password: str) -> None:
    settings = get_security_settings()
    min_len = int(settings.get("password_min_length", "8"))
    req_upper = settings.get("password_require_upper", "1") == "1"
    req_digit = settings.get("password_require_digit", "1") == "1"

    if len(password) < min_len:
        raise HTTPException(status_code=400, detail=f"Пароль должен быть не короче {min_len} символов")
    if req_upper and not any(ch.isupper() for ch in password):
        raise HTTPException(status_code=400, detail="Пароль должен содержать заглавную букву")
    if req_digit and not any(ch.isdigit() for ch in password):
        raise HTTPException(status_code=400, detail="Пароль должен содержать цифру")


def update_security_settings(payload: dict[str, Any]) -> dict[str, str]:
    allowed = set(DEFAULT_SECURITY_SETTINGS.keys())
    with db_conn() as conn:
        for key, value in payload.items():
            if key not in allowed or value is None:
                continue
            conn.execute(
                """
                INSERT INTO security_settings (key, value, updated_at)
                VALUES (?, ?, datetime('now'))
                ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
                """,
                (key, str(value)),
            )
    return get_security_settings()
