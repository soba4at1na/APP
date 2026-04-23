import json
from datetime import datetime, timedelta, timezone

from app.core.crypto import sanitize_details
from app.core.db import db_conn, now_utc
from app.core.integrity import auto_integrity_check_if_due
from app.core.security_audit import auto_generate_security_audit_if_due
from app.core.security_monitor import process_ids_rules
from app.core.task_history import record_task_event
from app.core.threat_intel import auto_update_threat_feeds_if_due

DEADLINE_REMINDER_HOURS = 1
UNUSUAL_LOGIN_START_HOUR = 6
UNUSUAL_LOGIN_END_HOUR = 22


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


def _audit(conn, user_id: int | None, action: str, details: dict, ip: str | None = None) -> None:
    conn.execute(
        """
        INSERT INTO audit_logs (user_id, action, details, ip_address, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, action, sanitize_details(details), ip or "system", now_utc().isoformat()),
    )


def _notify(conn, user_id: int, kind: str, title: str, message: str, payload: dict | None = None, dedupe_key: str | None = None) -> None:
    if dedupe_key:
        conn.execute(
            """
            INSERT OR IGNORE INTO notifications (user_id, kind, title, message, payload, dedupe_key, is_read, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                user_id,
                kind,
                title,
                message,
                json.dumps(payload or {}, ensure_ascii=False),
                dedupe_key,
                now_utc().isoformat(),
            ),
        )
        return

    conn.execute(
        """
        INSERT INTO notifications (user_id, kind, title, message, payload, dedupe_key, is_read, created_at)
        VALUES (?, ?, ?, ?, ?, NULL, 0, ?)
        """,
        (
            user_id,
            kind,
            title,
            message,
            json.dumps(payload or {}, ensure_ascii=False),
            now_utc().isoformat(),
        ),
    )


