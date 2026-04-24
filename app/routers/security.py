import json

from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, Request

from app.core.auth import audit_log, current_user, extract_session_token, require_admin
from app.core.automation import process_all_automations
from app.core.crypto import token_hash
from app.core.db import SESSION_COOKIE, db_conn
from app.core.integrity import get_integrity_history, get_integrity_status, rebuild_integrity_baseline, run_integrity_check
from app.core.security import get_security_settings, update_security_settings
from app.core.security_audit import generate_security_audit_report, get_latest_security_audit_report
from app.core.security_monitor import security_monitor_summary
from app.core.threat_intel import (
    ThreatFeedError,
    feed_preview,
    import_local_bdu_feed,
    list_threat_feeds,
    update_threat_feeds,
)
from app.schemas import SecurityBduImportPayload, SecurityFeedUpdatePayload, SecuritySettingsPayload

router = APIRouter(tags=["security"])


@router.get("/api/security/settings")
def get_settings(user=Depends(current_user)) -> dict:
    require_admin(user)
    return {"settings": get_security_settings()}


@router.patch("/api/security/settings")
def patch_settings(payload: SecuritySettingsPayload, request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)
    raw = payload.model_dump(exclude_none=True)

    if "dlp_warn_score" in raw and "dlp_block_score" in raw:
        if int(raw["dlp_warn_score"]) >= int(raw["dlp_block_score"]):
            raise HTTPException(status_code=400, detail="Порог предупреждения DLP должен быть меньше порога блокировки")

    force_all_requested = bool(raw.get("force_password_change_all") is True)
    normalized = {
        key: ("1" if value is True else "0" if value is False else str(value))
        for key, value in raw.items()
    }
    normalized["single_session_per_user"] = "0"
    if force_all_requested:
        # Это одноразовое действие: после применения сбрасываем флаг обратно в 0.
        normalized["force_password_change_all"] = "0"
    before = get_security_settings()
    settings = update_security_settings(normalized)

    with db_conn() as conn:
        forced_users = 0
        if force_all_requested:
            updated = conn.execute("UPDATE users SET force_password_change = 1, updated_at = datetime('now') WHERE is_active = 1")
            forced_users = int(updated.rowcount or 0)
        conn.execute(
            """
            INSERT INTO security_config_history (actor_user_id, changed_keys, before_json, after_json, created_at)
            VALUES (?, ?, ?, ?, datetime('now'))
            """,
            (
                int(user["id"]),
                json.dumps(sorted(normalized.keys()), ensure_ascii=False),
                json.dumps({k: before.get(k) for k in normalized.keys()}, ensure_ascii=False),
                json.dumps({k: settings.get(k) for k in normalized.keys()}, ensure_ascii=False),
            ),
        )

    audit_log(
        user["id"],
        "SECURITY_SETTINGS_UPDATED",
        {**normalized, "force_password_change_users": forced_users if force_all_requested else 0},
        request.client.host if request.client else None,
    )
    return {"settings": settings}


@router.get("/api/security/attempts")
def list_attempts(user=Depends(current_user)) -> dict:
    require_admin(user)
    process_all_automations()
    with db_conn() as conn:
        rows = conn.execute(
            """
            SELECT a.username, a.ip_address, a.attempts, a.blocked_until, a.last_attempt_at, u.id AS user_id, u.full_name
            FROM auth_attempts a
            LEFT JOIN users u ON u.username = a.username
            ORDER BY last_attempt_at DESC
            LIMIT 200
            """
        ).fetchall()
    return {
        "items": [
            {
                "username": r["username"],
                "user_id": r["user_id"],
                "full_name": r["full_name"] or "",
                "ip_address": r["ip_address"],
                "attempts": r["attempts"],
                "blocked_until": r["blocked_until"],
                "last_attempt_at": r["last_attempt_at"],
            }
            for r in rows
        ]
    }


