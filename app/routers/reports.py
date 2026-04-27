import html
import json
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response

from app.core.automation import process_all_automations
from app.core.auth import audit_log, current_user
from app.core.db import db_conn, now_utc
from app.schemas import (
    GoalCreatePayload,
    GoalTaskLinkPayload,
    GoalUpdatePayload,
    TaskRiskCreatePayload,
    TaskRiskUpdatePayload,
)

router = APIRouter(tags=["reports"])

OPEN_STATUSES = ("new", "in_progress", "pending_review", "rework", "overdue")


def _scope_user_ids(conn, user_id: int, role: str) -> list[int]:
    if role == "admin":
        rows = conn.execute("SELECT id FROM users WHERE is_active = 1").fetchall()
        return [int(r["id"]) for r in rows]

    unit_rows = conn.execute(
        """
        WITH RECURSIVE units(id) AS (
            SELECT id FROM org_units WHERE head_user_id = ?
            UNION ALL
            SELECT c.id
            FROM org_units c
            JOIN units p ON c.parent_id = p.id
        )
        SELECT DISTINCT id FROM units
        """,
        (int(user_id),),
    ).fetchall()
    unit_ids = [int(r["id"]) for r in unit_rows]
    if not unit_ids:
        return []
    placeholders = ",".join("?" for _ in unit_ids)
    rows = conn.execute(
        f"""
        SELECT id
        FROM users
        WHERE is_active = 1
          AND org_unit_id IN ({placeholders})
        """,
        tuple(unit_ids),
    ).fetchall()
    return [int(r["id"]) for r in rows]


def _user_scope(conn, user: dict) -> tuple[bool, list[int]]:
    is_head = bool(conn.execute("SELECT 1 FROM org_units WHERE head_user_id = ? LIMIT 1", (int(user["id"]),)).fetchone())
    if user["role"] != "admin" and not is_head:
        raise HTTPException(status_code=403, detail="Отчетность доступна администратору и руководителю подразделения")
    return is_head, _scope_user_ids(conn, int(user["id"]), str(user["role"]))


def _normalize_iso(value: str | None) -> str | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).isoformat()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Некорректная дата") from exc


def _build_overview(scope_user_ids: list[int]) -> dict:
    if not scope_user_ids:
        return {
            "generated_at": now_utc().isoformat(),
            "summary": {},
            "status_breakdown": [],
            "priority_breakdown": [],
            "department_workload": [],
            "top_employees": [],
            "weekly_trend": [],
            "monthly_trend": [],
        }

    placeholders = ",".join("?" for _ in scope_user_ids)
    since_7d = (now_utc() - timedelta(days=7)).isoformat()

    with db_conn() as conn:
        status_rows = conn.execute(
            f"""
            SELECT status, COUNT(*) AS cnt
            FROM tasks
            WHERE assigned_to IN ({placeholders})
            GROUP BY status
            ORDER BY cnt DESC, status
            """,
            tuple(scope_user_ids),
        ).fetchall()

        priority_rows = conn.execute(
            f"""
            SELECT priority, COUNT(*) AS cnt
            FROM tasks
            WHERE assigned_to IN ({placeholders})
              AND status IN ('new','in_progress','pending_review','rework','overdue')
            GROUP BY priority
            ORDER BY cnt DESC, priority
            """,
            tuple(scope_user_ids),
        ).fetchall()

        department_rows = conn.execute(
            f"""
            SELECT
                COALESCE(u.department, 'Без отдела') AS department,
                SUM(CASE WHEN t.status IN ('new','in_progress','pending_review','rework','overdue') THEN 1 ELSE 0 END) AS open_tasks,
                SUM(CASE WHEN t.status = 'overdue' THEN 1 ELSE 0 END) AS overdue_tasks,
                SUM(CASE WHEN t.status = 'pending_review' THEN 1 ELSE 0 END) AS pending_review,
                SUM(CASE WHEN t.created_at >= ? THEN 1 ELSE 0 END) AS created_7d,
                SUM(CASE WHEN t.status = 'archived' AND COALESCE(t.reviewed_at, t.updated_at) >= ? THEN 1 ELSE 0 END) AS completed_7d,
                SUM(CASE WHEN t.status = 'rework' AND COALESCE(t.reviewed_at, t.updated_at) >= ? THEN 1 ELSE 0 END) AS rework_7d
            FROM users u
            LEFT JOIN tasks t ON t.assigned_to = u.id
            WHERE u.id IN ({placeholders})
            GROUP BY COALESCE(u.department, 'Без отдела')
            ORDER BY open_tasks DESC, department
            """,
            (since_7d, since_7d, since_7d, *scope_user_ids),
        ).fetchall()

        top_users_rows = conn.execute(
            f"""
            SELECT
                u.id,
                u.full_name,
                u.username,
                COALESCE(u.department, 'Без отдела') AS department,
                SUM(CASE WHEN t.status IN ('new','in_progress','pending_review','rework','overdue') THEN 1 ELSE 0 END) AS open_tasks,
                SUM(CASE WHEN t.status = 'overdue' THEN 1 ELSE 0 END) AS overdue_tasks,
                SUM(CASE WHEN t.status = 'pending_review' THEN 1 ELSE 0 END) AS pending_review
            FROM users u
            LEFT JOIN tasks t ON t.assigned_to = u.id
            WHERE u.id IN ({placeholders})
            GROUP BY u.id, u.full_name, u.username, COALESCE(u.department, 'Без отдела')
            ORDER BY open_tasks DESC, overdue_tasks DESC, u.full_name COLLATE NOCASE
            LIMIT 10
            """,
            tuple(scope_user_ids),
        ).fetchall()

        summary_row = conn.execute(
            f"""
            SELECT
                SUM(CASE WHEN status IN ('new','in_progress','pending_review','rework','overdue') THEN 1 ELSE 0 END) AS open_tasks,
                SUM(CASE WHEN status = 'overdue' THEN 1 ELSE 0 END) AS overdue_tasks,
                SUM(CASE WHEN status = 'pending_review' THEN 1 ELSE 0 END) AS pending_review_tasks,
                SUM(CASE WHEN created_at >= ? THEN 1 ELSE 0 END) AS created_7d,
                SUM(CASE WHEN status = 'archived' AND COALESCE(reviewed_at, updated_at) >= ? THEN 1 ELSE 0 END) AS completed_7d
            FROM tasks
            WHERE assigned_to IN ({placeholders})
            """,
            (since_7d, since_7d, *scope_user_ids),
        ).fetchone()

        active_users_7d = conn.execute(
            f"""
            SELECT COUNT(DISTINCT user_id) AS cnt
            FROM audit_logs
            WHERE user_id IN ({placeholders})
              AND created_at >= ?
            """,
            (*scope_user_ids, since_7d),
        ).fetchone()["cnt"]

        incidents_7d = conn.execute(
            f"""
            SELECT COUNT(*) AS cnt
            FROM security_incidents
            WHERE created_at >= ?
              AND (user_id IS NULL OR user_id IN ({placeholders}))
            """,
            (since_7d, *scope_user_ids),
        ).fetchone()["cnt"]

        trend_rows = conn.execute(
            """
            SELECT period_key, report_json
            FROM weekly_reports
            ORDER BY period_key DESC
            LIMIT 16
            """
        ).fetchall()

        month_rows = conn.execute(
            f"""
            SELECT
                substr(t.created_at, 1, 7) AS month_key,
                COUNT(*) AS created_count,
                SUM(
                    CASE
                        WHEN t.status = 'archived'
                         AND substr(COALESCE(t.reviewed_at, t.updated_at), 1, 7) = substr(t.created_at, 1, 7)
                        THEN 1 ELSE 0
                    END
                ) AS completed_same_month,
                SUM(CASE WHEN t.status = 'overdue' THEN 1 ELSE 0 END) AS overdue_open
            FROM tasks t
            WHERE t.assigned_to IN ({placeholders})
              AND t.created_at >= ?
            GROUP BY substr(t.created_at, 1, 7)
            ORDER BY month_key
            """,
            ((now_utc() - timedelta(days=400)).isoformat(), *scope_user_ids),
        ).fetchall()

    summary = {
        "open_tasks": int(summary_row["open_tasks"] or 0),
        "overdue_tasks": int(summary_row["overdue_tasks"] or 0),
        "pending_review_tasks": int(summary_row["pending_review_tasks"] or 0),
        "created_7d": int(summary_row["created_7d"] or 0),
        "completed_7d": int(summary_row["completed_7d"] or 0),
        "active_users_7d": int(active_users_7d or 0),
        "security_incidents_7d": int(incidents_7d or 0),
    }

    weekly_trend: list[dict] = []
    for row in trend_rows:
        try:
            payload = json.loads(row["report_json"] or "{}")
        except json.JSONDecodeError:
            payload = {}
        weekly_trend.append(
            {
                "period": row["period_key"],
                "overdue": int(payload.get("overdue", 0) or 0),
                "pending_review": int(payload.get("pending_review", 0) or 0),
                "security_incidents_7d": int(payload.get("security_incidents_7d", 0) or 0),
                "active_users_7d": int(payload.get("active_users_7d", 0) or 0),
            }
        )
    weekly_trend.reverse()

    month_map = {
        str(r["month_key"]): {
            "month": str(r["month_key"]),
            "created": int(r["created_count"] or 0),
            "completed": int(r["completed_same_month"] or 0),
            "overdue_open": int(r["overdue_open"] or 0),
        }
        for r in month_rows
        if r["month_key"]
    }
    monthly_trend: list[dict] = []
    cursor = now_utc()
    month, year = cursor.month, cursor.year
    month_keys: list[str] = []
    for _ in range(12):
        month_keys.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month < 1:
            month = 12
            year -= 1
    month_keys.reverse()
    for month_key in month_keys:
        monthly_trend.append(month_map.get(month_key, {"month": month_key, "created": 0, "completed": 0, "overdue_open": 0}))

    return {
        "generated_at": now_utc().isoformat(),
        "summary": summary,
        "status_breakdown": [{"status": r["status"], "count": int(r["cnt"] or 0)} for r in status_rows],
        "priority_breakdown": [{"priority": r["priority"], "count": int(r["cnt"] or 0)} for r in priority_rows],
        "department_workload": [
            {
                "department": r["department"],
                "open_tasks": int(r["open_tasks"] or 0),
                "overdue_tasks": int(r["overdue_tasks"] or 0),
                "pending_review": int(r["pending_review"] or 0),
                "created_7d": int(r["created_7d"] or 0),
                "completed_7d": int(r["completed_7d"] or 0),
                "rework_7d": int(r["rework_7d"] or 0),
            }
            for r in department_rows
        ],
        "top_employees": [
            {
                "id": int(r["id"]),
                "full_name": r["full_name"],
                "username": r["username"],
                "department": r["department"],
                "open_tasks": int(r["open_tasks"] or 0),
                "overdue_tasks": int(r["overdue_tasks"] or 0),
                "pending_review": int(r["pending_review"] or 0),
            }
            for r in top_users_rows
        ],
        "weekly_trend": weekly_trend,
        "monthly_trend": monthly_trend,
    }


