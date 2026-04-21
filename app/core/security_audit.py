from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from app.core.db import db_conn, now_utc
from app.core.integrity import get_integrity_status
from app.core.security import get_security_settings
from app.core.threat_intel import ThreatFeedError, feed_preview, list_threat_feeds

AUTO_LAST_REPORT_KEY = "security_audit_last_auto_report_at"
AUTO_LAST_ATTEMPT_KEY = "security_audit_last_auto_report_attempt_at"
AUTO_INTERVAL_DAYS = 7
AUTO_ATTEMPT_COOLDOWN_HOURS = 6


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


def _collect_metrics(window_days: int = 7) -> dict:
    since = (now_utc() - timedelta(days=window_days)).isoformat()
    with db_conn() as conn:
        login_success = int(
            conn.execute(
                "SELECT COUNT(*) AS cnt FROM audit_logs WHERE action = 'LOGIN_SUCCESS' AND created_at >= ?",
                (since,),
            ).fetchone()["cnt"]
            or 0
        )
        login_failed = int(
            conn.execute(
                "SELECT COUNT(*) AS cnt FROM audit_logs WHERE action = 'LOGIN_FAILED' AND created_at >= ?",
                (since,),
            ).fetchone()["cnt"]
            or 0
        )
        password_changes = int(
            conn.execute(
                "SELECT COUNT(*) AS cnt FROM audit_logs WHERE action = 'PASSWORD_CHANGED' AND created_at >= ?",
                (since,),
            ).fetchone()["cnt"]
            or 0
        )
        incidents = int(
            conn.execute(
                "SELECT COUNT(*) AS cnt FROM security_incidents WHERE created_at >= ?",
                (since,),
            ).fetchone()["cnt"]
            or 0
        )
        monitor_warn = int(
            conn.execute(
                "SELECT COUNT(*) AS cnt FROM security_monitor_log WHERE decision = 'warn' AND created_at >= ?",
                (since,),
            ).fetchone()["cnt"]
            or 0
        )
        monitor_deny = int(
            conn.execute(
                "SELECT COUNT(*) AS cnt FROM security_monitor_log WHERE decision = 'deny' AND created_at >= ?",
                (since,),
            ).fetchone()["cnt"]
            or 0
        )
        active_sessions = int(
            conn.execute(
                "SELECT COUNT(*) AS cnt FROM sessions WHERE expires_at >= ?",
                (now_utc().isoformat(),),
            ).fetchone()["cnt"]
            or 0
        )

    return {
        "window_days": window_days,
        "login_success": login_success,
        "login_failed": login_failed,
        "password_changes": password_changes,
        "incidents": incidents,
        "monitor_warn": monitor_warn,
        "monitor_deny": monitor_deny,
        "active_sessions": active_sessions,
    }


def _collect_cve_snapshot(limit: int = 8) -> dict:
    try:
        raw = feed_preview("cve", limit=limit)
    except ThreatFeedError as exc:
        return {"items": [], "error": str(exc)}
    items: list[dict] = []
    for row in raw.get("items", []) or []:
        if not isinstance(row, dict):
            continue
        items.append(
            {
                "cve": row.get("cveID") or row.get("cve") or row.get("id") or "",
                "vendor": row.get("vendorProject") or "",
                "product": row.get("product") or "",
                "due_date": row.get("dueDate") or "",
                "ransomware": row.get("knownRansomwareCampaignUse") or "",
            }
        )
    return {"items": items, "error": ""}


def _build_recommendations(metrics: dict, settings: dict[str, str], feeds: dict, integrity: dict, cve_snapshot: dict) -> list[str]:
    recs: list[str] = []

    min_len = int(settings.get("password_min_length", "8") or "8")
    if min_len < 10:
        recs.append("Увеличить минимальную длину пароля до 10+ символов для усиления политики паролей.")

    if settings.get("password_require_upper", "1") != "1" or settings.get("password_require_digit", "1") != "1":
        recs.append("Сохранить обязательные требования к заглавной букве и цифре в пароле для всех учетных записей.")

    if settings.get("single_session_per_user", "1") != "1":
        recs.append("Включить режим одной активной сессии на пользователя для снижения риска параллельного доступа.")

    if settings.get("monitor_enforce_mode", "1") != "1":
        recs.append("Включить режим жесткого применения Security Monitor, чтобы блокировки DLP применялись автоматически.")

    if metrics["login_failed"] >= max(10, metrics["login_success"]):
        recs.append("Зафиксирован повышенный уровень неуспешных входов: проверьте политику блокировок и инциденты по подбору пароля.")

    if metrics["monitor_deny"] > 0:
        recs.append("Есть заблокированные операции DLP: проведите разбор ложных срабатываний и уточните политики публикаций.")

    if metrics["incidents"] > 0:
        recs.append("За последние 7 дней есть инциденты ИБ: сформируйте план корректирующих действий и назначьте ответственных.")

    stale_sources = []
    for item in feeds.get("items", []):
        if item.get("last_error"):
            stale_sources.append(item.get("title") or item.get("source"))
            continue
        dt = _parse_dt(item.get("last_success_at"))
        if not dt or dt < now_utc() - timedelta(days=8):
            stale_sources.append(item.get("title") or item.get("source"))
    if stale_sources:
        recs.append(
            "Нужно обновить базы угроз: " + ", ".join(stale_sources[:4]) + "."
        )

    cve_items = cve_snapshot.get("items") or []
    if cve_items:
        recs.append(
            f"Проверьте релевантность {len(cve_items)} свежих CVE из локальной базы угроз для ваших активов и запланируйте патч-мероприятия."
        )
    elif cve_snapshot.get("error"):
        recs.append("Не удалось получить предпоказ CVE: проверьте локальную копию базы угроз.")

    changed = int(integrity.get("summary", {}).get("changed", 0) or 0)
    missing = int(integrity.get("summary", {}).get("missing", 0) or 0)
    if changed or missing:
        recs.append("Проверка целостности обнаружила изменения/пропажу файлов: проверьте результаты и обновите эталон только после верификации.")

    if not recs:
        recs.append("Критичных отклонений не обнаружено. Поддерживайте текущий режим мониторинга и еженедельных проверок.")

    return recs


