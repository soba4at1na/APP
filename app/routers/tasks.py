import json
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.core.automation import process_all_automations
from app.core.auth import audit_log, current_user, require_admin
from app.core.db import db_conn, now_utc
from app.core.security_monitor import enforce_security_monitor
from app.core.task_history import list_task_history, record_task_event
from app.schemas import (
    TaskCreatePayload,
    TaskRequestCreatePayload,
    TaskRequestDecisionPayload,
    TaskReviewPayload,
    TaskUpdatePayload,
)

router = APIRouter(tags=["tasks"])


def normalize_due_date(value: str | None) -> str | None:
    raw = (value or "").strip()
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Некорректная дата задачи") from exc
    if dt.year < 2000 or dt.year > 2099:
        raise HTTPException(status_code=400, detail="Год задачи должен быть в диапазоне 2000-2099")
    return dt.isoformat()


def _is_org_head(conn, user_id: int) -> bool:
    row = conn.execute("SELECT 1 FROM org_units WHERE head_user_id = ? LIMIT 1", (user_id,)).fetchone()
    return bool(row)


def _managed_unit_ids(conn, head_user_id: int) -> list[int]:
    rows = conn.execute(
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
        (head_user_id,),
    ).fetchall()
    return [int(r["id"]) for r in rows]


def _managed_users(conn, head_user_id: int) -> list[dict]:
    unit_ids = _managed_unit_ids(conn, head_user_id)
    if not unit_ids:
        return []
    placeholders = ",".join("?" for _ in unit_ids)
    rows = conn.execute(
        f"""
        SELECT u.id, u.username, u.full_name, u.position, u.department, u.org_unit_id, ou.name AS org_unit_name
        FROM users u
        LEFT JOIN org_units ou ON ou.id = u.org_unit_id
        WHERE u.is_active = 1
          AND u.id != ?
          AND u.org_unit_id IN ({placeholders})
        ORDER BY u.full_name COLLATE NOCASE
        """,
        (head_user_id, *unit_ids),
    ).fetchall()
    return [
        {
            "id": int(r["id"]),
            "username": r["username"],
            "full_name": r["full_name"],
            "position": r["position"] or "",
            "department": r["department"] or "",
            "org_unit_id": r["org_unit_id"],
            "org_unit_name": r["org_unit_name"] or "",
        }
        for r in rows
    ]


def _workload_by_user_ids(conn, user_ids: list[int]) -> dict[int, dict]:
    if not user_ids:
        return {}
    placeholders = ",".join("?" for _ in user_ids)
    rows = conn.execute(
        f"""
        SELECT
            assigned_to AS user_id,
            SUM(CASE WHEN status IN ('new','in_progress','rework','overdue') THEN 1 ELSE 0 END) AS active_tasks,
            SUM(CASE WHEN status = 'pending_review' THEN 1 ELSE 0 END) AS pending_review_tasks,
            SUM(CASE WHEN status = 'overdue' THEN 1 ELSE 0 END) AS overdue_tasks,
            SUM(CASE WHEN status IN ('new','in_progress','pending_review','rework','overdue') THEN 1 ELSE 0 END) AS open_total,
            SUM(CASE WHEN status IN ('new','in_progress','pending_review','rework','overdue') AND priority = 'high' THEN 1 ELSE 0 END) AS high_priority_open
        FROM tasks
        WHERE assigned_to IN ({placeholders})
        GROUP BY assigned_to
        """,
        tuple(user_ids),
    ).fetchall()
    result = {
        int(uid): {
            "active_tasks": 0,
            "pending_review_tasks": 0,
            "overdue_tasks": 0,
            "open_total": 0,
            "high_priority_open": 0,
        }
        for uid in user_ids
    }
    for row in rows:
        uid = int(row["user_id"])
        result[uid] = {
            "active_tasks": int(row["active_tasks"] or 0),
            "pending_review_tasks": int(row["pending_review_tasks"] or 0),
            "overdue_tasks": int(row["overdue_tasks"] or 0),
            "open_total": int(row["open_total"] or 0),
            "high_priority_open": int(row["high_priority_open"] or 0),
        }
    return result


def _effective_task_acceptor_id(
    conn,
    *,
    task_id: int,
    created_by: int | None,
    acceptor_user_id: int | None,
) -> int:
    if acceptor_user_id is not None:
        return int(acceptor_user_id)
    row = conn.execute(
        """
        SELECT tr.requester_id
        FROM task_history th
        JOIN task_requests tr
          ON tr.id = CAST(json_extract(th.metadata, '$.task_request_id') AS INTEGER)
        WHERE th.task_id = ?
          AND th.event_type = 'created'
          AND json_extract(th.metadata, '$.source') = 'task_request'
        ORDER BY th.id DESC
        LIMIT 1
        """,
        (int(task_id),),
    ).fetchone()
    if row and row["requester_id"] is not None:
        return int(row["requester_id"])
    return int(created_by or 0)