def _goal_is_visible(user_role: str, scope_user_ids: list[int], goal_row) -> bool:
    if user_role == "admin":
        return True
    owner_id = int(goal_row["owner_user_id"] or 0)
    return owner_id in set(scope_user_ids)


def _risk_is_visible(user_role: str, scope_user_ids: list[int], risk_row) -> bool:
    if user_role == "admin":
        return True
    scope = set(scope_user_ids)
    owner_id = int(risk_row["owner_user_id"] or 0)
    assigned_to = int(risk_row["assigned_to"] or 0)
    return owner_id in scope or assigned_to in scope


def _parse_iso_or_none(value: str | None) -> datetime | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None


def _build_execution_control(conn, scope_user_ids: list[int], now_dt: datetime) -> dict:
    if not scope_user_ids:
        return {"summary": {"employees": 0, "flagged": 0, "high_risk": 0}, "items": []}

    user_placeholders = ",".join("?" for _ in scope_user_ids)
    users_rows = conn.execute(
        f"""
        SELECT id, full_name, username, COALESCE(department, 'Без отдела') AS department
        FROM users
        WHERE id IN ({user_placeholders})
          AND is_active = 1
        ORDER BY full_name COLLATE NOCASE
        """,
        tuple(scope_user_ids),
    ).fetchall()
    since_24h = now_dt - timedelta(hours=24)
    since_30d_iso = (now_dt - timedelta(days=30)).isoformat()
    since_7d_iso = (now_dt - timedelta(days=7)).isoformat()

    items: list[dict] = []
    flagged = 0
    high_risk = 0

    for user_row in users_rows:
        uid = int(user_row["id"])
        open_tasks = conn.execute(
            """
            SELECT id, status, created_at, updated_at, estimate_hours, spent_hours, executor_artifact_url
            FROM tasks
            WHERE assigned_to = ?
              AND status IN ('new','in_progress','pending_review','rework','overdue')
            """,
            (uid,),
        ).fetchall()
        open_total = len(open_tasks)
        overdue_open = sum(1 for t in open_tasks if str(t["status"] or "") == "overdue")
        no_progress_24h = 0
        in_progress_without_worklog = 0
        overspend_without_artifact = 0

        for task in open_tasks:
            updated_dt = _parse_iso_or_none(task["updated_at"])
            if updated_dt and updated_dt < since_24h:
                no_progress_24h += 1
            task_id = int(task["id"])
            has_worklog = bool(
                conn.execute(
                    "SELECT 1 FROM task_worklogs WHERE task_id = ? LIMIT 1",
                    (task_id,),
                ).fetchone()
            )
            has_artifact = bool(str(task["executor_artifact_url"] or "").strip()) or bool(
                conn.execute(
                    """
                    SELECT 1
                    FROM task_worklogs
                    WHERE task_id = ?
                      AND COALESCE(TRIM(artifact_url), '') <> ''
                    LIMIT 1
                    """,
                    (task_id,),
                ).fetchone()
            )
            if str(task["status"] or "") == "in_progress" and float(task["spent_hours"] or 0) <= 0 and not has_worklog:
                in_progress_without_worklog += 1
            estimate = float(task["estimate_hours"] or 0)
            spent = float(task["spent_hours"] or 0)
            if estimate > 0 and spent > estimate * 1.5 and not has_artifact:
                overspend_without_artifact += 1

        productivity_row = conn.execute(
            """
            WITH first_start AS (
                SELECT task_id, MIN(created_at) AS started_at
                FROM task_history
                WHERE event_type = 'work_started'
                GROUP BY task_id
            ),
            submitted AS (
                SELECT th.task_id, MAX(th.created_at) AS submitted_at
                FROM task_history th
                JOIN tasks t ON t.id = th.task_id
                WHERE th.event_type = 'submitted_for_review'
                  AND t.assigned_to = ?
                  AND th.created_at >= ?
                GROUP BY th.task_id
            ),
            reworks AS (
                SELECT th.task_id, COUNT(*) AS rework_cnt
                FROM task_history th
                JOIN tasks t ON t.id = th.task_id
                WHERE th.event_type = 'returned_for_rework'
                  AND t.assigned_to = ?
                  AND th.created_at >= ?
                GROUP BY th.task_id
            )
            SELECT
                AVG(
                    CASE
                        WHEN fs.started_at IS NULL THEN NULL
                        ELSE (julianday(fs.started_at) - julianday(t.created_at)) * 24.0
                    END
                ) AS start_lag_h,
                AVG(
                    CASE
                        WHEN fs.started_at IS NULL THEN NULL
                        ELSE (julianday(COALESCE(t.reviewed_at, t.updated_at)) - julianday(fs.started_at)) * 24.0
                    END
                ) AS cycle_h,
                AVG(
                    CASE
                        WHEN COALESCE(t.estimate_hours, 0) > 0
                        THEN (ABS(COALESCE(t.spent_hours, 0) - t.estimate_hours) / t.estimate_hours) * 100.0
                        ELSE NULL
                    END
                ) AS plan_fact_deviation_pct,
                COALESCE((SELECT SUM(rework_cnt) FROM reworks), 0) AS rework_events_30d,
                COALESCE((SELECT COUNT(*) FROM submitted), 0) AS submitted_30d
            FROM tasks t
            LEFT JOIN first_start fs ON fs.task_id = t.id
            WHERE t.assigned_to = ?
              AND t.created_at >= ?
              AND t.status = 'archived'
              AND COALESCE(t.reviewed_at, t.updated_at) >= ?
            """,
            (uid, since_30d_iso, uid, since_30d_iso, uid, since_30d_iso, since_30d_iso),
        ).fetchone()

        start_lag_h = round(float(productivity_row["start_lag_h"] or 0), 2)
        cycle_h = round(float(productivity_row["cycle_h"] or 0), 2)
        deviation = round(float(productivity_row["plan_fact_deviation_pct"] or 0), 1)
        rework_events_30d = int(productivity_row["rework_events_30d"] or 0)
        submitted_30d = int(productivity_row["submitted_30d"] or 0)
        rework_rate_pct = round((rework_events_30d / submitted_30d) * 100, 1) if submitted_30d > 0 else 0.0
        overdue_rate_pct = round((overdue_open / open_total) * 100, 1) if open_total > 0 else 0.0

        worklog_7d = conn.execute(
            """
            SELECT
                COUNT(*) AS cnt,
                COALESCE(SUM(hours_delta), 0) AS hours
            FROM task_worklogs
            WHERE user_id = ?
              AND created_at >= ?
            """,
            (uid, since_7d_iso),
        ).fetchone()
        worklog_entries_7d = int(worklog_7d["cnt"] or 0)
        worklog_hours_7d = round(float(worklog_7d["hours"] or 0), 1)

        risk_level = "low"
        risk_score = 0
        flags: list[str] = []
        if no_progress_24h > 0:
            flags.append(f"Нет прогресса >24ч: {no_progress_24h}")
            risk_score += 2
        if in_progress_without_worklog >= 2:
            flags.append(f"В работе без записей: {in_progress_without_worklog}")
            risk_score += 2
        if rework_rate_pct >= 35 and rework_events_30d >= 2:
            flags.append(f"Высокий процент доработок: {rework_rate_pct}%")
            risk_score += 2
        if overspend_without_artifact > 0:
            flags.append(f"Перерасход без артефактов: {overspend_without_artifact}")
            risk_score += 3
        if start_lag_h > 24:
            flags.append(f"Медленное начало работы: {start_lag_h}ч")
            risk_score += 1
        if risk_score >= 4:
            risk_level = "high"
            high_risk += 1
        elif risk_score >= 2:
            risk_level = "medium"

        if flags:
            flagged += 1

        items.append(
            {
                "user_id": uid,
                "full_name": user_row["full_name"],
                "username": user_row["username"],
                "department": user_row["department"],
                "open_tasks": open_total,
                "overdue_open": overdue_open,
                "overdue_rate_pct": overdue_rate_pct,
                "start_lag_h": start_lag_h,
                "cycle_h": cycle_h,
                "rework_rate_pct": rework_rate_pct,
                "plan_fact_deviation_pct": deviation,
                "worklog_entries_7d": worklog_entries_7d,
                "worklog_hours_7d": worklog_hours_7d,
                "no_progress_24h": no_progress_24h,
                "in_progress_without_worklog": in_progress_without_worklog,
                "overspend_without_artifact": overspend_without_artifact,
                "risk": risk_level,
                "flags": flags,
            }
        )

    items.sort(
        key=lambda x: (
            0 if x["risk"] == "high" else 1 if x["risk"] == "medium" else 2,
            -len(x["flags"]),
            -x["open_tasks"],
            x["full_name"].lower(),
        )
    )

    return {
        "summary": {
            "employees": len(items),
            "flagged": flagged,
            "high_risk": high_risk,
        },
        "items": items,
    }