def _get_state(conn, key: str) -> str | None:
    row = conn.execute("SELECT value FROM automation_state WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def _set_state(conn, key: str, value: str) -> None:
    conn.execute(
        """
        INSERT INTO automation_state (key, value, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
        """,
        (key, value, now_utc().isoformat()),
    )


def _admin_ids(conn) -> list[int]:
    rows = conn.execute("SELECT id FROM users WHERE role = 'admin' AND is_active = 1").fetchall()
    return [int(r["id"]) for r in rows]


def _head_user_ids(conn) -> list[int]:
    rows = conn.execute(
        """
        SELECT DISTINCT head_user_id
        FROM org_units
        WHERE head_user_id IS NOT NULL
        """
    ).fetchall()
    return [int(r["head_user_id"]) for r in rows]


def _supervisor_for_user(conn, user_id: int) -> int | None:
    row = conn.execute("SELECT org_unit_id FROM users WHERE id = ?", (user_id,)).fetchone()
    current_unit = int(row["org_unit_id"] or 0) if row else 0
    hops = 0
    while current_unit and hops < 20:
        hops += 1
        unit = conn.execute(
            "SELECT parent_id, head_user_id FROM org_units WHERE id = ?",
            (current_unit,),
        ).fetchone()
        if not unit:
            return None
        head_id = int(unit["head_user_id"] or 0)
        if head_id and head_id != int(user_id):
            return head_id
        current_unit = int(unit["parent_id"] or 0)
    return None


def _process_sla_overdue(conn, now_dt: datetime) -> int:
    rows = conn.execute(
        """
        SELECT id, title, assigned_to, due_date, status
        FROM tasks
        WHERE status IN ('new', 'in_progress', 'pending_review', 'rework')
          AND due_date IS NOT NULL
        """
    ).fetchall()
    changed = 0
    admin_ids = _admin_ids(conn)
    ts = now_dt.isoformat()

    for row in rows:
        due_dt = _parse_dt(row["due_date"])
        if not due_dt or due_dt >= now_dt:
            continue
        task_id = int(row["id"])
        conn.execute(
            """
            UPDATE tasks
            SET status = 'overdue', priority = 'high', sla_escalated_at = COALESCE(sla_escalated_at, ?), updated_at = ?
            WHERE id = ?
            """,
            (ts, ts, task_id),
        )
        record_task_event(
            conn,
            task_id,
            event_type="sla_escalated",
            from_status=str(row["status"] or ""),
            to_status="overdue",
            changed_by=None,
            comment="Автоматическая эскалация по SLA",
            metadata={"due_date": row["due_date"], "source": "automation"},
            created_at=ts,
        )
        changed += 1

        details = {
            "task_id": task_id,
            "title": row["title"],
            "assigned_to": row["assigned_to"],
            "due_date": row["due_date"],
            "from_status": row["status"],
            "to_status": "overdue",
        }
        _audit(conn, None, "TASK_SLA_ESCALATED", details, "system")
        for admin_id in admin_ids:
            _notify(
                conn,
                admin_id,
                "task_overdue",
                "Просроченная задача по SLA",
                f"Задача «{row['title']}» стала просроченной и повышена до высокого приоритета.",
                details,
                dedupe_key=f"task_overdue_{task_id}",
            )

    return changed


def _process_deadline_reminders(conn, now_dt: datetime) -> int:
    rows = conn.execute(
        """
        SELECT id, title, assigned_to, due_date, deadline_reminded_at
        FROM tasks
        WHERE status IN ('new', 'in_progress', 'pending_review', 'rework')
          AND due_date IS NOT NULL
        """
    ).fetchall()

    reminded = 0
    horizon = now_dt + timedelta(hours=DEADLINE_REMINDER_HOURS)
    for row in rows:
        if row["deadline_reminded_at"]:
            continue
        due_dt = _parse_dt(row["due_date"])
        if not due_dt:
            continue
        if not (now_dt <= due_dt <= horizon):
            continue

        task_id = int(row["id"])
        assigned_to = int(row["assigned_to"])
        message = f"По задаче «{row['title']}» дедлайн наступает менее чем через {DEADLINE_REMINDER_HOURS} часов."
        payload = {
            "task_id": task_id,
            "assigned_to": assigned_to,
            "due_date": row["due_date"],
        }
        _notify(
            conn,
            assigned_to,
            "task_deadline_reminder",
            "Напоминание по сроку задачи",
            message,
            payload,
            dedupe_key=f"task_deadline_reminder_{task_id}",
        )
        supervisor_id = _supervisor_for_user(conn, assigned_to)
        if supervisor_id:
            _notify(
                conn,
                supervisor_id,
                "task_deadline_reminder",
                "Напоминание по сроку задачи подчиненного",
                message,
                payload,
                dedupe_key=f"task_deadline_reminder_{task_id}_sup_{supervisor_id}",
            )

        conn.execute(
            "UPDATE tasks SET deadline_reminded_at = ?, updated_at = ? WHERE id = ?",
            (now_dt.isoformat(), now_dt.isoformat(), task_id),
        )
        record_task_event(
            conn,
            task_id,
            event_type="deadline_reminder_sent",
            changed_by=None,
            comment=f"Напоминание отправлено за {DEADLINE_REMINDER_HOURS} час(а) до дедлайна",
            metadata={"due_date": row["due_date"], "assigned_to": assigned_to, "source": "automation"},
            created_at=now_dt.isoformat(),
        )
        _audit(conn, None, "TASK_DEADLINE_REMINDER_SENT", payload, "system")
        reminded += 1

    return reminded


def _should_generate_template(now_dt: datetime, schedule_type: str, weekday: int | None, day_of_month: int | None, due_hour: int) -> str | None:
    if now_dt.hour < int(due_hour):
        return None

    if schedule_type == "weekly":
        if weekday is None or int(weekday) != now_dt.weekday():
            return None
        iso = now_dt.isocalendar()
        return f"{iso.year}-W{iso.week:02d}"

    if schedule_type == "monthly":
        if day_of_month is None or int(day_of_month) != now_dt.day:
            return None
        return now_dt.strftime("%Y-%m")

    return None


def _process_recurring_templates(conn, now_dt: datetime) -> int:
    rows = conn.execute(
        """
        SELECT id, title, description, assigned_to, created_by, priority, schedule_type,
               weekday, day_of_month, due_hour, last_period_key
        FROM task_templates
        WHERE is_active = 1
        """
    ).fetchall()
    created = 0

    for row in rows:
        period_key = _should_generate_template(
            now_dt,
            str(row["schedule_type"]),
            row["weekday"],
            row["day_of_month"],
            int(row["due_hour"] or 18),
        )
        if not period_key:
            continue
        if (row["last_period_key"] or "") == period_key:
            continue

        due_date = (now_dt + timedelta(days=2)).isoformat()
        conn.execute(
            """
            INSERT INTO tasks (title, description, assigned_to, created_by, acceptor_user_id, priority, status, due_date, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 'new', ?, ?, ?)
            """,
            (
                row["title"],
                row["description"],
                row["assigned_to"],
                row["created_by"],
                row["created_by"],
                row["priority"],
                due_date,
                now_dt.isoformat(),
                now_dt.isoformat(),
            ),
        )
        task_id = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        record_task_event(
            conn,
            int(task_id),
            event_type="created",
            changed_by=int(row["created_by"]),
            to_status="new",
            comment="Задача создана автоматически по шаблону",
            metadata={"source": "task_template", "template_id": int(row["id"]), "period": period_key},
            created_at=now_dt.isoformat(),
        )
        conn.execute(
            "UPDATE task_templates SET last_period_key = ?, updated_at = ? WHERE id = ?",
            (period_key, now_dt.isoformat(), row["id"]),
        )

        payload = {
            "task_id": int(task_id),
            "template_id": int(row["id"]),
            "period": period_key,
            "assigned_to": int(row["assigned_to"]),
        }
        _audit(conn, None, "TASK_AUTO_CREATED_FROM_TEMPLATE", payload, "system")
        _notify(
            conn,
            int(row["assigned_to"]),
            "task_recurring_created",
            "Создана регулярная задача",
            f"По шаблону создана задача «{row['title']}».",
            payload,
            dedupe_key=f"task_template_{row['id']}_{period_key}",
        )
        created += 1

    return created


def _process_weekly_report_reminder(conn, now_dt: datetime) -> bool:
    if now_dt.weekday() != 4 or now_dt.hour < 12:
        return False

    iso = now_dt.isocalendar()
    period_key = f"{iso.year}-W{iso.week:02d}"
    if _get_state(conn, "weekly_report_reminder_period") == period_key:
        return False

    rows = conn.execute("SELECT id FROM users WHERE is_active = 1 AND role = 'employee'").fetchall()
    for row in rows:
        user_id = int(row["id"])
        _notify(
            conn,
            user_id,
            "weekly_report_reminder",
            "Еженедельный отчет",
            "Напоминание: до конца рабочего дня отправьте еженедельный отчет по подразделению.",
            {"period": period_key},
            dedupe_key=f"weekly_report_reminder_{period_key}",
        )

    _audit(conn, None, "WEEKLY_REPORT_REMINDER_SENT", {"period": period_key, "users": len(rows)}, "system")
    _set_state(conn, "weekly_report_reminder_period", period_key)
    return True


def _build_weekly_management_report(conn, now_dt: datetime) -> tuple[str, dict] | None:
    # Формируем сводку по завершенной неделе: запускаем в понедельник после 09:00.
    if now_dt.weekday() != 0 or now_dt.hour < 9:
        return None

    report_for = now_dt - timedelta(days=7)
    iso = report_for.isocalendar()
    period_key = f"{iso.year}-W{iso.week:02d}"
    if _get_state(conn, "weekly_management_report_period") == period_key:
        return None

    since = (now_dt - timedelta(days=7)).isoformat()
    overdue_count = conn.execute("SELECT COUNT(*) AS cnt FROM tasks WHERE status = 'overdue'").fetchone()["cnt"]
    pending_review_count = conn.execute("SELECT COUNT(*) AS cnt FROM tasks WHERE status = 'pending_review'").fetchone()["cnt"]
    dept_open_rows = conn.execute(
        """
        SELECT u.department, COUNT(*) AS cnt
        FROM tasks t
        JOIN users u ON u.id = t.assigned_to
        WHERE t.status IN ('new','in_progress','pending_review','rework','overdue')
        GROUP BY u.department
        ORDER BY cnt DESC, u.department
        """
    ).fetchall()
    dept_week_rows = conn.execute(
        """
        SELECT
            COALESCE(u.department, 'Без отдела') AS department,
            SUM(CASE WHEN t.created_at >= ? THEN 1 ELSE 0 END) AS created_7d,
            SUM(CASE WHEN t.status = 'archived' AND COALESCE(t.reviewed_at, t.updated_at) >= ? THEN 1 ELSE 0 END) AS completed_7d,
            SUM(CASE WHEN t.status = 'rework' AND COALESCE(t.reviewed_at, t.updated_at) >= ? THEN 1 ELSE 0 END) AS returned_rework_7d,
            SUM(CASE WHEN t.status = 'overdue' THEN 1 ELSE 0 END) AS overdue_open
        FROM users u
        LEFT JOIN tasks t ON t.assigned_to = u.id
        WHERE u.is_active = 1
        GROUP BY COALESCE(u.department, 'Без отдела')
        ORDER BY department
        """,
        (since, since, since),
    ).fetchall()
    incidents = conn.execute(
        "SELECT COUNT(*) AS cnt FROM security_incidents WHERE created_at >= ?",
        (since,),
    ).fetchone()["cnt"]
    active_users = conn.execute(
        "SELECT COUNT(DISTINCT user_id) AS cnt FROM audit_logs WHERE user_id IS NOT NULL AND created_at >= ?",
        (since,),
    ).fetchone()["cnt"]

    report = {
        "period": period_key,
        "generated_at": now_dt.isoformat(),
        "overdue": int(overdue_count or 0),
        "pending_review": int(pending_review_count or 0),
        "security_incidents_7d": int(incidents or 0),
        "active_users_7d": int(active_users or 0),
        "department_load": [
            {
                "department": (r["department"] or "Без отдела"),
                "open_tasks": int(r["cnt"] or 0),
            }
            for r in dept_open_rows
        ],
        "department_weekly": [
            {
                "department": (r["department"] or "Без отдела"),
                "created_7d": int(r["created_7d"] or 0),
                "completed_7d": int(r["completed_7d"] or 0),
                "returned_rework_7d": int(r["returned_rework_7d"] or 0),
                "overdue_open": int(r["overdue_open"] or 0),
            }
            for r in dept_week_rows
        ],
    }
    return period_key, report


def _process_weekly_management_report(conn, now_dt: datetime) -> bool:
    built = _build_weekly_management_report(conn, now_dt)
    if not built:
        return False

    period_key, report = built
    conn.execute(
        """
        INSERT INTO weekly_reports (period_key, report_json, created_at)
        VALUES (?, ?, ?)
        ON CONFLICT(period_key) DO UPDATE SET report_json = excluded.report_json, created_at = excluded.created_at
        """,
        (period_key, json.dumps(report, ensure_ascii=False), now_dt.isoformat()),
    )

    message = (
        f"Сводка {period_key}: просрочки {report['overdue']}, на проверке {report['pending_review']}, "
        f"инциденты ИБ {report['security_incidents_7d']}."
    )
    for admin_id in _admin_ids(conn):
        _notify(
            conn,
            admin_id,
            "weekly_management_report",
            "Еженедельная сводка готова",
            message,
            report,
            dedupe_key=f"weekly_management_report_{period_key}",
        )

    _audit(conn, None, "MANAGEMENT_WEEKLY_REPORT_GENERATED", report, "system")
    _set_state(conn, "weekly_management_report_period", period_key)
    return True


def process_all_automations() -> None:
    now_dt = now_utc()
    try:
        with db_conn() as conn:
            _process_sla_overdue(conn, now_dt)
            _process_deadline_reminders(conn, now_dt)
            _process_recurring_templates(conn, now_dt)
            _process_weekly_report_reminder(conn, now_dt)
            _process_weekly_management_report(conn, now_dt)
            process_ids_rules(conn, now_dt)
            _set_state(conn, "automation_last_run_at", now_dt.isoformat())
    except Exception:
        # Не блокируем пользовательские запросы из-за фоновой автоматизации.
        return

    # Более тяжелые автоматизации с собственными окнами запуска и cooldown.
    try:
        auto_update_threat_feeds_if_due(now_dt)
    except Exception:
        pass
    try:
        auto_integrity_check_if_due(now_dt)
    except Exception:
        pass
    try:
        auto_generate_security_audit_if_due(now_dt)
    except Exception:
        pass


def _create_incident(conn, *, user_id: int | None, username: str | None, incident_key: str, incident_type: str, severity: str, message: str, ip: str | None, metadata: dict | None = None) -> bool:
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
            ip,
            json.dumps(metadata or {}, ensure_ascii=False),
            now_utc().isoformat(),
        ),
    )
    if inserted.rowcount == 0:
        return False

    payload = {
        "incident_type": incident_type,
        "severity": severity,
        "username": username,
        "ip": ip,
        "message": message,
    }
    _audit(conn, user_id, "SECURITY_INCIDENT_FLAGGED", payload, ip)
    for admin_id in _admin_ids(conn):
        _notify(
            conn,
            admin_id,
            "security_incident",
            "Инцидент безопасности",
            message,
            payload,
            dedupe_key=f"incident_{incident_key}_{admin_id}",
        )
    return True


