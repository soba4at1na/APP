from fastapi import APIRouter, Depends

from app.core.automation import list_notifications, mark_notifications_read, process_all_automations
from app.core.auth import current_user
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