def _build_management_snapshot(user: dict, scope_user_ids: list[int], period: str = "week") -> dict:
    now_dt = now_utc()
    if not scope_user_ids:
        return {
            "generated_at": now_dt.isoformat(),
            "period": period,
            "kanban": {},
            "sla": {},
            "plan_fact": {},
            "capacity": {"items": [], "summary": {}},
            "goals": {"items": [], "summary": {}},
            "risks": {"items": [], "summary": {}},
            "execution_control": {"summary": {"employees": 0, "flagged": 0, "high_risk": 0}, "items": []},
            "options": {"users": [], "tasks": []},
        }

    placeholders = ",".join("?" for _ in scope_user_ids)
    since_7d = (now_dt - timedelta(days=7)).isoformat()
    since_30d = (now_dt - timedelta(days=30)).isoformat()
    since_90d = (now_dt - timedelta(days=90)).isoformat()
    period_since = since_7d if period == "week" else since_30d

    with db_conn() as conn:
        statuses = ["new", "in_progress", "pending_review", "rework", "overdue", "archived"]
        status_rows = conn.execute(
            f"""
            SELECT status, COUNT(*) AS cnt
            FROM tasks
            WHERE assigned_to IN ({placeholders})
            GROUP BY status
            """,
            tuple(scope_user_ids),
        ).fetchall()
        status_map = {str(r["status"]): int(r["cnt"] or 0) for r in status_rows}
        kanban_columns = [{"status": st, "count": status_map.get(st, 0)} for st in statuses]

        assignee_rows = conn.execute(
            f"""
            SELECT
                u.id,
                u.full_name,
                u.username,
                COALESCE(u.department, 'Без отдела') AS department,
                SUM(CASE WHEN t.status IN ('new','in_progress','pending_review','rework','overdue') THEN 1 ELSE 0 END) AS open_tasks,
                SUM(CASE WHEN t.status = 'overdue' THEN 1 ELSE 0 END) AS overdue_tasks
            FROM users u
            LEFT JOIN tasks t ON t.assigned_to = u.id
            WHERE u.id IN ({placeholders})
            GROUP BY u.id, u.full_name, u.username, COALESCE(u.department, 'Без отдела')
            ORDER BY open_tasks DESC, overdue_tasks DESC, u.full_name COLLATE NOCASE
            """,
            tuple(scope_user_ids),
        ).fetchall()

        department_rows = conn.execute(
            f"""
            SELECT
                COALESCE(u.department, 'Без отдела') AS department,
                COUNT(DISTINCT u.id) AS users_count,
                SUM(CASE WHEN t.status IN ('new','in_progress','pending_review','rework','overdue') THEN 1 ELSE 0 END) AS open_tasks,
                SUM(CASE WHEN t.status = 'overdue' THEN 1 ELSE 0 END) AS overdue_tasks
            FROM users u
            LEFT JOIN tasks t ON t.assigned_to = u.id
            WHERE u.id IN ({placeholders})
            GROUP BY COALESCE(u.department, 'Без отдела')
            ORDER BY open_tasks DESC, department
            """,
            tuple(scope_user_ids),
        ).fetchall()

        overdue_open = int(
            conn.execute(
                f"""
                SELECT COUNT(*) AS cnt
                FROM tasks
                WHERE assigned_to IN ({placeholders})
                  AND status = 'overdue'
                """,
                tuple(scope_user_ids),
            ).fetchone()["cnt"]
            or 0
        )
        due_next_24h = int(
            conn.execute(
                f"""
                SELECT COUNT(*) AS cnt
                FROM tasks
                WHERE assigned_to IN ({placeholders})
                  AND status IN ('new','in_progress','pending_review','rework','overdue')
                  AND due_date IS NOT NULL
                  AND due_date >= ?
                  AND due_date <= ?
                """,
                (*scope_user_ids, now_dt.isoformat(), (now_dt + timedelta(hours=24)).isoformat()),
            ).fetchone()["cnt"]
            or 0
        )

        avg_lead_hours = float(
            conn.execute(
                f"""
                SELECT AVG((julianday(COALESCE(reviewed_at, updated_at)) - julianday(created_at)) * 24.0) AS avg_h
                FROM tasks
                WHERE assigned_to IN ({placeholders})
                  AND status = 'archived'
                  AND COALESCE(reviewed_at, updated_at) >= ?
                """,
                (*scope_user_ids, since_90d),
            ).fetchone()["avg_h"]
            or 0.0
        )

        avg_cycle_hours = float(
            conn.execute(
                f"""
                SELECT AVG((julianday(COALESCE(t.reviewed_at, t.updated_at)) - julianday(COALESCE(ws.started_at, t.created_at))) * 24.0) AS avg_h
                FROM tasks t
                LEFT JOIN (
                    SELECT task_id, MIN(created_at) AS started_at
                    FROM task_history
                    WHERE event_type = 'work_started'
                    GROUP BY task_id
                ) ws ON ws.task_id = t.id
                WHERE t.assigned_to IN ({placeholders})
                  AND t.status = 'archived'
                  AND COALESCE(t.reviewed_at, t.updated_at) >= ?
                """,
                (*scope_user_ids, since_90d),
            ).fetchone()["avg_h"]
            or 0.0
        )

        mttr_hours = float(
            conn.execute(
                f"""
                SELECT AVG((julianday(COALESCE(t.reviewed_at, t.updated_at)) - julianday(rw.first_rework_at)) * 24.0) AS avg_h
                FROM tasks t
                JOIN (
                    SELECT task_id, MIN(created_at) AS first_rework_at
                    FROM task_history
                    WHERE event_type = 'returned_for_rework'
                    GROUP BY task_id
                ) rw ON rw.task_id = t.id
                WHERE t.assigned_to IN ({placeholders})
                  AND t.status = 'archived'
                  AND COALESCE(t.reviewed_at, t.updated_at) >= ?
                """,
                (*scope_user_ids, since_90d),
            ).fetchone()["avg_h"]
            or 0.0
        )

        created_count = int(
            conn.execute(
                f"SELECT COUNT(*) AS cnt FROM tasks WHERE assigned_to IN ({placeholders}) AND created_at >= ?",
                (*scope_user_ids, period_since),
            ).fetchone()["cnt"]
            or 0
        )
        completed_count = int(
            conn.execute(
                f"""
                SELECT COUNT(*) AS cnt
                FROM tasks
                WHERE assigned_to IN ({placeholders})
                  AND status = 'archived'
                  AND COALESCE(reviewed_at, updated_at) >= ?
                """,
                (*scope_user_ids, period_since),
            ).fetchone()["cnt"]
            or 0
        )
        rework_count = int(
            conn.execute(
                f"""
                SELECT COUNT(*) AS cnt
                FROM task_history th
                JOIN tasks t ON t.id = th.task_id
                WHERE t.assigned_to IN ({placeholders})
                  AND th.event_type = 'returned_for_rework'
                  AND th.created_at >= ?
                """,
                (*scope_user_ids, period_since),
            ).fetchone()["cnt"]
            or 0
        )

        capacity_rows = conn.execute(
            f"""
            SELECT
                u.id,
                u.full_name,
                u.username,
                COALESCE(u.department, 'Без отдела') AS department,
                SUM(CASE WHEN t.status IN ('new','in_progress','pending_review','rework','overdue') AND t.priority = 'low' THEN 1 ELSE 0 END) AS low_open,
                SUM(CASE WHEN t.status IN ('new','in_progress','pending_review','rework','overdue') AND t.priority = 'medium' THEN 1 ELSE 0 END) AS medium_open,
                SUM(CASE WHEN t.status IN ('new','in_progress','pending_review','rework','overdue') AND t.priority = 'high' THEN 1 ELSE 0 END) AS high_open,
                SUM(CASE WHEN t.status = 'pending_review' THEN 1 ELSE 0 END) AS pending_review,
                SUM(CASE WHEN t.status = 'overdue' THEN 1 ELSE 0 END) AS overdue_open,
                COALESCE(SUM(CASE WHEN t.status IN ('new','in_progress','pending_review','rework','overdue') THEN t.estimate_hours ELSE 0 END), 0) AS estimate_open_hours,
                COALESCE(SUM(CASE WHEN t.status IN ('new','in_progress','pending_review','rework','overdue') THEN t.spent_hours ELSE 0 END), 0) AS spent_open_hours
            FROM users u
            LEFT JOIN tasks t ON t.assigned_to = u.id
            WHERE u.id IN ({placeholders})
            GROUP BY u.id, u.full_name, u.username, COALESCE(u.department, 'Без отдела')
            ORDER BY u.full_name COLLATE NOCASE
            """,
            tuple(scope_user_ids),
        ).fetchall()

        scope_departments = {
            str(r["department"])
            for r in conn.execute(
                f"SELECT DISTINCT COALESCE(department, 'Без отдела') AS department FROM users WHERE id IN ({placeholders})",
                tuple(scope_user_ids),
            ).fetchall()
        }

        if user["role"] == "admin":
            goals_rows = conn.execute(
                """
                SELECT
                    g.id, g.title, g.description, g.owner_user_id, g.department,
                    g.target_value, g.current_value, g.status, g.period_start, g.period_end,
                    g.created_at, g.updated_at,
                    u.full_name AS owner_name, u.username AS owner_username,
                    COUNT(DISTINCT l.task_id) AS linked_tasks,
                    SUM(CASE WHEN t.status = 'archived' THEN 1 ELSE 0 END) AS linked_done
                FROM project_goals g
                LEFT JOIN users u ON u.id = g.owner_user_id
                LEFT JOIN goal_task_links l ON l.goal_id = g.id
                LEFT JOIN tasks t ON t.id = l.task_id
                GROUP BY
                    g.id, g.title, g.description, g.owner_user_id, g.department,
                    g.target_value, g.current_value, g.status, g.period_start, g.period_end,
                    g.created_at, g.updated_at, u.full_name, u.username
                ORDER BY
                    CASE g.status WHEN 'active' THEN 1 WHEN 'on_hold' THEN 2 ELSE 3 END,
                    g.updated_at DESC
                """
            ).fetchall()
        else:
            dept_placeholders = ",".join("?" for _ in scope_departments) if scope_departments else "''"
            goals_rows = conn.execute(
                f"""
                SELECT
                    g.id, g.title, g.description, g.owner_user_id, g.department,
                    g.target_value, g.current_value, g.status, g.period_start, g.period_end,
                    g.created_at, g.updated_at,
                    u.full_name AS owner_name, u.username AS owner_username,
                    COUNT(DISTINCT l.task_id) AS linked_tasks,
                    SUM(CASE WHEN t.status = 'archived' THEN 1 ELSE 0 END) AS linked_done
                FROM project_goals g
                LEFT JOIN users u ON u.id = g.owner_user_id
                LEFT JOIN goal_task_links l ON l.goal_id = g.id
                LEFT JOIN tasks t ON t.id = l.task_id
                WHERE
                    (g.owner_user_id IN ({placeholders}))
                    OR
                    (g.owner_user_id IS NULL AND COALESCE(g.department, '') IN ({dept_placeholders}))
                GROUP BY
                    g.id, g.title, g.description, g.owner_user_id, g.department,
                    g.target_value, g.current_value, g.status, g.period_start, g.period_end,
                    g.created_at, g.updated_at, u.full_name, u.username
                ORDER BY
                    CASE g.status WHEN 'active' THEN 1 WHEN 'on_hold' THEN 2 ELSE 3 END,
                    g.updated_at DESC
                """,
                (*scope_user_ids, *scope_departments),
            ).fetchall()

        if user["role"] == "admin":
            risks_rows = conn.execute(
                """
                SELECT
                    r.id, r.task_id, r.title, r.description, r.probability, r.impact,
                    r.owner_user_id, r.response_deadline, r.status, r.created_by, r.created_at, r.updated_at,
                    t.assigned_to, t.title AS task_title,
                    u.full_name AS owner_name, u.username AS owner_username
                FROM task_risks r
                LEFT JOIN tasks t ON t.id = r.task_id
                LEFT JOIN users u ON u.id = r.owner_user_id
                ORDER BY
                    CASE r.status WHEN 'open' THEN 1 WHEN 'mitigated' THEN 2 WHEN 'accepted' THEN 3 ELSE 4 END,
                    (r.probability * r.impact) DESC,
                    r.updated_at DESC
                """
            ).fetchall()
        else:
            risks_rows = conn.execute(
                f"""
                SELECT
                    r.id, r.task_id, r.title, r.description, r.probability, r.impact,
                    r.owner_user_id, r.response_deadline, r.status, r.created_by, r.created_at, r.updated_at,
                    t.assigned_to, t.title AS task_title,
                    u.full_name AS owner_name, u.username AS owner_username
                FROM task_risks r
                LEFT JOIN tasks t ON t.id = r.task_id
                LEFT JOIN users u ON u.id = r.owner_user_id
                WHERE
                    COALESCE(t.assigned_to, 0) IN ({placeholders})
                    OR COALESCE(r.owner_user_id, 0) IN ({placeholders})
                ORDER BY
                    CASE r.status WHEN 'open' THEN 1 WHEN 'mitigated' THEN 2 WHEN 'accepted' THEN 3 ELSE 4 END,
                    (r.probability * r.impact) DESC,
                    r.updated_at DESC
                """,
                (*scope_user_ids, *scope_user_ids),
            ).fetchall()

        users_rows = conn.execute(
            f"""
            SELECT id, full_name, username, COALESCE(department, 'Без отдела') AS department
            FROM users
            WHERE id IN ({placeholders}) AND is_active = 1
            ORDER BY full_name COLLATE NOCASE
            """,
            tuple(scope_user_ids),
        ).fetchall()
        tasks_rows = conn.execute(
            f"""
            SELECT t.id, t.title, t.status, t.assigned_to, u.full_name AS assigned_name, u.username AS assigned_username
            FROM tasks t
            JOIN users u ON u.id = t.assigned_to
            WHERE t.assigned_to IN ({placeholders})
            ORDER BY t.created_at DESC
            LIMIT 300
            """,
            tuple(scope_user_ids),
        ).fetchall()

        weekly_created = int(
            conn.execute(
                f"SELECT COUNT(*) AS cnt FROM tasks WHERE assigned_to IN ({placeholders}) AND created_at >= ?",
                (*scope_user_ids, since_7d),
            ).fetchone()["cnt"]
            or 0
        )
        weekly_completed = int(
            conn.execute(
                f"""
                SELECT COUNT(*) AS cnt
                FROM tasks
                WHERE assigned_to IN ({placeholders})
                  AND status = 'archived'
                  AND COALESCE(reviewed_at, updated_at) >= ?
                """,
                (*scope_user_ids, since_7d),
            ).fetchone()["cnt"]
            or 0
        )
        weekly_rework = int(
            conn.execute(
                f"""
                SELECT COUNT(*) AS cnt
                FROM task_history th
                JOIN tasks t ON t.id = th.task_id
                WHERE t.assigned_to IN ({placeholders})
                  AND th.event_type = 'returned_for_rework'
                  AND th.created_at >= ?
                """,
                (*scope_user_ids, since_7d),
            ).fetchone()["cnt"]
            or 0
        )
        monthly_created = int(
            conn.execute(
                f"SELECT COUNT(*) AS cnt FROM tasks WHERE assigned_to IN ({placeholders}) AND created_at >= ?",
                (*scope_user_ids, since_30d),
            ).fetchone()["cnt"]
            or 0
        )
        monthly_completed = int(
            conn.execute(
                f"""
                SELECT COUNT(*) AS cnt
                FROM tasks
                WHERE assigned_to IN ({placeholders})
                  AND status = 'archived'
                  AND COALESCE(reviewed_at, updated_at) >= ?
                """,
                (*scope_user_ids, since_30d),
            ).fetchone()["cnt"]
            or 0
        )
        monthly_rework = int(
            conn.execute(
                f"""
                SELECT COUNT(*) AS cnt
                FROM task_history th
                JOIN tasks t ON t.id = th.task_id
                WHERE t.assigned_to IN ({placeholders})
                  AND th.event_type = 'returned_for_rework'
                  AND th.created_at >= ?
                """,
                (*scope_user_ids, since_30d),
            ).fetchone()["cnt"]
            or 0
        )
        weekly_hours_row = conn.execute(
            f"""
            SELECT
                COALESCE(SUM(CASE WHEN created_at >= ? THEN estimate_hours ELSE 0 END), 0) AS estimate_hours,
                COALESCE(SUM(CASE WHEN updated_at >= ? THEN spent_hours ELSE 0 END), 0) AS spent_hours
            FROM tasks
            WHERE assigned_to IN ({placeholders})
            """,
            (since_7d, since_7d, *scope_user_ids),
        ).fetchone()
        monthly_hours_row = conn.execute(
            f"""
            SELECT
                COALESCE(SUM(CASE WHEN created_at >= ? THEN estimate_hours ELSE 0 END), 0) AS estimate_hours,
                COALESCE(SUM(CASE WHEN updated_at >= ? THEN spent_hours ELSE 0 END), 0) AS spent_hours
            FROM tasks
            WHERE assigned_to IN ({placeholders})
            """,
            (since_30d, since_30d, *scope_user_ids),
        ).fetchone()
        execution_control = _build_execution_control(conn, scope_user_ids, now_dt)

    limit_user = 8
    limit_department = 28
    assignee_wip = []
    for r in assignee_rows:
        open_tasks = int(r["open_tasks"] or 0)
        assignee_wip.append(
            {
                "id": int(r["id"]),
                "full_name": r["full_name"],
                "username": r["username"],
                "department": r["department"],
                "open_tasks": open_tasks,
                "overdue_tasks": int(r["overdue_tasks"] or 0),
                "limit": limit_user,
                "overloaded": open_tasks > limit_user,
            }
        )

    department_wip = []
    for r in department_rows:
        open_tasks = int(r["open_tasks"] or 0)
        department_wip.append(
            {
                "department": r["department"],
                "users_count": int(r["users_count"] or 0),
                "open_tasks": open_tasks,
                "overdue_tasks": int(r["overdue_tasks"] or 0),
                "limit": limit_department,
                "overloaded": open_tasks > limit_department,
            }
        )

    completion_rate = round((completed_count / created_count) * 100, 1) if created_count > 0 else 0.0
    plan_fact = {
        "period": period,
        "created": created_count,
        "completed": completed_count,
        "rework": rework_count,
        "completion_rate": completion_rate,
        "weekly": {
            "created": weekly_created,
            "completed": weekly_completed,
            "rework": weekly_rework,
            "estimate_hours": round(float(weekly_hours_row["estimate_hours"] or 0), 1),
            "spent_hours": round(float(weekly_hours_row["spent_hours"] or 0), 1),
        },
        "monthly": {
            "created": monthly_created,
            "completed": monthly_completed,
            "rework": monthly_rework,
            "estimate_hours": round(float(monthly_hours_row["estimate_hours"] or 0), 1),
            "spent_hours": round(float(monthly_hours_row["spent_hours"] or 0), 1),
        },
    }

    capacity_items = []
    overloaded_count = 0
    for r in capacity_rows:
        low_open = int(r["low_open"] or 0)
        medium_open = int(r["medium_open"] or 0)
        high_open = int(r["high_open"] or 0)
        pending_review = int(r["pending_review"] or 0)
        overdue_open = int(r["overdue_open"] or 0)
        estimated_hours = float(r["estimate_open_hours"] or 0)
        if estimated_hours <= 0:
            estimated_hours = float(low_open * 2 + medium_open * 4 + high_open * 8 + pending_review * 1 + overdue_open * 3)
        spent_open_hours = round(float(r["spent_open_hours"] or 0), 1)
        capacity_hours = 40
        utilization = round((estimated_hours / capacity_hours), 2) if capacity_hours else 0.0
        risk = "low"
        if utilization >= 1.0:
            risk = "high"
            overloaded_count += 1
        elif utilization >= 0.75:
            risk = "medium"
        capacity_items.append(
            {
                "id": int(r["id"]),
                "full_name": r["full_name"],
                "username": r["username"],
                "department": r["department"],
                "capacity_hours_week": capacity_hours,
                "estimated_open_hours": round(float(estimated_hours), 1),
                "spent_open_hours": spent_open_hours,
                "utilization": utilization,
                "risk": risk,
                "open_tasks": low_open + medium_open + high_open,
                "overdue_tasks": overdue_open,
            }
        )

    goal_items = []
    active_goals = 0
    completed_goals = 0
    for g in goals_rows:
        linked = int(g["linked_tasks"] or 0)
        linked_done = int(g["linked_done"] or 0)
        target_value = int(g["target_value"] or 0)
        current_value = int(g["current_value"] or 0)
        if target_value > 0:
            progress = round(min(100.0, (current_value / target_value) * 100), 1)
        elif linked > 0:
            progress = round((linked_done / linked) * 100, 1)
        else:
            progress = 0.0
        status = str(g["status"] or "active")
        if status == "active":
            active_goals += 1
        if status == "completed":
            completed_goals += 1
        goal_items.append(
            {
                "id": int(g["id"]),
                "title": g["title"],
                "description": g["description"] or "",
                "owner_user_id": int(g["owner_user_id"] or 0) if g["owner_user_id"] is not None else None,
                "owner_name": g["owner_name"] or "",
                "owner_username": g["owner_username"] or "",
                "department": g["department"] or "",
                "target_value": target_value,
                "current_value": current_value,
                "status": status,
                "period_start": g["period_start"],
                "period_end": g["period_end"],
                "linked_tasks": linked,
                "linked_done": linked_done,
                "progress_percent": progress,
                "updated_at": g["updated_at"],
            }
        )

    risk_items = []
    open_risks = 0
    high_open = 0
    due_soon = 0
    due_soon_border = now_dt + timedelta(hours=72)
    for r in risks_rows:
        probability = int(r["probability"] or 1)
        impact = int(r["impact"] or 1)
        score = probability * impact
        status = str(r["status"] or "open")
        if status == "open":
            open_risks += 1
            if score >= 16:
                high_open += 1
            deadline_raw = r["response_deadline"]
            if deadline_raw:
                try:
                    deadline_dt = datetime.fromisoformat(str(deadline_raw).replace("Z", "+00:00"))
                    if deadline_dt.tzinfo is None:
                        deadline_dt = deadline_dt.replace(tzinfo=now_dt.tzinfo)
                    if deadline_dt >= now_dt and deadline_dt <= due_soon_border:
                        due_soon += 1
                except ValueError:
                    pass
        risk_items.append(
            {
                "id": int(r["id"]),
                "task_id": int(r["task_id"] or 0),
                "task_title": r["task_title"] or "",
                "title": r["title"],
                "description": r["description"] or "",
                "probability": probability,
                "impact": impact,
                "risk_score": score,
                "owner_user_id": int(r["owner_user_id"] or 0) if r["owner_user_id"] is not None else None,
                "owner_name": r["owner_name"] or "",
                "owner_username": r["owner_username"] or "",
                "response_deadline": r["response_deadline"],
                "status": status,
                "updated_at": r["updated_at"],
            }
        )

    return {
        "generated_at": now_dt.isoformat(),
        "period": period,
        "kanban": {
            "columns": kanban_columns,
            "wip_limits": {"user": limit_user, "department": limit_department},
            "assignee_wip": assignee_wip,
            "department_wip": department_wip,
        },
        "sla": {
            "overdue_open": overdue_open,
            "due_next_24h": due_next_24h,
            "avg_lead_hours_90d": round(avg_lead_hours, 2),
            "avg_cycle_hours_90d": round(avg_cycle_hours, 2),
            "mttr_hours_90d": round(mttr_hours, 2),
        },
        "plan_fact": plan_fact,
        "capacity": {
            "summary": {
                "users_total": len(capacity_items),
                "overloaded_users": overloaded_count,
            },
            "items": sorted(capacity_items, key=lambda x: (-x["utilization"], -x["overdue_tasks"], x["full_name"].lower())),
        },
        "goals": {
            "summary": {
                "total": len(goal_items),
                "active": active_goals,
                "completed": completed_goals,
            },
            "items": goal_items,
        },
        "risks": {
            "summary": {
                "total": len(risk_items),
                "open": open_risks,
                "high_open": high_open,
                "due_soon_72h": due_soon,
            },
            "items": risk_items,
        },
        "execution_control": execution_control,
        "options": {
            "users": [
                {
                    "id": int(r["id"]),
                    "full_name": r["full_name"],
                    "username": r["username"],
                    "department": r["department"],
                }
                for r in users_rows
            ],
            "tasks": [
                {
                    "id": int(r["id"]),
                    "title": r["title"],
                    "status": r["status"],
                    "assigned_to": int(r["assigned_to"]),
                    "assigned_name": r["assigned_name"],
                    "assigned_username": r["assigned_username"],
                }
                for r in tasks_rows
            ],
        },
    }


