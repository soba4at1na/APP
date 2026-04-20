import sqlite3
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.core.automation import process_all_automations, revoke_user_sessions
from app.core.auth import audit_log, current_user, require_admin
from app.core.crypto import hash_password
from app.core.db import db_conn, now_utc
from app.core.options import infer_org_unit_id_by_department, validate_position, validate_position_department, validate_org_unit
from app.core.security import validate_password_policy
from app.schemas import UserCreatePayload, UserUpdatePayload

router = APIRouter(tags=["admin"])


HEAD_POSITION = "Руководитель отдела"


def _is_user_org_head(user_id: int) -> bool:
    with db_conn() as conn:
        row = conn.execute("SELECT 1 FROM org_units WHERE head_user_id = ? LIMIT 1", (user_id,)).fetchone()
    return bool(row)


def normalize_hire_date(value: str | None, fallback_iso: str) -> str:
    raw = (value or "").strip()
    if not raw:
        return fallback_iso[:10]
    try:
        dt = datetime.strptime(raw, "%Y-%m-%d")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Некорректная дата приема") from exc
    if dt.year < 1950 or dt.year > 2099:
        raise HTTPException(status_code=400, detail="Год приема должен быть в диапазоне 1950-2099")
    return raw


@router.get("/api/users")
def list_users(user=Depends(current_user)) -> dict:
    require_admin(user)
    with db_conn() as conn:
        rows = conn.execute(
            """
            SELECT
                u.id, u.username, u.full_name, u.role, u.is_active, u.created_at,
                u.position, u.department, u.org_unit_id, ou.name AS org_unit_name,
                u.bio, u.hire_date, u.hire_position
            FROM users u
            LEFT JOIN org_units ou ON ou.id = u.org_unit_id
            ORDER BY u.id
            """
        ).fetchall()

    return {
        "items": [
            {
                "id": row["id"],
                "username": row["username"],
                "full_name": row["full_name"],
                "role": row["role"],
                "is_active": bool(row["is_active"]),
                "created_at": row["created_at"],
                "position": row["position"] or "",
                "department": row["department"] or "",
                "org_unit_id": row["org_unit_id"],
                "org_unit_name": row["org_unit_name"] or "",
                "bio": row["bio"] or "",
                "hire_date": row["hire_date"] or "",
                "hire_position": row["hire_position"] or "",
            }
            for row in rows
        ]
    }