@router.delete("/api/security/attempts")
def clear_attempts(request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)
    with db_conn() as conn:
        conn.execute("DELETE FROM auth_attempts")
    audit_log(user["id"], "SECURITY_ATTEMPTS_CLEARED", {}, request.client.host if request.client else None)
    process_all_automations()
    return {"message": "Попытки входа очищены"}


@router.delete("/api/security/attempts/user/{user_id}")
def clear_attempts_for_user(user_id: int, request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)
    with db_conn() as conn:
        user_row = conn.execute(
            "SELECT id, username, full_name FROM users WHERE id = ?",
            (int(user_id),),
        ).fetchone()
        if not user_row:
            raise HTTPException(status_code=404, detail="Пользователь не найден")
        deleted = conn.execute(
            "DELETE FROM auth_attempts WHERE username = ?",
            (user_row["username"],),
        )
        cleared = int(deleted.rowcount or 0)
    audit_log(
        user["id"],
        "SECURITY_ATTEMPTS_CLEARED_USER",
        {"target_user_id": int(user_row["id"]), "target_username": user_row["username"], "cleared": cleared},
        request.client.host if request.client else None,
    )
    process_all_automations()
    return {"message": "Попытки входа пользователя очищены", "cleared": cleared}


@router.get("/api/security/sessions")
def list_sessions(
    request: Request,
    session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    user=Depends(current_user),
) -> dict:
    process_all_automations()
    current_hash = token_hash(extract_session_token(request, session_token) or "")
    with db_conn() as conn:
        rows = conn.execute(
            """
            SELECT s.token_hash, s.created_at, s.expires_at, s.user_id, s.device_id, s.ip_address, s.user_agent, u.username, u.full_name
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.user_id = ?
            ORDER BY s.created_at DESC
            LIMIT 100
            """,
            (user["id"],),
        ).fetchall()
    return {
        "items": [
            {
                "session_id": r["token_hash"],
                "user_id": r["user_id"],
                "created_at": r["created_at"],
                "expires_at": r["expires_at"],
                "username": r["username"],
                "full_name": r["full_name"],
                "device_id": r["device_id"] or "",
                "ip_address": r["ip_address"] or "",
                "user_agent": r["user_agent"] or "",
                "is_current": bool(current_hash and current_hash == r["token_hash"]),
            }
            for r in rows
        ]
    }


@router.delete("/api/security/sessions/{session_hash}")
def revoke_session(session_hash: str, request: Request, user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        owned = conn.execute(
            "SELECT user_id FROM sessions WHERE token_hash = ?",
            (session_hash,),
        ).fetchone()
        if not owned:
            raise HTTPException(status_code=404, detail="Сессия не найдена")
        if int(owned["user_id"]) != int(user["id"]):
            raise HTTPException(status_code=403, detail="Можно отзывать только свои сессии")
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (session_hash,))
    audit_log(user["id"], "SESSION_REVOKED", {"session_hash": session_hash, "scope": "self"}, request.client.host if request.client else None)
    process_all_automations()
    return {"message": "Сессия отозвана"}


@router.delete("/api/security/sessions")
def revoke_other_sessions(
    request: Request,
    session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    user=Depends(current_user),
) -> dict:
    current_hash = token_hash(extract_session_token(request, session_token) or "")
    if not current_hash:
        raise HTTPException(status_code=401, detail="Не удалось определить текущую сессию")
    with db_conn() as conn:
        deleted = conn.execute(
            "DELETE FROM sessions WHERE user_id = ? AND token_hash <> ?",
            (int(user["id"]), current_hash),
        )
        removed = int(deleted.rowcount or 0)
    audit_log(
        user["id"],
        "SESSION_REVOKED",
        {"scope": "all_except_current", "sessions_revoked": removed},
        request.client.host if request.client else None,
    )
    process_all_automations()
    return {"message": "Другие сессии завершены", "removed": removed}