def _management_html_report(overview: dict, management: dict) -> str:
    def esc(v: object) -> str:
        return html.escape(str(v if v is not None else ""))

    pf = management.get("plan_fact", {})
    sla = management.get("sla", {})
    cap = management.get("capacity", {})
    goals = management.get("goals", {})
    risks = management.get("risks", {})
    execution_control = management.get("execution_control", {})
    kanban = management.get("kanban", {})
    summary = overview.get("summary", {})

    cap_rows = "".join(
        f"<tr><td>{esc(it['full_name'])}</td><td>{esc(it['department'])}</td><td>{esc(it['estimated_open_hours'])} / {esc(it.get('spent_open_hours', 0))}</td><td>{esc(it['capacity_hours_week'])}</td><td>{esc(it['utilization'])}</td><td>{esc(it['risk'])}</td></tr>"
        for it in cap.get("items", [])[:50]
    )
    goal_rows = "".join(
        f"<tr><td>{esc(it['title'])}</td><td>{esc(it['owner_name'] or it['owner_username'] or '-')}</td><td>{esc(it['status'])}</td><td>{esc(it['progress_percent'])}%</td><td>{esc(it['linked_done'])}/{esc(it['linked_tasks'])}</td></tr>"
        for it in goals.get("items", [])[:50]
    )
    risk_rows = "".join(
        f"<tr><td>{esc(it['title'])}</td><td>{esc(it['task_title'])}</td><td>{esc(it['risk_score'])}</td><td>{esc(it['status'])}</td><td>{esc(it['response_deadline'] or '-')}</td></tr>"
        for it in risks.get("items", [])[:60]
    )
    execution_rows = "".join(
        f"<tr><td>{esc(it['full_name'])}</td><td>{esc(it['department'])}</td><td>{esc(it['open_tasks'])}</td><td>{esc(it['no_progress_24h'])}</td><td>{esc(it['rework_rate_pct'])}%</td><td>{esc(it['plan_fact_deviation_pct'])}%</td><td>{esc(it['risk'])}</td></tr>"
        for it in execution_control.get("items", [])[:60]
    )
    kanban_rows = "".join(
        f"<li>{esc(col['status'])}: {esc(col['count'])}</li>"
        for col in kanban.get("columns", [])
    )

    return f"""<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8" />
  <title>Отчет управления проектами</title>
  <style>
    body {{ font-family: Arial, sans-serif; margin: 24px; color: #1f2937; }}
    h1,h2 {{ margin: 0 0 10px; }}
    .muted {{ color: #6b7280; margin-bottom: 16px; }}
    .grid {{ display: grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap: 12px; margin-bottom: 18px; }}
    .card {{ border: 1px solid #d1d5db; border-radius: 8px; padding: 10px 12px; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 13px; }}
    th,td {{ border: 1px solid #d1d5db; padding: 6px 8px; text-align: left; }}
    th {{ background: #f3f4f6; }}
    ul {{ margin: 0; padding-left: 20px; }}
  </style>
</head>
<body>
  <h1>Управленческий отчет по задачам</h1>
  <div class="muted">Сформирован: {esc(management.get("generated_at"))}</div>
  <div class="grid">
    <div class="card"><strong>Открытые задачи:</strong> {esc(summary.get("open_tasks", 0))}</div>
    <div class="card"><strong>Просрочено:</strong> {esc(summary.get("overdue_tasks", 0))}</div>
    <div class="card"><strong>План-факт ({esc(pf.get("period", "-"))}):</strong> создано {esc(pf.get("created", 0))}, закрыто {esc(pf.get("completed", 0))}, доработок {esc(pf.get("rework", 0))}</div>
    <div class="card"><strong>Доля закрытия:</strong> {esc(pf.get("completion_rate", 0))}%</div>
    <div class="card"><strong>SLA:</strong> overdue {esc(sla.get("overdue_open", 0))}, due 24h {esc(sla.get("due_next_24h", 0))}</div>
    <div class="card"><strong>Lead/Cycle/MTTR (часы):</strong> {esc(sla.get("avg_lead_hours_90d", 0))} / {esc(sla.get("avg_cycle_hours_90d", 0))} / {esc(sla.get("mttr_hours_90d", 0))}</div>
    <div class="card"><strong>План/факт часов (7д):</strong> {esc(pf.get("weekly", {}).get("estimate_hours", 0))} / {esc(pf.get("weekly", {}).get("spent_hours", 0))}</div>
    <div class="card"><strong>План/факт часов (30д):</strong> {esc(pf.get("monthly", {}).get("estimate_hours", 0))} / {esc(pf.get("monthly", {}).get("spent_hours", 0))}</div>
  </div>
  <h2>Kanban</h2>
  <div class="card"><ul>{kanban_rows or "<li>Нет данных</li>"}</ul></div>
  <h2>Емкость команды</h2>
  <table><thead><tr><th>Сотрудник</th><th>Отдел</th><th>План/факт, ч</th><th>Емкость, ч</th><th>Utilization</th><th>Риск</th></tr></thead><tbody>{cap_rows or "<tr><td colspan='6'>Нет данных</td></tr>"}</tbody></table>
  <h2>Цели (OKR/KPI)</h2>
  <table><thead><tr><th>Цель</th><th>Владелец</th><th>Статус</th><th>Прогресс</th><th>Выполнено задач</th></tr></thead><tbody>{goal_rows or "<tr><td colspan='5'>Нет данных</td></tr>"}</tbody></table>
  <h2>Реестр рисков</h2>
  <table><thead><tr><th>Риск</th><th>Задача</th><th>Score</th><th>Статус</th><th>Срок реакции</th></tr></thead><tbody>{risk_rows or "<tr><td colspan='5'>Нет данных</td></tr>"}</tbody></table>
  <h2>Контроль исполнения</h2>
  <table><thead><tr><th>Сотрудник</th><th>Отдел</th><th>Открытых</th><th>Без прогресса >24ч</th><th>Rework rate</th><th>Отклонение план/факт</th><th>Риск</th></tr></thead><tbody>{execution_rows or "<tr><td colspan='7'>Нет данных</td></tr>"}</tbody></table>
</body>
</html>"""


