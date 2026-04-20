from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from app.core.db import db_conn, now_utc
from app.core.dlp import analyze_texts


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _setting_int(conn, key: str, default: int) -> int:
    row = conn.execute("SELECT value FROM security_settings WHERE key = ?", (key,)).fetchone()
    if not row:
        return default
    try:
        return int(str(row["value"]).strip())
    except ValueError:
        return default


def _setting_bool(conn, key: str, default: bool) -> bool:
    row = conn.execute("SELECT value FROM security_settings WHERE key = ?", (key,)).fetchone()
    if not row:
        return default
    return str(row["value"]).strip() == "1"


def _audit(conn, user_id: int | None, action: str, details: dict, ip: str | None = None) -> None:
    conn.execute(
        """
        INSERT INTO audit_logs (user_id, action, details, ip_address, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, action, json.dumps(details, ensure_ascii=False), ip or "unknown", now_utc().isoformat()),
    )


def _admin_ids(conn) -> list[int]:
    rows = conn.execute("SELECT id FROM users WHERE role = 'admin' AND is_active = 1").fetchall()
    return [int(r["id"]) for r in rows]


def _notify_admins(conn, kind: str, title: str, message: str, payload: dict | None = None, dedupe_key: str | None = None) -> None:
    for admin_id in _admin_ids(conn):
        conn.execute(
            """
            INSERT OR IGNORE INTO notifications (user_id, kind, title, message, payload, dedupe_key, is_read, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                admin_id,
                kind,
                title,
                message,
                json.dumps(payload or {}, ensure_ascii=False),
                dedupe_key,
                now_utc().isoformat(),
            ),
        )


def register_security_incident(
    conn,
    *,
    incident_key: str,
    incident_type: str,
    severity: str,
    message: str,
    user_id: int | None = None,
    username: str | None = None,
    ip_address: str | None = None,
    metadata: dict | None = None,
) -> bool:
    inserted = conn.execute(
        """
        INSERT OR IGNORE INTO security_incidents (
            user_id, username, incident_key, incident_type, severity, message, ip_address, metadata, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            username,
            incident_key,
            incident_type,
            severity,
            message,
            ip_address or "",
            json.dumps(metadata or {}, ensure_ascii=False),
            now_utc().isoformat(),
        ),
    )
    if int(inserted.rowcount or 0) == 0:
        return False
    _audit(
        conn,
        user_id,
        "SECURITY_INCIDENT_FLAGGED",
        {
            "incident_key": incident_key,
            "incident_type": incident_type,
            "severity": severity,
            "message": message,
            "username": username or "",
            "ip": ip_address or "",
        },
        ip_address,
    )
    _notify_admins(
        conn,
        "security_incident",
        "Инцидент безопасности",
        message,
        {"incident_key": incident_key, "incident_type": incident_type, "severity": severity},
        dedupe_key=f"incident_notify_{incident_key}",
    )
    return True


def _log_monitor_decision(
    conn,
    *,
    user_id: int | None,
    action: str,
    resource_type: str,
    resource_id: str | None,
    decision: str,
    severity: str,
    reason: str,
    details: dict,
    ip_address: str | None,
) -> None:
    conn.execute(
        """
        INSERT INTO security_monitor_log (
            user_id, action, resource_type, resource_id, decision, severity, reason, details, ip_address, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            action,
            resource_type,
            resource_id or "",
            decision,
            severity,
            reason,
            json.dumps(details, ensure_ascii=False),
            ip_address or "",
            now_utc().isoformat(),
        ),
    )


def enforce_security_monitor(
    *,
    user: dict,
    action: str,
    resource_type: str,
    resource_id: str | None,
    ip_address: str | None,
    content_texts: list[str] | None = None,
    metadata: dict | None = None,
) -> dict:
    """
    Централизованная проверка действия пользователя.
    Возвращает словарь с полями decision/warnings/score/findings.
    """
    with db_conn() as conn:
        monitor_enforce = _setting_bool(conn, "monitor_enforce_mode", True)
        warn_score = _setting_int(conn, "dlp_warn_score", 40)
        block_score = _setting_int(conn, "dlp_block_score", 80)

        dlp_result = analyze_texts(content_texts or [], warn_threshold=warn_score, block_threshold=block_score)
        decision = dlp_result["decision"]
        findings = dlp_result["findings"]
        score = int(dlp_result["score"] or 0)
        warnings: list[str] = []

        reason = "policy_allow"
        severity = "low"
        if decision == "warn":
            reason = "dlp_warn"
            severity = "medium"
            warnings.append("Найдены потенциально чувствительные данные в тексте.")
        elif decision == "deny":
            reason = "dlp_deny"
            severity = "high"

        details = {
            "score": score,
            "findings_count": len(findings),
            "findings": findings[:10],
            "metadata": metadata or {},
        }
        _log_monitor_decision(
            conn,
            user_id=int(user["id"]) if user else None,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            decision=decision,
            severity=severity,
            reason=reason,
            details=details,
            ip_address=ip_address,
        )
        _audit(
            conn,
            int(user["id"]) if user else None,
            f"SEC_MONITOR_{decision.upper()}",
            {"action": action, "resource_type": resource_type, "resource_id": resource_id, **details},
            ip_address,
        )

        if decision == "deny":
            incident_key = f"dlp:{int(user['id']) if user else 0}:{action}:{now_utc().strftime('%Y%m%d%H')}"
            register_security_incident(
                conn,
                incident_key=incident_key,
                incident_type="dlp_violation",
                severity="high",
                message=f"Заблокировано действие {action}: обнаружены чувствительные данные.",
                user_id=int(user["id"]) if user else None,
                username=user["username"] if user else "",
                ip_address=ip_address,
                metadata={"resource_type": resource_type, "resource_id": resource_id, "findings": findings[:10]},
            )
            if monitor_enforce:
                raise HTTPException(status_code=403, detail="Действие заблокировано монитором безопасности (DLP-политика)")

        return {
            "decision": decision,
            "warnings": warnings,
            "score": score,
            "findings": findings,
        }


