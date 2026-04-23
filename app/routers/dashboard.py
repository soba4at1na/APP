from datetime import timedelta

from fastapi import APIRouter, Depends

from app.core.automation import process_all_automations
from app.core.auth import current_user
from app.core.db import db_conn, now_utc

router = APIRouter(tags=["dashboard"])


@router.get("/api/dashboard/stats")
def dashboard_stats(user=Depends(current_user)) -> dict:
    process_all_automations()
    week_ago = (now_utc() - timedelta(days=7)).isoformat()
    with db_conn() as conn:
        counts = {
            "users": conn.execute("SELECT COUNT(*) AS cnt FROM users WHERE is_active = 1").fetchone()["cnt"],
            "posts": conn.execute("SELECT COUNT(*) AS cnt FROM wall_posts WHERE is_published = 1").fetchone()["cnt"],
            "tasks_open": conn.execute("SELECT COUNT(*) AS cnt FROM tasks WHERE status NOT IN ('archived','done')").fetchone()["cnt"],
            "documents": conn.execute("SELECT COUNT(*) AS cnt FROM documents").fetchone()["cnt"],
        }

        if user["role"] == "admin":
            counts["audit_events"] = conn.execute("SELECT COUNT(*) AS cnt FROM audit_logs").fetchone()["cnt"]
            counts["task_requests_pending"] = conn.execute(
                "SELECT COUNT(*) AS cnt FROM task_requests WHERE status = 'pending'"
            ).fetchone()["cnt"]
            counts["security_incidents_7d"] = conn.execute(
                "SELECT COUNT(*) AS cnt FROM security_incidents WHERE created_at >= ?",
                (week_ago,),
            ).fetchone()["cnt"]
        else:
            my_assigned = conn.execute(
                "SELECT COUNT(*) AS cnt FROM tasks WHERE assigned_to = ? AND status IN ('new','in_progress','rework','overdue')",
                (user["id"],),
            ).fetchone()["cnt"]
            my_to_accept = conn.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM tasks
                WHERE status = 'pending_review'
                  AND COALESCE(
                        acceptor_user_id,
                        (
                            SELECT tr.requester_id
                            FROM task_history th
                            JOIN task_requests tr
                              ON tr.id = CAST(json_extract(th.metadata, '$.task_request_id') AS INTEGER)
                            WHERE th.task_id = tasks.id
                              AND th.event_type = 'created'
                              AND json_extract(th.metadata, '$.source') = 'task_request'
                            ORDER BY th.id DESC
                            LIMIT 1
                        ),
                        created_by
                  ) = ?
                """,
                (user["id"],),
            ).fetchone()["cnt"]
            counts["my_tasks"] = my_assigned
            counts["my_tasks_to_accept"] = my_to_accept
            counts["my_tasks_total"] = int(my_assigned or 0) + int(my_to_accept or 0)
            counts["my_task_requests"] = conn.execute(
                "SELECT COUNT(*) AS cnt FROM task_requests WHERE requester_id = ? AND status = 'pending'",
                (user["id"],),
            ).fetchone()["cnt"]

    return counts