@router.get("/api/reports/overview")
def reports_overview(user=Depends(current_user)) -> dict:
    process_all_automations()
    with db_conn() as conn:
        _, scope_user_ids = _user_scope(conn, user)
    return _build_overview(scope_user_ids)


@router.get("/api/reports/management")
def reports_management(
    period: str = Query(default="week", pattern="^(week|month)$"),
    user=Depends(current_user),
) -> dict:
    process_all_automations()
    with db_conn() as conn:
        _, scope_user_ids = _user_scope(conn, user)
    return _build_management_snapshot(user, scope_user_ids, period=period)


@router.get("/api/reports/management/export")
def export_management_report(
    format: str = Query(default="json", pattern="^(json|html|pdf)$"),
    period: str = Query(default="week", pattern="^(week|month)$"),
    user=Depends(current_user),
) -> Response:
    process_all_automations()
    with db_conn() as conn:
        _, scope_user_ids = _user_scope(conn, user)
    overview = _build_overview(scope_user_ids)
    management = _build_management_snapshot(user, scope_user_ids, period=period)
    stamp = now_utc().strftime("%Y%m%d_%H%M%S")

    if format == "json":
        payload = {
            "generated_at": now_utc().isoformat(),
            "overview": overview,
            "management": management,
        }
        return Response(
            content=json.dumps(payload, ensure_ascii=False, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="management_report_{stamp}.json"'},
        )

    # "pdf" отдаем как печатную HTML-форму, которую можно сохранить как PDF из браузера.
    html_body = _management_html_report(overview, management)
    extension = "pdf.html" if format == "pdf" else "html"
    return Response(
        content=html_body,
        media_type="text/html; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="management_report_{stamp}.{extension}"'},
    )


@router.post("/api/reports/goals")
def create_goal(payload: GoalCreatePayload, request: Request, user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        _, scope_user_ids = _user_scope(conn, user)
        scope = set(scope_user_ids)
        owner_id = int(payload.owner_user_id or user["id"])
        owner_row = conn.execute("SELECT id, department FROM users WHERE id = ? AND is_active = 1", (owner_id,)).fetchone()
        if not owner_row:
            raise HTTPException(status_code=400, detail="Владелец цели не найден")
        if user["role"] != "admin" and owner_id not in scope:
            raise HTTPException(status_code=403, detail="Нельзя назначить владельца цели вне вашего контура")

        ts = now_utc().isoformat()
        department = (payload.department or "").strip() or (owner_row["department"] or "")
        status = payload.status or "active"
        conn.execute(
            """
            INSERT INTO project_goals (
                title, description, owner_user_id, department, target_value, current_value, status, period_start, period_end, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.title.strip(),
                payload.description.strip(),
                owner_id,
                department,
                int(payload.target_value or 0),
                int(payload.current_value or 0),
                status,
                _normalize_iso(payload.period_start),
                _normalize_iso(payload.period_end),
                ts,
                ts,
            ),
        )
        goal_id = int(conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])

    audit_log(int(user["id"]), "GOAL_CREATED", {"goal_id": goal_id, "owner_user_id": owner_id}, request.client.host if request.client else None)
    return {"message": "Цель создана", "goal_id": goal_id}


@router.patch("/api/reports/goals/{goal_id}")
def update_goal(goal_id: int, payload: GoalUpdatePayload, request: Request, user=Depends(current_user)) -> dict:
    raw = payload.model_dump(exclude_none=True)
    if not raw:
        return {"message": "Нет изменений"}

    with db_conn() as conn:
        _, scope_user_ids = _user_scope(conn, user)
        goal = conn.execute("SELECT * FROM project_goals WHERE id = ?", (int(goal_id),)).fetchone()
        if not goal:
            raise HTTPException(status_code=404, detail="Цель не найдена")
        if not _goal_is_visible(str(user["role"]), scope_user_ids, goal):
            raise HTTPException(status_code=403, detail="Нет доступа к цели")

        updates: list[str] = []
        params: list[object] = []
        for key in ("title", "description", "department", "target_value", "current_value", "status"):
            if key in raw:
                updates.append(f"{key} = ?")
                value = raw[key]
                if key in {"title", "description", "department", "status"} and isinstance(value, str):
                    value = value.strip()
                params.append(value)

        if "owner_user_id" in raw:
            owner_id = int(raw["owner_user_id"] or 0)
            owner_row = conn.execute("SELECT id FROM users WHERE id = ? AND is_active = 1", (owner_id,)).fetchone()
            if not owner_row:
                raise HTTPException(status_code=400, detail="Владелец цели не найден")
            if user["role"] != "admin" and owner_id not in set(scope_user_ids):
                raise HTTPException(status_code=403, detail="Нельзя назначить владельца цели вне вашего контура")
            updates.append("owner_user_id = ?")
            params.append(owner_id)

        if "period_start" in raw:
            updates.append("period_start = ?")
            params.append(_normalize_iso(raw["period_start"]))
        if "period_end" in raw:
            updates.append("period_end = ?")
            params.append(_normalize_iso(raw["period_end"]))

        if not updates:
            return {"message": "Нет изменений"}
        updates.append("updated_at = ?")
        params.append(now_utc().isoformat())
        params.append(int(goal_id))
        conn.execute(f"UPDATE project_goals SET {', '.join(updates)} WHERE id = ?", tuple(params))

    audit_log(int(user["id"]), "GOAL_UPDATED", {"goal_id": int(goal_id), "fields": list(raw.keys())}, request.client.host if request.client else None)
    return {"message": "Цель обновлена"}


@router.delete("/api/reports/goals/{goal_id}")
def delete_goal(goal_id: int, request: Request, user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        _, scope_user_ids = _user_scope(conn, user)
        goal = conn.execute("SELECT * FROM project_goals WHERE id = ?", (int(goal_id),)).fetchone()
        if not goal:
            raise HTTPException(status_code=404, detail="Цель не найдена")
        if not _goal_is_visible(str(user["role"]), scope_user_ids, goal):
            raise HTTPException(status_code=403, detail="Нет доступа к цели")
        conn.execute("DELETE FROM project_goals WHERE id = ?", (int(goal_id),))

    audit_log(int(user["id"]), "GOAL_DELETED", {"goal_id": int(goal_id)}, request.client.host if request.client else None)
    return {"message": "Цель удалена"}


@router.post("/api/reports/goals/{goal_id}/links")
def link_task_to_goal(goal_id: int, payload: GoalTaskLinkPayload, request: Request, user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        _, scope_user_ids = _user_scope(conn, user)
        scope = set(scope_user_ids)
        goal = conn.execute("SELECT * FROM project_goals WHERE id = ?", (int(goal_id),)).fetchone()
        if not goal:
            raise HTTPException(status_code=404, detail="Цель не найдена")
        if not _goal_is_visible(str(user["role"]), scope_user_ids, goal):
            raise HTTPException(status_code=403, detail="Нет доступа к цели")

        task = conn.execute("SELECT id, assigned_to FROM tasks WHERE id = ?", (int(payload.task_id),)).fetchone()
        if not task:
            raise HTTPException(status_code=404, detail="Задача не найдена")
        if user["role"] != "admin" and int(task["assigned_to"] or 0) not in scope:
            raise HTTPException(status_code=403, detail="Нельзя привязать задачу вне вашего контура")

        conn.execute(
            "INSERT OR IGNORE INTO goal_task_links (goal_id, task_id, created_at) VALUES (?, ?, ?)",
            (int(goal_id), int(payload.task_id), now_utc().isoformat()),
        )
        conn.execute("UPDATE project_goals SET updated_at = ? WHERE id = ?", (now_utc().isoformat(), int(goal_id)))

    audit_log(int(user["id"]), "GOAL_TASK_LINKED", {"goal_id": int(goal_id), "task_id": int(payload.task_id)}, request.client.host if request.client else None)
    return {"message": "Задача привязана к цели"}


@router.delete("/api/reports/goals/{goal_id}/links/{task_id}")
def unlink_task_from_goal(goal_id: int, task_id: int, request: Request, user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        _, scope_user_ids = _user_scope(conn, user)
        goal = conn.execute("SELECT * FROM project_goals WHERE id = ?", (int(goal_id),)).fetchone()
        if not goal:
            raise HTTPException(status_code=404, detail="Цель не найдена")
        if not _goal_is_visible(str(user["role"]), scope_user_ids, goal):
            raise HTTPException(status_code=403, detail="Нет доступа к цели")
        conn.execute("DELETE FROM goal_task_links WHERE goal_id = ? AND task_id = ?", (int(goal_id), int(task_id)))
        conn.execute("UPDATE project_goals SET updated_at = ? WHERE id = ?", (now_utc().isoformat(), int(goal_id)))

    audit_log(int(user["id"]), "GOAL_TASK_UNLINKED", {"goal_id": int(goal_id), "task_id": int(task_id)}, request.client.host if request.client else None)
    return {"message": "Связь цели и задачи удалена"}


@router.post("/api/reports/risks")
def create_task_risk(payload: TaskRiskCreatePayload, request: Request, user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        _, scope_user_ids = _user_scope(conn, user)
        scope = set(scope_user_ids)
        task = conn.execute("SELECT id, assigned_to FROM tasks WHERE id = ?", (int(payload.task_id),)).fetchone()
        if not task:
            raise HTTPException(status_code=404, detail="Задача не найдена")
        if user["role"] != "admin" and int(task["assigned_to"] or 0) not in scope:
            raise HTTPException(status_code=403, detail="Нет доступа к задаче")

        owner_id = int(payload.owner_user_id or task["assigned_to"])
        owner_row = conn.execute("SELECT id FROM users WHERE id = ? AND is_active = 1", (owner_id,)).fetchone()
        if not owner_row:
            raise HTTPException(status_code=400, detail="Владелец риска не найден")
        if user["role"] != "admin" and owner_id not in scope:
            raise HTTPException(status_code=403, detail="Нельзя назначить владельца риска вне вашего контура")

        ts = now_utc().isoformat()
        status = payload.status or "open"
        conn.execute(
            """
            INSERT INTO task_risks (
                task_id, title, description, probability, impact, owner_user_id, response_deadline, status, created_by, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(payload.task_id),
                payload.title.strip(),
                payload.description.strip(),
                int(payload.probability),
                int(payload.impact),
                owner_id,
                _normalize_iso(payload.response_deadline),
                status,
                int(user["id"]),
                ts,
                ts,
            ),
        )
        risk_id = int(conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])

    audit_log(int(user["id"]), "TASK_RISK_CREATED", {"risk_id": risk_id, "task_id": int(payload.task_id)}, request.client.host if request.client else None)
    return {"message": "Риск добавлен", "risk_id": risk_id}


@router.patch("/api/reports/risks/{risk_id}")
def update_task_risk(risk_id: int, payload: TaskRiskUpdatePayload, request: Request, user=Depends(current_user)) -> dict:
    raw = payload.model_dump(exclude_none=True)
    if not raw:
        return {"message": "Нет изменений"}

    with db_conn() as conn:
        _, scope_user_ids = _user_scope(conn, user)
        risk = conn.execute(
            """
            SELECT r.*, t.assigned_to
            FROM task_risks r
            LEFT JOIN tasks t ON t.id = r.task_id
            WHERE r.id = ?
            """,
            (int(risk_id),),
        ).fetchone()
        if not risk:
            raise HTTPException(status_code=404, detail="Риск не найден")
        if not _risk_is_visible(str(user["role"]), scope_user_ids, risk):
            raise HTTPException(status_code=403, detail="Нет доступа к риску")

        updates: list[str] = []
        params: list[object] = []
        for key in ("title", "description", "probability", "impact", "status"):
            if key in raw:
                updates.append(f"{key} = ?")
                val = raw[key]
                if key in {"title", "description", "status"} and isinstance(val, str):
                    val = val.strip()
                params.append(val)

        if "owner_user_id" in raw:
            owner_id = int(raw["owner_user_id"] or 0)
            owner_row = conn.execute("SELECT id FROM users WHERE id = ? AND is_active = 1", (owner_id,)).fetchone()
            if not owner_row:
                raise HTTPException(status_code=400, detail="Владелец риска не найден")
            if user["role"] != "admin" and owner_id not in set(scope_user_ids):
                raise HTTPException(status_code=403, detail="Нельзя назначить владельца риска вне вашего контура")
            updates.append("owner_user_id = ?")
            params.append(owner_id)

        if "response_deadline" in raw:
            updates.append("response_deadline = ?")
            params.append(_normalize_iso(raw["response_deadline"]))

        if not updates:
            return {"message": "Нет изменений"}
        updates.append("updated_at = ?")
        params.append(now_utc().isoformat())
        params.append(int(risk_id))
        conn.execute(f"UPDATE task_risks SET {', '.join(updates)} WHERE id = ?", tuple(params))

    audit_log(int(user["id"]), "TASK_RISK_UPDATED", {"risk_id": int(risk_id), "fields": list(raw.keys())}, request.client.host if request.client else None)
    return {"message": "Риск обновлен"}


@router.delete("/api/reports/risks/{risk_id}")
def delete_task_risk(risk_id: int, request: Request, user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        _, scope_user_ids = _user_scope(conn, user)
        risk = conn.execute(
            """
            SELECT r.*, t.assigned_to
            FROM task_risks r
            LEFT JOIN tasks t ON t.id = r.task_id
            WHERE r.id = ?
            """,
            (int(risk_id),),
        ).fetchone()
        if not risk:
            raise HTTPException(status_code=404, detail="Риск не найден")
        if not _risk_is_visible(str(user["role"]), scope_user_ids, risk):
            raise HTTPException(status_code=403, detail="Нет доступа к риску")
        conn.execute("DELETE FROM task_risks WHERE id = ?", (int(risk_id),))

    audit_log(int(user["id"]), "TASK_RISK_DELETED", {"risk_id": int(risk_id)}, request.client.host if request.client else None)
    return {"message": "Риск удален"}
