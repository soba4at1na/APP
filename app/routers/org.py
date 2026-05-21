from fastapi import APIRouter, Depends, HTTPException, Request

from app.core.auth import audit_log, current_user, require_admin
from app.core.db import db_conn, now_utc
from app.core.options import list_positions, validate_position
from app.schemas import OrgUnitHeadAssignPayload

router = APIRouter(tags=["org"])


def _chain_to_root(conn, unit_id: int) -> list[dict]:
    chain: list[dict] = []
    current_id: int | None = unit_id
    guard = 0
    while current_id and guard < 50:
        guard += 1
        row = conn.execute(
            "SELECT id, name, parent_id FROM org_units WHERE id = ?",
            (current_id,),
        ).fetchone()
        if not row:
            break
        chain.append({"id": row["id"], "name": row["name"]})
        current_id = row["parent_id"]
    chain.reverse()
    return chain


@router.get("/api/org/structure")
def get_org_structure(user=Depends(current_user)) -> dict:
    _ = user
    with db_conn() as conn:
        rows = conn.execute(
            """
            SELECT
                u.id,
                u.name,
                u.parent_id,
                u.head_user_id,
                h.full_name AS head_name,
                h.username AS head_username,
                h.position AS head_position,
                COALESCE(hou.name, h.department, '') AS head_department,
                (
                    SELECT COUNT(*)
                    FROM users m
                    WHERE m.org_unit_id = u.id AND m.is_active = 1
                ) AS members_count
            FROM org_units u
            LEFT JOIN users h ON h.id = u.head_user_id
            LEFT JOIN org_units hou ON hou.id = h.org_unit_id
            ORDER BY COALESCE(u.parent_id, 0), u.name COLLATE NOCASE
            """
        ).fetchall()
    return {
        "items": [
            {
                "id": r["id"],
                "name": r["name"],
                "parent_id": r["parent_id"],
                "head_user_id": r["head_user_id"],
                "head_name": r["head_name"] or "",
                "head_username": r["head_username"] or "",
                "head_position": r["head_position"] or "",
                "head_department": r["head_department"] or "",
                "members_count": int(r["members_count"] or 0),
            }
            for r in rows
        ]
    }


@router.get("/api/org/units/{unit_id}")
def get_org_unit(unit_id: int, user=Depends(current_user)) -> dict:
    _ = user
    with db_conn() as conn:
        unit = conn.execute(
            """
            SELECT
                u.id,
                u.name,
                u.parent_id,
                p.name AS parent_name,
                u.head_user_id,
                h.full_name AS head_name,
                h.username AS head_username,
                h.position AS head_position,
                COALESCE(hou.name, h.department, '') AS head_department
            FROM org_units u
            LEFT JOIN org_units p ON p.id = u.parent_id
            LEFT JOIN users h ON h.id = u.head_user_id
            LEFT JOIN org_units hou ON hou.id = h.org_unit_id
            WHERE u.id = ?
            """,
            (unit_id,),
        ).fetchone()
        if not unit:
            raise HTTPException(status_code=404, detail="Подразделение не найдено")

        children = conn.execute(
            """
            SELECT
                c.id,
                c.name,
                c.head_user_id,
                h.full_name AS head_name,
                h.username AS head_username,
                (
                    SELECT COUNT(*)
                    FROM users m
                    WHERE m.org_unit_id = c.id AND m.is_active = 1
                ) AS members_count
            FROM org_units c
            LEFT JOIN users h ON h.id = c.head_user_id
            WHERE c.parent_id = ?
            ORDER BY c.name COLLATE NOCASE
            """,
            (unit_id,),
        ).fetchall()

        members = conn.execute(
            """
            SELECT
                u.id,
                u.username,
                u.full_name,
                u.role,
                u.position,
                COALESCE(ou.name, u.department, '') AS department,
                CASE WHEN u.id = ? THEN 1 ELSE 0 END AS is_head
            FROM users u
            LEFT JOIN org_units ou ON ou.id = u.org_unit_id
            WHERE u.org_unit_id = ? AND u.is_active = 1
            ORDER BY is_head DESC, u.full_name COLLATE NOCASE
            """,
            (unit["head_user_id"], unit_id),
        ).fetchall()

        chain = _chain_to_root(conn, unit_id)

    return {
        "unit": {
            "id": unit["id"],
            "name": unit["name"],
            "parent_id": unit["parent_id"],
            "parent_name": unit["parent_name"] or "",
            "head_user_id": unit["head_user_id"],
            "head_name": unit["head_name"] or "",
            "head_username": unit["head_username"] or "",
            "head_position": unit["head_position"] or "",
            "head_department": unit["head_department"] or "",
        },
        "chain": chain,
        "children": [
            {
                "id": r["id"],
                "name": r["name"],
                "head_user_id": r["head_user_id"],
                "head_name": r["head_name"] or "",
                "head_username": r["head_username"] or "",
                "members_count": int(r["members_count"] or 0),
            }
            for r in children
        ],
        "members": [
            {
                "id": r["id"],
                "username": r["username"],
                "full_name": r["full_name"],
                "role": r["role"],
                "position": r["position"] or "",
                "department": r["department"] or "",
                "is_head": bool(r["is_head"]),
            }
            for r in members
        ],
    }