def process_ids_rules(conn, now_dt: datetime) -> int:
    """
    IDS-lite: корреляция журналов и автоматические реакции.
    Возвращает число новых инцидентов.
    """
    created = 0
    since_10m = (now_dt - timedelta(minutes=10)).isoformat()
    since_20m = (now_dt - timedelta(minutes=20)).isoformat()
    bucket_hour = now_dt.strftime("%Y%m%d%H")

    brute_rows = conn.execute(
        """
        SELECT json_extract(details, '$.username') AS username, ip_address, COUNT(*) AS cnt
        FROM audit_logs
        WHERE action = 'LOGIN_FAILED'
          AND created_at >= ?
        GROUP BY json_extract(details, '$.username'), ip_address
        HAVING COUNT(*) >= 5
        """,
        (since_10m,),
    ).fetchall()
    for row in brute_rows:
        username = (row["username"] or "").strip().strip('"')
        ip = row["ip_address"] or ""
        key = f"ids:bruteforce:{username}:{ip}:{bucket_hour}"
        inserted = register_security_incident(
            conn,
            incident_key=key,
            incident_type="ids_bruteforce_pattern",
            severity="high",
            message=f"IDS: подозрение на перебор пароля для {username} с IP {ip}",
            username=username,
            ip_address=ip,
            metadata={"failed_attempts_10m": int(row["cnt"] or 0)},
        )
        if inserted:
            created += 1
            if username:
                blocked_until = (now_dt + timedelta(minutes=30)).isoformat()
                conn.execute(
                    """
                    INSERT INTO auth_attempts (username, ip_address, attempts, blocked_until, last_attempt_at)
                    VALUES (?, ?, 0, ?, ?)
                    ON CONFLICT(username, ip_address) DO UPDATE SET
                        attempts = 0,
                        blocked_until = excluded.blocked_until,
                        last_attempt_at = excluded.last_attempt_at
                    """,
                    (username, ip, blocked_until, now_dt.isoformat()),
                )

    deny_rows = conn.execute(
        """
        SELECT user_id, COUNT(*) AS cnt
        FROM security_monitor_log
        WHERE decision = 'deny'
          AND created_at >= ?
        GROUP BY user_id
        HAVING COUNT(*) >= 3
        """,
        (since_20m,),
    ).fetchall()
    for row in deny_rows:
        user_id = int(row["user_id"] or 0)
        if user_id <= 0:
            continue
        user_row = conn.execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone()
        username = user_row["username"] if user_row else f"user-{user_id}"
        key = f"ids:deny_flood:{user_id}:{bucket_hour}"
        inserted = register_security_incident(
            conn,
            incident_key=key,
            incident_type="ids_policy_violation_flood",
            severity="medium",
            message=f"IDS: у пользователя {username} серия блокировок политик безопасности.",
            user_id=user_id,
            username=username,
            metadata={"deny_events_20m": int(row["cnt"] or 0)},
        )
        if inserted:
            created += 1
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
            _audit(
                conn,
                None,
                "OFFBOARDING_SESSIONS_REVOKED",
                {"target_user_id": user_id, "reason": "ids_policy_violation_flood", "auto": True},
                "system",
            )

    return created


def security_monitor_summary() -> dict:
    with db_conn() as conn:
        since = (now_utc() - timedelta(days=1)).isoformat()
        rows = conn.execute(
            """
            SELECT decision, COUNT(*) AS cnt
            FROM security_monitor_log
            WHERE created_at >= ?
            GROUP BY decision
            """,
            (since,),
        ).fetchall()
        decisions = {r["decision"]: int(r["cnt"] or 0) for r in rows}
        top_reasons = conn.execute(
            """
            SELECT reason, COUNT(*) AS cnt
            FROM security_monitor_log
            WHERE created_at >= ?
            GROUP BY reason
            ORDER BY cnt DESC, reason
            LIMIT 5
            """,
            (since,),
        ).fetchall()
        incidents_24h = conn.execute(
            "SELECT COUNT(*) AS cnt FROM security_incidents WHERE created_at >= ?",
            (since,),
        ).fetchone()["cnt"]
    return {
        "period": "24h",
        "allow": decisions.get("allow", 0),
        "warn": decisions.get("warn", 0),
        "deny": decisions.get("deny", 0),
        "incidents_24h": int(incidents_24h or 0),
        "top_reasons": [{"reason": r["reason"] or "unknown", "count": int(r["cnt"] or 0)} for r in top_reasons],
    }