@router.get("/api/security/incidents")
def list_incidents(user=Depends(current_user)) -> dict:
    require_admin(user)
    process_all_automations()
    with db_conn() as conn:
        rows = conn.execute(
            """
            SELECT
                si.id,
                si.user_id,
                si.username,
                si.incident_type,
                si.severity,
                si.message,
                si.ip_address,
                si.metadata,
                si.created_at,
                u.full_name
            FROM security_incidents si
            LEFT JOIN users u ON u.id = si.user_id
            ORDER BY si.id DESC
            LIMIT 200
            """
        ).fetchall()
    return {
        "items": [
            {
                "id": r["id"],
                "user_id": r["user_id"],
                "username": r["username"] or "",
                "full_name": r["full_name"] or "",
                "incident_type": r["incident_type"],
                "severity": r["severity"],
                "message": r["message"],
                "ip_address": r["ip_address"] or "",
                "metadata": r["metadata"] or "{}",
                "created_at": r["created_at"],
            }
            for r in rows
        ]
    }


@router.get("/api/security/monitor/summary")
def monitor_summary(user=Depends(current_user)) -> dict:
    require_admin(user)
    process_all_automations()
    return {"summary": security_monitor_summary()}


@router.get("/api/security/threat-feeds")
def get_threat_feeds(user=Depends(current_user)) -> dict:
    require_admin(user)
    process_all_automations()
    return list_threat_feeds()


@router.post("/api/security/threat-feeds/update")
def refresh_threat_feeds(payload: SecurityFeedUpdatePayload, request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)
    result = update_threat_feeds(include_remote=bool(payload.include_remote))
    audit_log(
        user["id"],
        "THREAT_FEEDS_UPDATED",
        {"include_remote": bool(payload.include_remote), "results": result.get("results", [])},
        request.client.host if request.client else None,
    )
    return result


@router.post("/api/security/threat-feeds/bdu/import")
def bdu_import(payload: SecurityBduImportPayload, request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)
    try:
        parsed = json.loads(payload.payload_json)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"Некорректный JSON: {exc}") from exc
    try:
        result = import_local_bdu_feed(parsed)
    except ThreatFeedError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    audit_log(user["id"], "THREAT_BDU_IMPORTED", {"source": "bdu_fstec"}, request.client.host if request.client else None)
    return result


@router.get("/api/security/threat-feeds/preview")
def preview_threat_feed(
    source: str = Query(min_length=2, max_length=40),
    limit: int = Query(default=30, ge=1, le=200),
    user=Depends(current_user),
) -> dict:
    require_admin(user)
    try:
        return feed_preview(source, limit=limit)
    except ThreatFeedError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/security/integrity/status")
def integrity_status(user=Depends(current_user)) -> dict:
    require_admin(user)
    process_all_automations()
    return get_integrity_status(limit=120)


@router.get("/api/security/integrity/history")
def integrity_history(limit: int = Query(default=200, ge=10, le=1000), user=Depends(current_user)) -> dict:
    require_admin(user)
    return {"items": get_integrity_history(limit=limit)}


@router.post("/api/security/integrity/check")
def integrity_check(request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)
    result = run_integrity_check(source="manual")
    audit_log(
        user["id"],
        "INTEGRITY_CHECK_RUN",
        {"summary": result.get("summary", {})},
        request.client.host if request.client else None,
    )
    return result


@router.post("/api/security/integrity/rebuild")
def integrity_rebuild(request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)
    result = rebuild_integrity_baseline()
    audit_log(
        user["id"],
        "INTEGRITY_BASELINE_REBUILT",
        {"tracked_files": result.get("tracked_files", 0)},
        request.client.host if request.client else None,
    )
    return result


@router.post("/api/security/audit-report/generate")
def security_audit_generate(request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)
    result = generate_security_audit_report(report_type="manual")
    audit_log(user["id"], "SECURITY_AUDIT_REPORT_GENERATED", {}, request.client.host if request.client else None)
    return result


@router.get("/api/security/audit-report/latest")
def security_audit_latest(user=Depends(current_user)) -> dict:
    require_admin(user)
    report = get_latest_security_audit_report()
    return {"item": report}