def flag_failed_login_incident(username: str, ip: str) -> None:
    try:
        with db_conn() as conn:
            rec = conn.execute(
                "SELECT attempts, blocked_until FROM auth_attempts WHERE username = ? AND ip_address = ?",
                (username, ip),
            ).fetchone()
            if not rec:
                return

            attempts = int(rec["attempts"] or 0)
            blocked = bool(rec["blocked_until"])
            if attempts < 4 and not blocked:
                return

            hour_key = now_utc().strftime("%Y%m%d%H")
            incident_key = f"failed_login:{username}:{ip}:{hour_key}"
            msg = (
                f"Аномалия входа: частые неуспешные попытки для {username} с IP {ip}."
                if attempts >= 4
                else f"Аномалия входа: учетная запись {username} временно заблокирована после ошибок входа."
            )
            _create_incident(
                conn,
                user_id=None,
                username=username,
                incident_key=incident_key,
                incident_type="failed_logins",
                severity="high" if blocked else "medium",
                message=msg,
                ip=ip,
                metadata={"attempts": attempts, "blocked_until": rec["blocked_until"]},
            )
    except Exception:
        return


def flag_unusual_login_incidents(user_id: int, username: str, ip: str) -> None:
    try:
        with db_conn() as conn:
            now_dt = now_utc()
            prev = conn.execute(
                """
                SELECT ip_address, created_at
                FROM audit_logs
                WHERE user_id = ? AND action = 'LOGIN_SUCCESS'
                ORDER BY id DESC
                LIMIT 1
                """,
                (user_id,),
            ).fetchone()

            hour_key = now_dt.strftime("%Y%m%d%H")
            if now_dt.hour < UNUSUAL_LOGIN_START_HOUR or now_dt.hour > UNUSUAL_LOGIN_END_HOUR:
                _create_incident(
                    conn,
                    user_id=user_id,
                    username=username,
                    incident_key=f"odd_hour:{user_id}:{hour_key}",
                    incident_type="unusual_hour",
                    severity="medium",
                    message=f"Вход пользователя {username} в необычное время ({now_dt.hour:02d}:00 UTC).",
                    ip=ip,
                    metadata={"hour_utc": now_dt.hour},
                )

            if prev and prev["ip_address"] and prev["ip_address"] != ip:
                _create_incident(
                    conn,
                    user_id=user_id,
                    username=username,
                    incident_key=f"new_ip:{user_id}:{ip}:{hour_key}",
                    incident_type="new_ip",
                    severity="medium",
                    message=f"Вход пользователя {username} с нового IP {ip} (предыдущий: {prev['ip_address']}).",
                    ip=ip,
                    metadata={"previous_ip": prev["ip_address"], "previous_login_at": prev["created_at"]},
                )
    except Exception:
        return