def _notify_user(conn, user_id: int, kind: str, title: str, message: str, payload: dict | None = None) -> None:
    conn.execute(
        """
        INSERT INTO notifications (user_id, kind, title, message, payload, dedupe_key, is_read, created_at)
        VALUES (?, ?, ?, ?, ?, NULL, 0, ?)
        """,
        (
            int(user_id),
            kind,
            title,
            message,
            json.dumps(payload or {}, ensure_ascii=False),
            now_utc().isoformat(),
        ),
    )


def _requester_can_target(conn, requester_id: int, target_user_id: int) -> bool:
    if int(requester_id) == int(target_user_id):
        return False
    managed = {int(u["id"]) for u in _managed_users(conn, requester_id)}
    return int(target_user_id) in managed


def _task_event_for_status_change(prev_status: str, next_status: str, actor_role: str) -> str:
    if prev_status == next_status:
        return "updated"
    if next_status == "in_progress":
        return "work_started"
    if next_status == "pending_review":
        return "submitted_for_review"
    if next_status == "archived":
        return "approved" if actor_role == "admin" else "status_changed"
    if next_status == "rework":
        return "returned_for_rework" if actor_role == "admin" else "status_changed"
    if next_status == "overdue":
        return "sla_escalated"
    return "status_changed"


@router.get("/api/tasks")
def list_tasks(
    status: str | None = Query(default=None, pattern="^(new|in_progress|pending_review|done|archived|rework|overdue)$"),
    priority: str | None = Query(default=None, pattern="^(low|medium|high)$"),
    assigned_to: int | None = Query(default=None, ge=1),
    user=Depends(current_user),
) -> dict:
    process_all_automations()
    with db_conn() as conn:
        if user["role"] == "admin":
            query = """
                WITH task_base AS (
                    SELECT
                        t.*,
                        COALESCE(
                            t.acceptor_user_id,
                            (
                                SELECT tr.requester_id
                                FROM task_history th
                                JOIN task_requests tr
                                  ON tr.id = CAST(json_extract(th.metadata, '$.task_request_id') AS INTEGER)
                                WHERE th.task_id = t.id
                                  AND th.event_type = 'created'
                                  AND json_extract(th.metadata, '$.source') = 'task_request'
                                ORDER BY th.id DESC
                                LIMIT 1
                            ),
                            t.created_by
                        ) AS effective_acceptor_id
                    FROM tasks t
                )
                SELECT
                    tb.*,
                    ua.full_name AS assigned_name,
                    uc.full_name AS creator_name,
                    ur.full_name AS reviewer_name,
                    up.full_name AS acceptor_name
                FROM task_base tb
                JOIN users ua ON ua.id = tb.assigned_to
                JOIN users uc ON uc.id = tb.created_by
                LEFT JOIN users ur ON ur.id = tb.reviewed_by
                LEFT JOIN users up ON up.id = tb.effective_acceptor_id
                WHERE 1=1
            """
            params: list[object] = []
            if status:
                query += " AND tb.status = ?"
                params.append(status)
            if priority:
                query += " AND tb.priority = ?"
                params.append(priority)
            if assigned_to:
                query += " AND tb.assigned_to = ?"
                params.append(assigned_to)
            query += """
                ORDER BY
                    CASE tb.status
                        WHEN 'new' THEN 1
                        WHEN 'overdue' THEN 2
                        WHEN 'in_progress' THEN 3
                        WHEN 'pending_review' THEN 4
                        WHEN 'rework' THEN 5
                        ELSE 6
                    END,
                    tb.created_at DESC
            """
            rows = conn.execute(query, tuple(params)).fetchall()
        else:
            query = """
                WITH task_base AS (
                    SELECT
                        t.*,
                        COALESCE(
                            t.acceptor_user_id,
                            (
                                SELECT tr.requester_id
                                FROM task_history th
                                JOIN task_requests tr
                                  ON tr.id = CAST(json_extract(th.metadata, '$.task_request_id') AS INTEGER)
                                WHERE th.task_id = t.id
                                  AND th.event_type = 'created'
                                  AND json_extract(th.metadata, '$.source') = 'task_request'
                                ORDER BY th.id DESC
                                LIMIT 1
                            ),
                            t.created_by
                        ) AS effective_acceptor_id
                    FROM tasks t
                )
                SELECT
                    tb.*,
                    ua.full_name AS assigned_name,
                    uc.full_name AS creator_name,
                    ur.full_name AS reviewer_name,
                    up.full_name AS acceptor_name
                FROM task_base tb
                JOIN users ua ON ua.id = tb.assigned_to
                JOIN users uc ON uc.id = tb.created_by
                LEFT JOIN users ur ON ur.id = tb.reviewed_by
                LEFT JOIN users up ON up.id = tb.effective_acceptor_id
                WHERE (
                    (tb.assigned_to = ? AND tb.status NOT IN ('pending_review','archived','done'))
                    OR
                    (tb.status = 'pending_review' AND tb.effective_acceptor_id = ?)
                )
            """
            params = [user["id"], user["id"]]
            if status:
                query += " AND tb.status = ?"
                params.append(status)
            if priority:
                query += " AND tb.priority = ?"
                params.append(priority)
            if assigned_to and int(assigned_to) != int(user["id"]):
                return {"items": []}
            query += """
                ORDER BY
                    CASE tb.status
                        WHEN 'new' THEN 1
                        WHEN 'overdue' THEN 2
                        WHEN 'in_progress' THEN 3
                        WHEN 'rework' THEN 4
                        ELSE 5
                    END,
                    tb.created_at DESC
            """
            rows = conn.execute(query, tuple(params)).fetchall()

    return {
        "items": [
            {
                "id": r["id"],
                "title": r["title"],
                "description": r["description"],
                "assigned_to": r["assigned_to"],
                "assigned_name": r["assigned_name"],
                "creator_id": r["created_by"],
                "creator_name": r["creator_name"],
                "reviewer_id": r["reviewed_by"],
                "acceptor_id": int(r["effective_acceptor_id"] or 0),
                "acceptor_name": r["acceptor_name"] or r["creator_name"],
                "priority": r["priority"],
                "status": r["status"],
                "due_date": r["due_date"],
                "created_at": r["created_at"],
                "executor_comment": r["executor_comment"] or "",
                "review_comment": r["review_comment"] or "",
                "reviewed_at": r["reviewed_at"],
                "reviewer_name": r["reviewer_name"] or "",
                "can_edit": user["role"] == "admin" or r["assigned_to"] == user["id"],
                "can_review": (
                    str(r["status"] or "") == "pending_review"
                    and int(r["effective_acceptor_id"] or 0) == int(user["id"])
                ),
            }
            for r in rows
        ]
    }