@router.get("/api/org/units/{unit_id}/head-options")
def get_org_head_options(unit_id: int, user=Depends(current_user)) -> dict:
    require_admin(user)
    with db_conn() as conn:
        unit = conn.execute(
            """
            SELECT u.id, u.name, u.head_user_id, h.full_name AS head_name, h.username AS head_username
            FROM org_units u
            LEFT JOIN users h ON h.id = u.head_user_id
            WHERE u.id = ?
            """,
            (unit_id,),
        ).fetchone()
        if not unit:
            raise HTTPException(status_code=404, detail="Подразделение не найдено")

        candidates = conn.execute(
            """
            SELECT
                u.id,
                u.username,
                u.full_name,
                u.position,
                COALESCE(ou.name, u.department, '') AS department,
                u.org_unit_id,
                ou.name AS org_unit_name
            FROM users u
            LEFT JOIN org_units ou ON ou.id = u.org_unit_id
            WHERE u.is_active = 1
            ORDER BY (u.org_unit_id = ?) DESC, u.full_name COLLATE NOCASE
            """,
            (unit_id,),
        ).fetchall()

    return {
        "unit": {
            "id": unit["id"],
            "name": unit["name"],
            "head_user_id": unit["head_user_id"],
            "head_name": unit["head_name"] or "",
            "head_username": unit["head_username"] or "",
        },
        "positions": list_positions(),
        "candidates": [
            {
                "id": r["id"],
                "username": r["username"],
                "full_name": r["full_name"],
                "position": r["position"] or "",
                "department": r["department"] or "",
                "org_unit_id": r["org_unit_id"],
                "org_unit_name": r["org_unit_name"] or "",
                "is_in_unit": int(r["org_unit_id"] or 0) == int(unit_id),
                "is_current_head": int(r["id"]) == int(unit["head_user_id"] or 0),
            }
            for r in candidates
        ],
    }


@router.patch("/api/org/units/{unit_id}/head")
def assign_org_head(unit_id: int, payload: OrgUnitHeadAssignPayload, request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)
    new_head_user_id = int(payload.new_head_user_id)
    with db_conn() as conn:
        unit = conn.execute(
            """
            SELECT id, name, head_user_id
            FROM org_units
            WHERE id = ?
            """,
            (unit_id,),
        ).fetchone()
        if not unit:
            raise HTTPException(status_code=404, detail="Подразделение не найдено")

        new_head = conn.execute(
            """
            SELECT id, full_name, username, position, is_active, org_unit_id
            FROM users
            WHERE id = ?
            """,
            (new_head_user_id,),
        ).fetchone()
        if not new_head or int(new_head["is_active"] or 0) != 1:
            raise HTTPException(status_code=400, detail="Новый руководитель не найден или заблокирован")

        old_head_user_id = int(unit["head_user_id"] or 0)
        old_head_changed = old_head_user_id and old_head_user_id != new_head_user_id
        prev_position = (payload.previous_head_position or "").strip()
        if old_head_changed and not prev_position:
            raise HTTPException(
                status_code=400,
                detail="Укажите новую должность для текущего руководителя, которого снимаете",
            )
        if prev_position:
            validate_position(prev_position)

        ts = now_utc().isoformat()
        if old_head_changed and prev_position:
            conn.execute(
                "UPDATE users SET position = ?, updated_at = ? WHERE id = ?",
                (prev_position, ts, old_head_user_id),
            )

        removed_from_other_units = conn.execute(
            "UPDATE org_units SET head_user_id = NULL, updated_at = ? WHERE head_user_id = ? AND id <> ?",
            (ts, new_head_user_id, unit_id),
        ).rowcount

        conn.execute(
            "UPDATE users SET org_unit_id = ?, updated_at = ? WHERE id = ?",
            (unit_id, ts, new_head_user_id),
        )

        role_position = "Руководитель отдела"
        pos_exists = conn.execute("SELECT 1 FROM positions WHERE name = ?", (role_position,)).fetchone()
        if pos_exists:
            conn.execute(
                "UPDATE users SET position = ?, updated_at = ? WHERE id = ?",
                (role_position, ts, new_head_user_id),
            )

        conn.execute(
            "UPDATE org_units SET head_user_id = ?, updated_at = ? WHERE id = ?",
            (new_head_user_id, ts, unit_id),
        )

    audit_log(
        user["id"],
        "ORG_HEAD_ASSIGNED",
        {
            "unit_id": unit_id,
            "unit_name": unit["name"],
            "old_head_user_id": old_head_user_id or None,
            "new_head_user_id": new_head_user_id,
            "previous_head_position": prev_position,
            "removed_from_other_units": int(removed_from_other_units or 0),
        },
        request.client.host if request.client else None,
    )
    return {"message": "Руководитель подразделения обновлен"}
