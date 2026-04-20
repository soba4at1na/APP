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
            counts["my_tasks"] = conn.execute(
                "SELECT COUNT(*) AS cnt FROM tasks WHERE assigned_to = ? AND status IN ('new','in_progress','rework','overdue')",
                (user["id"],),
            ).fetchone()["cnt"]
            counts["my_task_requests"] = conn.execute(
                "SELECT COUNT(*) AS cnt FROM task_requests WHERE requester_id = ? AND status = 'pending'",
                (user["id"],),
            ).fetchone()["cnt"]

    return counts