@router.get("/api/tasks/{task_id}/history")
def get_task_history(task_id: int, user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        task = conn.execute(
            "SELECT id, assigned_to, status, acceptor_user_id, created_by FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        if not task:
            raise HTTPException(status_code=404, detail="Задача не найдена")
        reviewer_id = _effective_task_acceptor_id(
            conn,
            task_id=int(task["id"]),
            created_by=task["created_by"],
            acceptor_user_id=task["acceptor_user_id"],
        )
        can_review = str(task["status"] or "") == "pending_review" and reviewer_id == int(user["id"])
        if user["role"] != "admin" and int(task["assigned_to"]) != int(user["id"]) and not can_review:
            raise HTTPException(status_code=403, detail="Нет прав на просмотр истории задачи")
        items = list_task_history(conn, int(task_id), limit=120)
    return {"items": items}


@router.get("/api/tasks/manageable-users")
def list_manageable_users(user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        if user["role"] == "admin":
            rows = conn.execute(
                """
                SELECT u.id, u.username, u.full_name, u.position, u.department, u.org_unit_id, ou.name AS org_unit_name
                FROM users u
                LEFT JOIN org_units ou ON ou.id = u.org_unit_id
                WHERE u.is_active = 1
                ORDER BY u.full_name COLLATE NOCASE
                """
            ).fetchall()
            user_ids = [int(r["id"]) for r in rows]
            workload_map = _workload_by_user_ids(conn, user_ids)
            return {
                "items": [
                    {
                        "id": int(r["id"]),
                        "username": r["username"],
                        "full_name": r["full_name"],
                        "position": r["position"] or "",
                        "department": r["department"] or "",
                        "org_unit_id": r["org_unit_id"],
                        "org_unit_name": r["org_unit_name"] or "",
                        "workload": workload_map.get(int(r["id"]), {}),
                    }
                    for r in rows
                ],
                "is_org_head": True,
            }

        if not _is_org_head(conn, int(user["id"])):
            return {"items": [], "is_org_head": False}
        items = _managed_users(conn, int(user["id"]))
        user_ids = [int(item["id"]) for item in items]
        workload_map = _workload_by_user_ids(conn, user_ids)
        for item in items:
            item["workload"] = workload_map.get(int(item["id"]), {})
        return {"items": items, "is_org_head": True}


@router.get("/api/tasks/workload")
def task_workload(user=Depends(current_user)) -> dict:
    process_all_automations()
    with db_conn() as conn:
        if user["role"] == "admin":
            rows = conn.execute(
                """
                SELECT u.id, u.username, u.full_name, u.department, u.org_unit_id, ou.name AS org_unit_name
                FROM users u
                LEFT JOIN org_units ou ON ou.id = u.org_unit_id
                WHERE u.is_active = 1
                ORDER BY u.full_name COLLATE NOCASE
                """
            ).fetchall()
        elif _is_org_head(conn, int(user["id"])):
            managed = _managed_users(conn, int(user["id"]))
            managed_ids = [int(item["id"]) for item in managed]
            if int(user["id"]) not in managed_ids:
                managed_ids.append(int(user["id"]))
            placeholders = ",".join("?" for _ in managed_ids)
            rows = conn.execute(
                f"""
                SELECT u.id, u.username, u.full_name, u.department, u.org_unit_id, ou.name AS org_unit_name
                FROM users u
                LEFT JOIN org_units ou ON ou.id = u.org_unit_id
                WHERE u.is_active = 1 AND u.id IN ({placeholders})
                ORDER BY u.full_name COLLATE NOCASE
                """,
                tuple(managed_ids),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT u.id, u.username, u.full_name, u.department, u.org_unit_id, ou.name AS org_unit_name
                FROM users u
                LEFT JOIN org_units ou ON ou.id = u.org_unit_id
                WHERE u.id = ?
                """,
                (int(user["id"]),),
            ).fetchall()

        user_ids = [int(r["id"]) for r in rows]
        workload_map = _workload_by_user_ids(conn, user_ids)
        items: list[dict] = []
        departments: dict[str, dict] = {}
        for row in rows:
            uid = int(row["id"])
            wl = workload_map.get(uid, {})
            entry = {
                "id": uid,
                "username": row["username"],
                "full_name": row["full_name"],
                "department": row["department"] or "Без отдела",
                "org_unit_id": row["org_unit_id"],
                "org_unit_name": row["org_unit_name"] or "",
                "workload": {
                    "active_tasks": int(wl.get("active_tasks", 0)),
                    "pending_review_tasks": int(wl.get("pending_review_tasks", 0)),
                    "overdue_tasks": int(wl.get("overdue_tasks", 0)),
                    "open_total": int(wl.get("open_total", 0)),
                    "high_priority_open": int(wl.get("high_priority_open", 0)),
                },
            }
            items.append(entry)
            dep = entry["department"]
            if dep not in departments:
                departments[dep] = {
                    "department": dep,
                    "users_count": 0,
                    "active_tasks": 0,
                    "pending_review_tasks": 0,
                    "overdue_tasks": 0,
                    "open_total": 0,
                    "high_priority_open": 0,
                }
            departments[dep]["users_count"] += 1
            for key in ("active_tasks", "pending_review_tasks", "overdue_tasks", "open_total", "high_priority_open"):
                departments[dep][key] += int(entry["workload"][key])

        week_since = (now_utc() - timedelta(days=7)).isoformat()
        if user_ids:
            dep_placeholders = ",".join("?" for _ in user_ids)
            weekly_rows = conn.execute(
                f"""
                SELECT
                    COALESCE(u.department, 'Без отдела') AS department,
                    SUM(CASE WHEN t.created_at >= ? THEN 1 ELSE 0 END) AS created_7d,
                    SUM(CASE WHEN t.status = 'archived' AND COALESCE(t.reviewed_at, t.updated_at) >= ? THEN 1 ELSE 0 END) AS completed_7d,
                    SUM(CASE WHEN t.status = 'rework' AND COALESCE(t.reviewed_at, t.updated_at) >= ? THEN 1 ELSE 0 END) AS returned_rework_7d
                FROM users u
                LEFT JOIN tasks t ON t.assigned_to = u.id
                WHERE u.is_active = 1
                  AND u.id IN ({dep_placeholders})
                GROUP BY COALESCE(u.department, 'Без отдела')
                """,
                (week_since, week_since, week_since, *user_ids),
            ).fetchall()
        else:
            weekly_rows = []

        weekly_by_dep = {
            (r["department"] or "Без отдела"): {
                "created_7d": int(r["created_7d"] or 0),
                "completed_7d": int(r["completed_7d"] or 0),
                "returned_rework_7d": int(r["returned_rework_7d"] or 0),
            }
            for r in weekly_rows
        }
        for dep_name, dep_data in departments.items():
            dep_data.update(weekly_by_dep.get(dep_name, {"created_7d": 0, "completed_7d": 0, "returned_rework_7d": 0}))

    return {
        "items": items,
        "departments": list(departments.values()),
    }


@router.post("/api/tasks")
def create_task(payload: TaskCreatePayload, request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)
    monitor_result = enforce_security_monitor(
        user=user,
        action="task_create",
        resource_type="task",
        resource_id=None,
        ip_address=request.client.host if request.client else None,
        content_texts=[payload.title.strip(), payload.description.strip()],
        metadata={"assigned_to": int(payload.assigned_to), "priority": payload.priority},
    )
    with db_conn() as conn:
        assignee = conn.execute("SELECT id FROM users WHERE id = ? AND is_active = 1", (payload.assigned_to,)).fetchone()
        if not assignee:
            raise HTTPException(status_code=400, detail="Назначенный пользователь не найден")

        ts = now_utc().isoformat()
        due_date = normalize_due_date(payload.due_date)
        conn.execute(
            """
            INSERT INTO tasks (title, description, assigned_to, created_by, acceptor_user_id, priority, status, due_date, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 'new', ?, ?, ?)
            """,
            (
                payload.title.strip(),
                payload.description.strip(),
                payload.assigned_to,
                user["id"],
                user["id"],
                payload.priority,
                due_date,
                ts,
                ts,
            ),
        )
        task_id = int(conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
        record_task_event(
            conn,
            task_id,
            event_type="created",
            changed_by=int(user["id"]),
            to_status="new",
            comment="Задача создана администратором",
            metadata={"source": "admin_create", "priority": payload.priority, "due_date": due_date},
            created_at=ts,
        )
        _notify_user(
            conn,
            int(payload.assigned_to),
            "task_assigned",
            "Новая задача",
            f"Вам назначена задача «{payload.title.strip()}».",
            {"task_id": int(task_id), "priority": payload.priority},
        )

    audit_log(user["id"], "TASK_CREATED", payload.model_dump(), request.client.host if request.client else None)
    process_all_automations()
    return {"message": "Задача создана", "security_monitor": monitor_result}


@router.patch("/api/tasks/{task_id}")
def update_task(task_id: int, payload: TaskUpdatePayload, request: Request, user=Depends(current_user)) -> dict:
    raw_payload = payload.model_dump()
    monitor_texts = []
    for field_name in ("title", "description", "review_comment", "executor_comment"):
        value = raw_payload.get(field_name)
        if isinstance(value, str) and value.strip():
            monitor_texts.append(value.strip())
    monitor_result = enforce_security_monitor(
        user=user,
        action="task_update",
        resource_type="task",
        resource_id=str(task_id),
        ip_address=request.client.host if request.client else None,
        content_texts=monitor_texts,
        metadata={"fields": [k for k, v in raw_payload.items() if v is not None]},
    )

    with db_conn() as conn:
        task = conn.execute(
            """
            SELECT
                id, title, description, assigned_to, created_by, priority, status,
                due_date, executor_comment, review_comment, updated_at, acceptor_user_id
            FROM tasks
            WHERE id = ?
            """,
            (task_id,),
        ).fetchone()
        if not task:
            raise HTTPException(status_code=404, detail="Задача не найдена")

        if user["role"] != "admin" and task["assigned_to"] != user["id"]:
            raise HTTPException(status_code=403, detail="Нет прав на изменение")

        updates: list[str] = []
        params: list[object] = []

        allowed_for_employee = {"status", "executor_comment"}
        allowed_fields = {
            "title",
            "description",
            "priority",
            "status",
            "assigned_to",
            "due_date",
            "review_comment",
            "executor_comment",
        } if user["role"] == "admin" else allowed_for_employee

        target_status = raw_payload.get("status")
        if user["role"] != "admin" and target_status == "pending_review":
            raw_comment = raw_payload.get("executor_comment")
            candidate = (raw_comment if raw_comment is not None else task["executor_comment"] or "").strip()
            if not candidate:
                raise HTTPException(status_code=400, detail="При отправке на проверку добавьте комментарий о выполнении")

        for field, value in raw_payload.items():
            if value is None or field not in allowed_fields:
                continue
            if field in {"title", "description", "review_comment", "executor_comment"}:
                value = value.strip()
            if field == "status" and user["role"] != "admin":
                if value not in {"in_progress", "pending_review"}:
                    raise HTTPException(status_code=400, detail="Сотрудник может отправлять задачу только в работу или на проверку")
            if field == "assigned_to":
                assignee = conn.execute("SELECT id FROM users WHERE id = ? AND is_active = 1", (value,)).fetchone()
                if not assignee:
                    raise HTTPException(status_code=400, detail="Назначенный пользователь не найден")
            if field == "due_date":
                value = normalize_due_date(value)
                updates.append("deadline_reminded_at = NULL")
            updates.append(f"{field} = ?")
            params.append(value)

        if user["role"] != "admin" and target_status == "pending_review":
            updates.append("reviewed_by = NULL")
            updates.append("reviewed_at = NULL")

        if not updates:
            raise HTTPException(status_code=400, detail="Нет данных для обновления")

        updates.append("updated_at = ?")
        update_ts = now_utc().isoformat()
        params.append(update_ts)
        params.append(task_id)
        conn.execute(f"UPDATE tasks SET {', '.join(updates)} WHERE id = ?", tuple(params))

        updated_task = conn.execute(
            """
            SELECT
                id, title, description, assigned_to, created_by, priority, status,
                due_date, executor_comment, review_comment, acceptor_user_id
            FROM tasks
            WHERE id = ?
            """,
            (task_id,),
        ).fetchone()

        prev_status = str(task["status"] or "")
        next_status = str(updated_task["status"] or "")
        if prev_status != next_status:
            event_comment = ""
            if next_status == "pending_review":
                event_comment = (updated_task["executor_comment"] or "").strip() or "Исполнитель отправил задачу на проверку"
                reviewer_id = _effective_task_acceptor_id(
                    conn,
                    task_id=int(updated_task["id"]),
                    created_by=updated_task["created_by"],
                    acceptor_user_id=updated_task["acceptor_user_id"],
                )
                if reviewer_id > 0:
                    _notify_user(
                        conn,
                        reviewer_id,
                        "task_pending_review",
                        "Задача ожидает вашей проверки",
                        f"Задача «{updated_task['title']}» переведена в статус «На проверке».",
                        {"task_id": int(task_id), "assigned_to": int(updated_task["assigned_to"])},
                    )
            record_task_event(
                conn,
                int(task_id),
                event_type=_task_event_for_status_change(prev_status, next_status, str(user["role"])),
                changed_by=int(user["id"]),
                from_status=prev_status,
                to_status=next_status,
                comment=event_comment,
                metadata={"source": "manual_update"},
                created_at=update_ts,
            )

        if int(task["assigned_to"]) != int(updated_task["assigned_to"]):
            record_task_event(
                conn,
                int(task_id),
                event_type="reassigned",
                changed_by=int(user["id"]),
                comment="Изменен исполнитель задачи",
                metadata={"from_assigned_to": int(task["assigned_to"]), "to_assigned_to": int(updated_task["assigned_to"])},
                created_at=update_ts,
            )

        if (task["priority"] or "") != (updated_task["priority"] or ""):
            record_task_event(
                conn,
                int(task_id),
                event_type="priority_changed",
                changed_by=int(user["id"]),
                comment=f"Приоритет изменен: {task['priority']} -> {updated_task['priority']}",
                metadata={"from_priority": task["priority"], "to_priority": updated_task["priority"]},
                created_at=update_ts,
            )

        if (task["due_date"] or "") != (updated_task["due_date"] or ""):
            record_task_event(
                conn,
                int(task_id),
                event_type="deadline_changed",
                changed_by=int(user["id"]),
                comment="Изменен срок выполнения задачи",
                metadata={"from_due_date": task["due_date"], "to_due_date": updated_task["due_date"]},
                created_at=update_ts,
            )

        if (task["executor_comment"] or "").strip() != (updated_task["executor_comment"] or "").strip() and prev_status == next_status:
            record_task_event(
                conn,
                int(task_id),
                event_type="executor_comment_updated",
                changed_by=int(user["id"]),
                comment=(updated_task["executor_comment"] or "").strip()[:500],
                metadata={"source": "manual_update"},
                created_at=update_ts,
            )

    audit_log(user["id"], "TASK_UPDATED", {"task_id": task_id, **payload.model_dump()}, request.client.host if request.client else None)
    process_all_automations()
    return {"message": "Задача обновлена", "security_monitor": monitor_result}


@router.post("/api/tasks/{task_id}/review")
def review_task(task_id: int, payload: TaskReviewPayload, request: Request, user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        task = conn.execute(
            "SELECT id, status, assigned_to, created_by, acceptor_user_id, title FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        if not task:
            raise HTTPException(status_code=404, detail="Задача не найдена")
        if task["status"] != "pending_review":
            raise HTTPException(status_code=400, detail="Задача не находится на проверке")
        reviewer_id = _effective_task_acceptor_id(
            conn,
            task_id=int(task["id"]),
            created_by=task["created_by"],
            acceptor_user_id=task["acceptor_user_id"],
        )
        if int(user["id"]) != reviewer_id:
            raise HTTPException(status_code=403, detail="Проверку задачи может выполнять только постановщик задачи")

        review_ts = now_utc().isoformat()
        if payload.approve:
            review_comment = (payload.comment or "Подтверждено постановщиком задачи").strip()
            conn.execute(
                """
                UPDATE tasks
                SET status = 'archived', review_comment = ?, reviewed_by = ?, reviewed_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    review_comment,
                    user["id"],
                    review_ts,
                    review_ts,
                    task_id,
                ),
            )
            record_task_event(
                conn,
                int(task_id),
                event_type="approved",
                changed_by=int(user["id"]),
                from_status="pending_review",
                to_status="archived",
                comment=review_comment,
                metadata={"source": "task_acceptance", "assigned_to": int(task["assigned_to"])},
                created_at=review_ts,
            )
            _notify_user(
                conn,
                int(task["assigned_to"]),
                "task_approved",
                "Задача принята",
                f"Задача «{task['title']}» принята проверяющим.",
                {"task_id": int(task_id)},
            )
            action = "TASK_APPROVED"
        else:
            if not payload.comment or not payload.comment.strip():
                raise HTTPException(status_code=400, detail="Для доработки нужен комментарий проверяющего")
            review_comment = payload.comment.strip()
            conn.execute(
                """
                UPDATE tasks
                SET status = 'rework', review_comment = ?, reviewed_by = ?, reviewed_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    review_comment,
                    user["id"],
                    review_ts,
                    review_ts,
                    task_id,
                ),
            )
            record_task_event(
                conn,
                int(task_id),
                event_type="returned_for_rework",
                changed_by=int(user["id"]),
                from_status="pending_review",
                to_status="rework",
                comment=review_comment,
                metadata={"source": "task_acceptance", "assigned_to": int(task["assigned_to"])},
                created_at=review_ts,
            )
            _notify_user(
                conn,
                int(task["assigned_to"]),
                "task_rework",
                "Задача возвращена на доработку",
                f"Задача «{task['title']}» возвращена: {review_comment}",
                {"task_id": int(task_id)},
            )
            action = "TASK_RETURNED_FOR_REWORK"

    audit_log(user["id"], action, {"task_id": task_id, "comment": payload.comment or ""}, request.client.host if request.client else None)
    process_all_automations()
    return {"message": "Результат проверки сохранен"}


@router.delete("/api/tasks/{task_id}")
def delete_task(task_id: int, request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)
    with db_conn() as conn:
        deleted = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        if deleted.rowcount == 0:
            raise HTTPException(status_code=404, detail="Задача не найдена")

    audit_log(user["id"], "TASK_DELETED", {"task_id": task_id}, request.client.host if request.client else None)
    process_all_automations()
    return {"message": "Задача удалена"}


@router.get("/api/task-requests")
def list_task_requests(
    status: str | None = Query(default=None, pattern="^(pending|approved|rejected)$"),
    user=Depends(current_user),
) -> dict:
    process_all_automations()
    with db_conn() as conn:
        is_head = _is_org_head(conn, int(user["id"]))
        if user["role"] != "admin" and not is_head:
            return {"items": []}

        query = """
            SELECT
                tr.*,
                rq.full_name AS requester_name,
                rq.username AS requester_username,
                tu.full_name AS target_name,
                tu.username AS target_username,
                du.full_name AS decider_name,
                du.username AS decider_username
            FROM task_requests tr
            JOIN users rq ON rq.id = tr.requester_id
            JOIN users tu ON tu.id = tr.target_user_id
            LEFT JOIN users du ON du.id = tr.decided_by
            WHERE 1=1
        """
        params: list[object] = []
        if user["role"] != "admin":
            query += " AND tr.requester_id = ?"
            params.append(user["id"])
        if status:
            query += " AND tr.status = ?"
            params.append(status)

        query += """
            ORDER BY
                CASE tr.status WHEN 'pending' THEN 1 WHEN 'approved' THEN 2 ELSE 3 END,
                tr.created_at DESC
        """
        rows = conn.execute(query, tuple(params)).fetchall()

    return {
        "items": [
            {
                "id": int(r["id"]),
                "requester_id": int(r["requester_id"]),
                "requester_name": r["requester_name"],
                "requester_username": r["requester_username"],
                "target_user_id": int(r["target_user_id"]),
                "target_name": r["target_name"],
                "target_username": r["target_username"],
                "title": r["title"],
                "description": r["description"],
                "priority": r["priority"],
                "due_date": r["due_date"],
                "status": r["status"],
                "decision_comment": r["decision_comment"] or "",
                "decided_by": r["decided_by"],
                "decider_name": r["decider_name"] or "",
                "decider_username": r["decider_username"] or "",
                "decided_at": r["decided_at"],
                "created_at": r["created_at"],
                "can_review": user["role"] == "admin" and r["status"] == "pending",
            }
            for r in rows
        ]
    }


@router.post("/api/task-requests")
def create_task_request(payload: TaskRequestCreatePayload, request: Request, user=Depends(current_user)) -> dict:
    if user["role"] == "admin":
        raise HTTPException(status_code=400, detail="Администратор может назначать задачи напрямую")

    monitor_result = enforce_security_monitor(
        user=user,
        action="task_request_create",
        resource_type="task_request",
        resource_id=None,
        ip_address=request.client.host if request.client else None,
        content_texts=[payload.title.strip(), payload.description.strip()],
        metadata={"target_user_id": int(payload.target_user_id), "priority": payload.priority},
    )

    with db_conn() as conn:
        if not _is_org_head(conn, int(user["id"])):
            raise HTTPException(status_code=403, detail="Только начальник подразделения может создавать запрос на задачу")

        target = conn.execute(
            "SELECT id, is_active FROM users WHERE id = ?",
            (payload.target_user_id,),
        ).fetchone()
        if not target or int(target["is_active"]) != 1:
            raise HTTPException(status_code=400, detail="Исполнитель не найден")
        if not _requester_can_target(conn, int(user["id"]), int(payload.target_user_id)):
            raise HTTPException(status_code=403, detail="Можно выбрать только сотрудника своего подразделения")

        ts = now_utc().isoformat()
        conn.execute(
            """
            INSERT INTO task_requests (
                requester_id, target_user_id, title, description, priority, due_date,
                status, decision_comment, decided_by, decided_at, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, 'pending', '', NULL, NULL, ?, ?)
            """,
            (
                user["id"],
                payload.target_user_id,
                payload.title.strip(),
                payload.description.strip(),
                payload.priority,
                normalize_due_date(payload.due_date),
                ts,
                ts,
            ),
        )
        admin_rows = conn.execute(
            "SELECT id FROM users WHERE role = 'admin' AND is_active = 1"
        ).fetchall()
        for admin_row in admin_rows:
            _notify_user(
                conn,
                int(admin_row["id"]),
                "task_request",
                "Новый запрос на задачу",
                f"Руководитель отправил запрос «{payload.title.strip()}».",
                {"target_user_id": int(payload.target_user_id)},
            )

    audit_log(
        user["id"],
        "TASK_REQUEST_CREATED",
        {
            "target_user_id": payload.target_user_id,
            "title": payload.title.strip(),
            "priority": payload.priority,
        },
        request.client.host if request.client else None,
    )
    process_all_automations()
    return {"message": "Запрос на постановку задачи отправлен администратору", "security_monitor": monitor_result}


@router.post("/api/task-requests/{request_id}/review")
def review_task_request(request_id: int, payload: TaskRequestDecisionPayload, request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)
    monitor_result = enforce_security_monitor(
        user=user,
        action="task_request_review",
        resource_type="task_request",
        resource_id=str(request_id),
        ip_address=request.client.host if request.client else None,
        content_texts=[(payload.comment or "").strip()],
        metadata={"approve": bool(payload.approve)},
    )
    with db_conn() as conn:
        row = conn.execute(
            """
            SELECT id, requester_id, target_user_id, title, description, priority, due_date, status
            FROM task_requests
            WHERE id = ?
            """,
            (request_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Запрос не найден")
        if row["status"] != "pending":
            raise HTTPException(status_code=400, detail="Запрос уже обработан")

        now_ts = now_utc().isoformat()
        comment = (payload.comment or "").strip()

        if payload.approve:
            conn.execute(
                """
                INSERT INTO tasks (title, description, assigned_to, created_by, acceptor_user_id, priority, status, due_date, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, 'new', ?, ?, ?)
                """,
                (
                    row["title"],
                    row["description"],
                    row["target_user_id"],
                    user["id"],
                    row["requester_id"],
                    row["priority"],
                    row["due_date"],
                    now_ts,
                    now_ts,
                ),
            )
            new_task_id = int(conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
            record_task_event(
                conn,
                new_task_id,
                event_type="created",
                changed_by=int(user["id"]),
                to_status="new",
                comment="Задача создана из запроса руководителя",
                metadata={"source": "task_request", "task_request_id": int(request_id)},
                created_at=now_ts,
            )
            conn.execute(
                """
                UPDATE task_requests
                SET status = 'approved', decision_comment = ?, decided_by = ?, decided_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (comment or "Подтверждено администратором", user["id"], now_ts, now_ts, request_id),
            )
            _notify_user(
                conn,
                int(row["requester_id"]),
                "task_request_approved",
                "Запрос на задачу подтвержден",
                f"Запрос «{row['title']}» подтвержден. Вы назначены проверяющим выполнения задачи.",
                {"request_id": int(request_id), "task_id": int(new_task_id)},
            )
            _notify_user(
                conn,
                int(row["target_user_id"]),
                "task_assigned",
                "Новая задача по запросу",
                f"Вам назначена задача «{row['title']}».",
                {"request_id": int(request_id), "task_id": int(new_task_id)},
            )
            action = "TASK_REQUEST_APPROVED"
            message = "Запрос подтвержден, задача создана"
        else:
            if not comment:
                raise HTTPException(status_code=400, detail="При отклонении укажите комментарий")
            conn.execute(
                """
                UPDATE task_requests
                SET status = 'rejected', decision_comment = ?, decided_by = ?, decided_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (comment, user["id"], now_ts, now_ts, request_id),
            )
            _notify_user(
                conn,
                int(row["requester_id"]),
                "task_request_rejected",
                "Запрос на задачу отклонен",
                f"Запрос «{row['title']}» отклонен: {comment}",
                {"request_id": int(request_id)},
            )
            action = "TASK_REQUEST_REJECTED"
            message = "Запрос отклонен"

    audit_log(
        user["id"],
        action,
        {
            "request_id": request_id,
            "approve": bool(payload.approve),
            "comment": comment,
            "requester_id": row["requester_id"],
            "target_user_id": row["target_user_id"],
        },
        request.client.host if request.client else None,
    )
    process_all_automations()
    return {"message": message, "security_monitor": monitor_result}