@router.post("/api/users")
def create_user(payload: UserCreatePayload, request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)

    username = payload.username.strip().lower()
    validate_position_department(payload.position.strip(), payload.department.strip())
    hire_position = payload.position.strip()
    validate_position(hire_position)
    if hire_position == HEAD_POSITION:
        raise HTTPException(
            status_code=400,
            detail="Должность 'Руководитель отдела' назначается только через вкладку Структура",
        )
    org_unit_id = payload.org_unit_id
    if org_unit_id is None:
        org_unit_id = infer_org_unit_id_by_department(payload.department.strip(), payload.role)
    validate_org_unit(org_unit_id)
    validate_password_policy(payload.password)
    pwd_hash, pwd_salt = hash_password(payload.password)
    ts = now_utc().isoformat()
    hire_date = normalize_hire_date(payload.hire_date, ts)

    try:
        with db_conn() as conn:
            conn.execute(
                """
                INSERT INTO users (username, full_name, password_hash, password_salt, role, is_active, created_at, updated_at, position, department, org_unit_id, hire_date, hire_position)
                VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    username,
                    payload.full_name.strip(),
                    pwd_hash,
                    pwd_salt,
                    payload.role,
                    ts,
                    ts,
                    payload.position.strip(),
                    payload.department.strip(),
                    org_unit_id,
                    hire_date,
                    hire_position,
                ),
            )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=400, detail="Пользователь с таким логином уже существует") from exc

    audit_log(user["id"], "USER_CREATED", {"username": username, "role": payload.role}, request.client.host if request.client else None)
    process_all_automations()
    return {"message": "Пользователь создан"}


@router.patch("/api/users/{user_id}")
def update_user(user_id: int, payload: UserUpdatePayload, request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)

    previous_active: bool | None = None
    with db_conn() as conn:
        current_row = conn.execute("SELECT id, is_active FROM users WHERE id = ?", (user_id,)).fetchone()
    if not current_row:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    previous_active = bool(current_row["is_active"])

    updates: list[str] = []
    params: list[object] = []

    if payload.full_name is not None:
        updates.append("full_name = ?")
        params.append(payload.full_name.strip())
    if payload.role is not None:
        updates.append("role = ?")
        params.append(payload.role)
    if payload.is_active is not None:
        if int(user_id) == int(user["id"]) and payload.is_active is False:
            raise HTTPException(status_code=400, detail="Администратор не может заблокировать сам себя")
        updates.append("is_active = ?")
        params.append(int(payload.is_active))
    if payload.position is not None:
        target_position = payload.position.strip()
        target_is_head = _is_user_org_head(int(user_id))
        if target_position == HEAD_POSITION and not target_is_head:
            raise HTTPException(
                status_code=400,
                detail="Назначить 'Руководитель отдела' можно только через вкладку Структура",
            )
        if target_is_head and target_position != HEAD_POSITION:
            raise HTTPException(
                status_code=400,
                detail="Для действующего руководителя отдела должность меняется через вкладку Структура",
            )
        if payload.department is None:
            with db_conn() as conn:
                current = conn.execute("SELECT department FROM users WHERE id = ?", (user_id,)).fetchone()
            current_dep = (current["department"] if current else "").strip()
            validate_position_department(target_position, current_dep)
        updates.append("position = ?")
        params.append(target_position)
    if payload.department is not None:
        if payload.position is None:
            with db_conn() as conn:
                current = conn.execute("SELECT position FROM users WHERE id = ?", (user_id,)).fetchone()
            current_pos = (current["position"] if current else "").strip()
            validate_position_department(current_pos, payload.department.strip())
        updates.append("department = ?")
        params.append(payload.department.strip())
    if payload.position is not None and payload.department is not None:
        validate_position_department(payload.position.strip(), payload.department.strip())
    if payload.org_unit_id is not None:
        validate_org_unit(payload.org_unit_id)
        updates.append("org_unit_id = ?")
        params.append(payload.org_unit_id)
    elif payload.department is not None:
        with db_conn() as conn:
            current_role_row = conn.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
        role_for_unit = payload.role or ((current_role_row["role"] if current_role_row else "") or "employee")
        inferred_unit = infer_org_unit_id_by_department(payload.department.strip(), role_for_unit)
        if inferred_unit is not None:
            updates.append("org_unit_id = ?")
            params.append(inferred_unit)
    if payload.hire_date is not None:
        updates.append("hire_date = ?")
        params.append(normalize_hire_date(payload.hire_date, now_utc().isoformat()))
    if payload.hire_position is not None:
        raise HTTPException(status_code=400, detail="Стартовая должность изменяется только при создании пользователя")
    if payload.bio is not None:
        updates.append("bio = ?")
        params.append(payload.bio.strip())
    if payload.password is not None:
        validate_password_policy(payload.password)
        pwd_hash, pwd_salt = hash_password(payload.password)
        updates.append("password_hash = ?")
        params.append(pwd_hash)
        updates.append("password_salt = ?")
        params.append(pwd_salt)

    if not updates:
        raise HTTPException(status_code=400, detail="Нет данных для обновления")

    updates.append("updated_at = ?")
    params.append(now_utc().isoformat())
    params.append(user_id)

    with db_conn() as conn:
        updated = conn.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", tuple(params))

    if updated.rowcount == 0:
        raise HTTPException(status_code=404, detail="Пользователь не найден")

    target_active = payload.is_active if payload.is_active is not None else previous_active
    if previous_active and target_active is False:
        revoke_user_sessions(int(user_id), actor_user_id=int(user["id"]), ip=request.client.host if request.client else None)

    audit_log(user["id"], "USER_UPDATED", {"user_id": user_id}, request.client.host if request.client else None)
    process_all_automations()
    return {"message": "Пользователь обновлен"}


@router.get("/api/audit-logs")
def list_audit_logs(limit: int = Query(default=300, ge=10, le=1000), user=Depends(current_user)) -> dict:
    require_admin(user)
    with db_conn() as conn:
        rows = conn.execute(
            """
            SELECT a.id, a.user_id, a.action, a.details, a.ip_address, a.created_at, u.username, u.full_name
            FROM audit_logs a
            LEFT JOIN users u ON u.id = a.user_id
            ORDER BY a.id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return {
        "items": [
            {
                "id": row["id"],
                "user_id": row["user_id"],
                "action": row["action"],
                "details": row["details"],
                "ip_address": row["ip_address"],
                "created_at": row["created_at"],
                "username": row["username"] or "system",
                "full_name": row["full_name"] or "",
            }
            for row in rows
        ]
    }