def generate_security_audit_report(*, report_type: str = "manual") -> dict:
    settings = get_security_settings()
    metrics = _collect_metrics(window_days=7)
    feeds = list_threat_feeds()
    integrity = get_integrity_status(limit=20)
    cve_snapshot = _collect_cve_snapshot(limit=8)
    recommendations = _build_recommendations(metrics, settings, feeds, integrity, cve_snapshot)

    report = {
        "generated_at": now_utc().isoformat(),
        "report_type": report_type,
        "metrics": metrics,
        "settings_snapshot": {
            "password_min_length": settings.get("password_min_length", "8"),
            "password_require_upper": settings.get("password_require_upper", "1"),
            "password_require_digit": settings.get("password_require_digit", "1"),
            "session_hours": settings.get("session_hours", "8"),
            "failed_limit": settings.get("failed_limit", "6"),
            "block_minutes": settings.get("block_minutes", "15"),
            "single_session_per_user": settings.get("single_session_per_user", "1"),
            "monitor_enforce_mode": settings.get("monitor_enforce_mode", "1"),
        },
        "threat_feeds": feeds,
        "cve_snapshot": cve_snapshot,
        "integrity": integrity,
        "recommendations": recommendations,
    }

    summary = (
        f"ИБ-сводка: входы ok={metrics['login_success']}, fail={metrics['login_failed']}, "
        f"инциденты={metrics['incidents']}, DLP deny={metrics['monitor_deny']}, "
        f"целостность changed={integrity.get('summary', {}).get('changed', 0)}"
    )

    with db_conn() as conn:
        conn.execute(
            """
            INSERT INTO security_audit_reports (report_type, summary, report_json, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (report_type, summary, json.dumps(report, ensure_ascii=False), now_utc().isoformat()),
        )

    return {"summary": summary, "report": report}


def get_latest_security_audit_report() -> dict | None:
    with db_conn() as conn:
        row = conn.execute(
            """
            SELECT id, report_type, summary, report_json, created_at
            FROM security_audit_reports
            WHERE report_type IN ('manual', 'auto')
            ORDER BY id DESC
            LIMIT 1
            """
        ).fetchone()
    if not row:
        return None
    try:
        report_json = json.loads(row["report_json"] or "{}")
    except json.JSONDecodeError:
        report_json = {}
    return {
        "id": int(row["id"]),
        "report_type": row["report_type"],
        "summary": row["summary"],
        "report": report_json,
        "created_at": row["created_at"],
    }


def auto_generate_security_audit_if_due(now_dt: datetime | None = None) -> dict:
    now_dt = now_dt or now_utc()
    with db_conn() as conn:
        last_report_row = conn.execute("SELECT value FROM automation_state WHERE key = ?", (AUTO_LAST_REPORT_KEY,)).fetchone()
        last_attempt_row = conn.execute("SELECT value FROM automation_state WHERE key = ?", (AUTO_LAST_ATTEMPT_KEY,)).fetchone()
        last_report = _parse_dt(last_report_row["value"] if last_report_row else None)
        last_attempt = _parse_dt(last_attempt_row["value"] if last_attempt_row else None)

        if last_attempt and last_attempt > now_dt - timedelta(hours=AUTO_ATTEMPT_COOLDOWN_HOURS):
            return {"ran": False, "reason": "cooldown"}
        if last_report and last_report > now_dt - timedelta(days=AUTO_INTERVAL_DAYS):
            return {"ran": False, "reason": "fresh"}

        conn.execute(
            """
            INSERT INTO automation_state (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (AUTO_LAST_ATTEMPT_KEY, now_dt.isoformat(), now_dt.isoformat()),
        )

    generated = generate_security_audit_report(report_type="auto")

    with db_conn() as conn:
        conn.execute(
            """
            INSERT INTO automation_state (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (AUTO_LAST_REPORT_KEY, now_dt.isoformat(), now_dt.isoformat()),
        )

    return {"ran": True, "result": generated}