def revoke_user_sessions(user_id: int, actor_user_id: int | None = None, ip: str | None = None) -> int:
    with db_conn() as conn:
        deleted = conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        _audit(
            conn,
            actor_user_id,
            "OFFBOARDING_SESSIONS_REVOKED",
            {"target_user_id": user_id, "sessions_revoked": int(deleted.rowcount or 0)},
            ip,
        )
        return int(deleted.rowcount or 0)


def list_notifications(user_id: int, *, limit: int = 100, unread_only: bool = False) -> list[dict]:
    with db_conn() as conn:
        query = """
            SELECT id, kind, title, message, payload, is_read, created_at
            FROM notifications
            WHERE user_id = ?
        """
        params: list[object] = [user_id]
        if unread_only:
            query += " AND is_read = 0"
        query += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(query, tuple(params)).fetchall()

    items: list[dict] = []
    for r in rows:
        try:
            payload = json.loads(r["payload"] or "{}")
        except json.JSONDecodeError:
            payload = {}
        items.append(
            {
                "id": int(r["id"]),
                "kind": r["kind"],
                "title": r["title"],
                "message": r["message"],
                "payload": payload,
                "is_read": bool(r["is_read"]),
                "created_at": r["created_at"],
            }
        )
    return items


def mark_notifications_read(user_id: int, ids: list[int] | None = None) -> int:
    with db_conn() as conn:
        if ids:
            q_marks = ",".join("?" for _ in ids)
            params: list[object] = [user_id, *ids]
            updated = conn.execute(
                f"UPDATE notifications SET is_read = 1 WHERE user_id = ? AND id IN ({q_marks})",
                tuple(params),
            )
        else:
            updated = conn.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (user_id,))
    return int(updated.rowcount or 0)
