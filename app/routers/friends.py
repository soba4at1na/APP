import json

from fastapi import APIRouter, Depends, HTTPException, Request

from app.core.auth import audit_log, current_user
from app.core.db import db_conn, now_utc

router = APIRouter(tags=["friends"])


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


def friendship_exists(a: int, b: int) -> bool:
    low, high = sorted((a, b))
    with db_conn() as conn:
        row = conn.execute("SELECT 1 FROM friendships WHERE user_low = ? AND user_high = ?", (low, high)).fetchone()
    return bool(row)


def pending_request_direction(a: int, b: int) -> str | None:
    with db_conn() as conn:
        out_row = conn.execute(
            "SELECT 1 FROM friend_requests WHERE requester_id = ? AND target_id = ? AND status = 'pending'",
            (a, b),
        ).fetchone()
        in_row = conn.execute(
            "SELECT 1 FROM friend_requests WHERE requester_id = ? AND target_id = ? AND status = 'pending'",
            (b, a),
        ).fetchone()
    if out_row:
        return "outgoing"
    if in_row:
        return "incoming"
    return None


@router.get("/api/users/{user_id}/public")
def get_public_profile(user_id: int, user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        row = conn.execute(
            """
            SELECT
                u.id,
                u.username,
                u.full_name,
                u.role,
                u.position,
                u.department,
                u.org_unit_id,
                ou.name AS org_unit_name,
                (
                    SELECT COUNT(*)
                    FROM org_units ouh
                    WHERE ouh.head_user_id = u.id
                ) AS headed_units_count,
                (
                    SELECT GROUP_CONCAT(ouh.name, ', ')
                    FROM org_units ouh
                    WHERE ouh.head_user_id = u.id
                ) AS headed_units_names,
                u.bio,
                u.hire_date,
                u.hire_position
            FROM users u
            LEFT JOIN org_units ou ON ou.id = u.org_unit_id
            WHERE u.id = ? AND u.is_active = 1
            """,
            (user_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Пользователь не найден")

    relation = "friend" if friendship_exists(int(user["id"]), int(user_id)) else (pending_request_direction(int(user["id"]), int(user_id)) or "none")
    if int(user_id) == int(user["id"]):
        relation = "self"

    return {
        "profile": {
            "id": row["id"],
            "username": row["username"],
            "full_name": row["full_name"],
            "role": row["role"],
            "is_org_head": int(row["headed_units_count"] or 0) > 0,
            "headed_units_names": row["headed_units_names"] or "",
            "position": row["position"] or "",
            "department": row["department"] or "",
            "org_unit_id": row["org_unit_id"],
            "org_unit_name": row["org_unit_name"] or "",
            "bio": row["bio"] or "",
            "hire_date": row["hire_date"] or "",
            "hire_position": row["hire_position"] or "",
            "friendship_status": relation,
            "is_me": int(row["id"]) == int(user["id"]),
        }
    }


@router.get("/api/friends")
def list_friends(user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        rows = conn.execute(
            """
            SELECT
                u.id, u.username, u.full_name, u.role, u.position, u.department, u.org_unit_id, ou.name AS org_unit_name,
                (
                    SELECT COUNT(*)
                    FROM org_units ouh
                    WHERE ouh.head_user_id = u.id
                ) AS headed_units_count
            FROM friendships f
            JOIN users u ON u.id = CASE WHEN f.user_low = ? THEN f.user_high ELSE f.user_low END
            LEFT JOIN org_units ou ON ou.id = u.org_unit_id
            WHERE (f.user_low = ? OR f.user_high = ?) AND u.is_active = 1
            ORDER BY u.full_name
            """,
            (user["id"], user["id"], user["id"]),
        ).fetchall()
    return {
        "items": [
            {
                "id": r["id"],
                "username": r["username"],
                "full_name": r["full_name"],
                "role": r["role"],
                "is_org_head": int(r["headed_units_count"] or 0) > 0,
                "position": r["position"] or "",
                "department": r["department"] or "",
                "org_unit_id": r["org_unit_id"],
                "org_unit_name": r["org_unit_name"] or "",
            }
            for r in rows
        ]
    }


@router.get("/api/friends/requests/incoming")
def incoming_requests(user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        rows = conn.execute(
            """
            SELECT
                fr.id,
                fr.created_at,
                u.id AS user_id,
                u.username,
                u.full_name,
                u.role,
                u.position,
                u.department,
                u.org_unit_id,
                ou.name AS org_unit_name,
                (
                    SELECT COUNT(*)
                    FROM org_units ouh
                    WHERE ouh.head_user_id = u.id
                ) AS headed_units_count
            FROM friend_requests fr
            JOIN users u ON u.id = fr.requester_id
            LEFT JOIN org_units ou ON ou.id = u.org_unit_id
            WHERE fr.target_id = ? AND fr.status = 'pending' AND u.is_active = 1
            ORDER BY fr.created_at DESC
            """,
            (user["id"],),
        ).fetchall()
    return {
        "items": [
            {
                "request_id": r["id"],
                "created_at": r["created_at"],
                "user": {
                    "id": r["user_id"],
                    "username": r["username"],
                    "full_name": r["full_name"],
                    "role": r["role"],
                    "is_org_head": int(r["headed_units_count"] or 0) > 0,
                    "position": r["position"] or "",
                    "department": r["department"] or "",
                    "org_unit_id": r["org_unit_id"],
                    "org_unit_name": r["org_unit_name"] or "",
                },
            }
            for r in rows
        ]
    }


@router.get("/api/friends/requests/outgoing")
def outgoing_requests(user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        rows = conn.execute(
            """
            SELECT
                fr.id,
                fr.created_at,
                u.id AS user_id,
                u.username,
                u.full_name,
                u.role,
                u.position,
                u.department,
                u.org_unit_id,
                ou.name AS org_unit_name,
                (
                    SELECT COUNT(*)
                    FROM org_units ouh
                    WHERE ouh.head_user_id = u.id
                ) AS headed_units_count
            FROM friend_requests fr
            JOIN users u ON u.id = fr.target_id
            LEFT JOIN org_units ou ON ou.id = u.org_unit_id
            WHERE fr.requester_id = ? AND fr.status = 'pending' AND u.is_active = 1
            ORDER BY fr.created_at DESC
            """,
            (user["id"],),
        ).fetchall()
    return {
        "items": [
            {
                "request_id": r["id"],
                "created_at": r["created_at"],
                "user": {
                    "id": r["user_id"],
                    "username": r["username"],
                    "full_name": r["full_name"],
                    "role": r["role"],
                    "is_org_head": int(r["headed_units_count"] or 0) > 0,
                    "position": r["position"] or "",
                    "department": r["department"] or "",
                    "org_unit_id": r["org_unit_id"],
                    "org_unit_name": r["org_unit_name"] or "",
                },
            }
            for r in rows
        ]
    }


@router.get("/api/friends/discover")
def discover_users(user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        rows = conn.execute(
            """
            SELECT
                u.id, u.username, u.full_name, u.role, u.position, u.department, u.org_unit_id, ou.name AS org_unit_name,
                (
                    SELECT COUNT(*)
                    FROM org_units ouh
                    WHERE ouh.head_user_id = u.id
                ) AS headed_units_count
            FROM users u
            LEFT JOIN org_units ou ON ou.id = u.org_unit_id
            WHERE u.is_active = 1 AND u.id != ?
            ORDER BY u.full_name
            """,
            (user["id"],),
        ).fetchall()
    items = []
    for r in rows:
        status = "friend" if friendship_exists(int(user["id"]), int(r["id"])) else (pending_request_direction(int(user["id"]), int(r["id"])) or "none")
        items.append(
            {
                "id": r["id"],
                "username": r["username"],
                "full_name": r["full_name"],
                "role": r["role"],
                "is_org_head": int(r["headed_units_count"] or 0) > 0,
                "position": r["position"] or "",
                "department": r["department"] or "",
                "org_unit_id": r["org_unit_id"],
                "org_unit_name": r["org_unit_name"] or "",
                "friendship_status": status,
            }
        )
    return {"items": items}


@router.post("/api/friends/{target_user_id}")
def send_friend_request(target_user_id: int, request: Request, user=Depends(current_user)) -> dict:
    if int(target_user_id) == int(user["id"]):
        raise HTTPException(status_code=400, detail="Нельзя добавить себя")

    with db_conn() as conn:
        target = conn.execute("SELECT id FROM users WHERE id = ? AND is_active = 1", (target_user_id,)).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="Пользователь не найден")

        low, high = sorted((int(user["id"]), int(target_user_id)))
        already = conn.execute("SELECT 1 FROM friendships WHERE user_low = ? AND user_high = ?", (low, high)).fetchone()
        if already:
            raise HTTPException(status_code=400, detail="Пользователь уже в друзьях")

        incoming = conn.execute(
            "SELECT id FROM friend_requests WHERE requester_id = ? AND target_id = ? AND status = 'pending'",
            (target_user_id, user["id"]),
        ).fetchone()
        if incoming:
            raise HTTPException(status_code=400, detail="У вас уже есть входящая заявка от этого пользователя")

        outgoing = conn.execute(
            "SELECT id FROM friend_requests WHERE requester_id = ? AND target_id = ? AND status = 'pending'",
            (user["id"], target_user_id),
        ).fetchone()
        if outgoing:
            raise HTTPException(status_code=400, detail="Заявка уже отправлена")

        conn.execute(
            """
            INSERT INTO friend_requests (requester_id, target_id, status, created_at)
            VALUES (?, ?, 'pending', ?)
            """,
            (user["id"], target_user_id, now_utc().isoformat()),
        )
        _notify_user(
            conn,
            int(target_user_id),
            "friend_request",
            "Новая заявка в друзья",
            f"{user['full_name']} (@{user['username']}) отправил(а) вам заявку в друзья.",
            {"requester_id": int(user["id"])},
        )

    audit_log(user["id"], "FRIEND_REQUEST_SENT", {"target_user_id": target_user_id}, request.client.host if request.client else None)
    return {"message": "Заявка в друзья отправлена"}


@router.post("/api/friends/requests/{request_id}/accept")
def accept_request(request_id: int, request: Request, user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        fr = conn.execute(
            "SELECT requester_id, target_id, status FROM friend_requests WHERE id = ?",
            (request_id,),
        ).fetchone()
        if not fr:
            raise HTTPException(status_code=404, detail="Заявка не найдена")
        if fr["target_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Нет прав на подтверждение этой заявки")
        if fr["status"] != "pending":
            raise HTTPException(status_code=400, detail="Заявка уже обработана")

        low, high = sorted((int(fr["requester_id"]), int(fr["target_id"])))
        conn.execute(
            "INSERT INTO friendships (user_low, user_high, created_at) VALUES (?, ?, ?) ON CONFLICT(user_low, user_high) DO NOTHING",
            (low, high, now_utc().isoformat()),
        )
        conn.execute(
            "UPDATE friend_requests SET status = 'accepted', decided_at = ? WHERE id = ?",
            (now_utc().isoformat(), request_id),
        )
        _notify_user(
            conn,
            int(fr["requester_id"]),
            "friend_request_accepted",
            "Заявка в друзья подтверждена",
            f"{user['full_name']} (@{user['username']}) принял(а) вашу заявку в друзья.",
            {"request_id": int(request_id), "target_id": int(user["id"])},
        )

    audit_log(user["id"], "FRIEND_REQUEST_ACCEPTED", {"request_id": request_id}, request.client.host if request.client else None)
    return {"message": "Заявка подтверждена"}


@router.post("/api/friends/requests/{request_id}/reject")
def reject_request(request_id: int, request: Request, user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        fr = conn.execute(
            "SELECT requester_id, target_id, status FROM friend_requests WHERE id = ?",
            (request_id,),
        ).fetchone()
        if not fr:
            raise HTTPException(status_code=404, detail="Заявка не найдена")
        if fr["target_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Нет прав на отклонение этой заявки")
        if fr["status"] != "pending":
            raise HTTPException(status_code=400, detail="Заявка уже обработана")
        conn.execute(
            "UPDATE friend_requests SET status = 'rejected', decided_at = ? WHERE id = ?",
            (now_utc().isoformat(), request_id),
        )

    audit_log(user["id"], "FRIEND_REQUEST_REJECTED", {"request_id": request_id}, request.client.host if request.client else None)
    return {"message": "Заявка отклонена"}


@router.delete("/api/friends/requests/{request_id}")
def cancel_request(request_id: int, request: Request, user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        fr = conn.execute(
            "SELECT requester_id, status FROM friend_requests WHERE id = ?",
            (request_id,),
        ).fetchone()
        if not fr:
            raise HTTPException(status_code=404, detail="Заявка не найдена")
        if fr["requester_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Нет прав на отмену этой заявки")
        if fr["status"] != "pending":
            raise HTTPException(status_code=400, detail="Заявка уже обработана")
        conn.execute(
            "UPDATE friend_requests SET status = 'canceled', decided_at = ? WHERE id = ?",
            (now_utc().isoformat(), request_id),
        )

    audit_log(user["id"], "FRIEND_REQUEST_CANCELED", {"request_id": request_id}, request.client.host if request.client else None)
    return {"message": "Заявка отменена"}


@router.delete("/api/friends/{target_user_id}")
def remove_friend(target_user_id: int, request: Request, user=Depends(current_user)) -> dict:
    low, high = sorted((int(user["id"]), int(target_user_id)))
    with db_conn() as conn:
        conn.execute("DELETE FROM friendships WHERE user_low = ? AND user_high = ?", (low, high))
    audit_log(user["id"], "FRIEND_REMOVED", {"target_user_id": target_user_id}, request.client.host if request.client else None)
    return {"message": "Пользователь удален из друзей"}
