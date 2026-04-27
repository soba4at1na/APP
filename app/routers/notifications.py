import asyncio
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.core.automation import list_notifications, mark_notifications_read, process_all_automations
from app.core.auth import current_user
from app.core.db import db_conn
from app.schemas import NotificationsReadPayload

router = APIRouter(tags=["notifications"])


@router.get("/api/notifications")
def get_notifications(unread_only: bool = False, user=Depends(current_user)) -> dict:
    process_all_automations()
    items = list_notifications(int(user["id"]), unread_only=bool(unread_only))
    unread = sum(1 for x in items if not x["is_read"])
    return {"items": items, "unread": unread}


@router.post("/api/notifications/read")
def read_notifications(payload: NotificationsReadPayload, user=Depends(current_user)) -> dict:
    updated = mark_notifications_read(int(user["id"]), payload.ids)
    return {"updated": updated}


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _resolve_friend_requests_target_column(conn) -> str | None:
    try:
        cols = {str(r["name"]) for r in conn.execute("PRAGMA table_info(friend_requests)").fetchall()}
    except Exception:
        return None
    for candidate in ("target_id", "target_user_id", "to_user_id"):
        if candidate in cols:
            return candidate
    return None


def _build_snapshot(user: dict) -> dict:
    user_id = int(user["id"])
    role = str(user["role"] if "role" in user.keys() else "")
    is_org_head = bool(int(user["headed_units_count"] or 0)) if "headed_units_count" in user.keys() else False

    with db_conn() as conn:
        notifications_unread = int(
            conn.execute(
                "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
                (user_id,),
            ).fetchone()[0]
            or 0,
        )
        friend_requests_incoming = 0
        target_col = _resolve_friend_requests_target_column(conn)
        if target_col:
            friend_requests_incoming = int(
                conn.execute(
                    f"SELECT COUNT(*) FROM friend_requests WHERE {target_col} = ? AND status = 'pending'",
                    (user_id,),
                ).fetchone()[0]
                or 0,
            )
        if role == "admin":
            tasks_open = int(
                conn.execute(
                    "SELECT COUNT(*) FROM tasks WHERE status != 'archived'",
                ).fetchone()[0]
                or 0,
            )
        else:
            tasks_open = int(
                conn.execute(
                    "SELECT COUNT(*) FROM tasks WHERE assigned_to = ? AND status != 'archived'",
                    (user_id,),
                ).fetchone()[0]
                or 0,
            )
        task_requests_pending = 0
        if role == "admin" or is_org_head:
            task_requests_pending = int(
                conn.execute(
                    "SELECT COUNT(*) FROM task_requests WHERE status = 'pending'",
                ).fetchone()[0]
                or 0,
            )

    return {
        "tasks": tasks_open,
        "friends": friend_requests_incoming,
        "task_requests": task_requests_pending,
        "notifications": notifications_unread,
    }


@router.get("/api/notifications/stream")
async def notifications_stream(request: Request, user=Depends(current_user)) -> StreamingResponse:
    async def event_generator():
        last_signature = None
        keepalive_counter = 0
        while True:
            if await request.is_disconnected():
                break
            snapshot = _build_snapshot(user)
            signature = json.dumps(snapshot, ensure_ascii=False, sort_keys=True)
            if signature != last_signature:
                payload = {"type": "badges", "snapshot": snapshot, "ts": _utc_iso()}
                yield f"event: badges\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                last_signature = signature
                keepalive_counter = 0
            else:
                keepalive_counter += 1
                if keepalive_counter >= 6:
                    payload = {"type": "keepalive", "ts": _utc_iso()}
                    yield f"event: keepalive\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                    keepalive_counter = 0
            await asyncio.sleep(5)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
