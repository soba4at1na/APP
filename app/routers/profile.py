from fastapi import APIRouter, Depends, HTTPException, Request

from app.core.auth import audit_log, current_user, user_dict
from app.core.crypto import hash_password, verify_password
from app.core.db import db_conn, now_utc
from app.core.security import validate_password_policy
from app.core.security_monitor import enforce_security_monitor
from app.schemas import ForcePasswordChangePayload, PasswordChangePayload, ProfilePayload, WallPostPayload

router = APIRouter(tags=["profile"])


@router.get("/api/profile/me")
def get_profile(user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        row = conn.execute(
            """
            SELECT
                u.id,
                u.username,
                u.full_name,
                u.role,
                u.is_active,
                u.position,
                u.department,
                u.org_unit_id,
                ou.name AS org_unit_name,
                (
                    SELECT COUNT(*)
                    FROM org_units ouh
                    WHERE ouh.head_user_id = u.id
                ) AS headed_units_count,
                u.bio,
                u.hire_date,
                u.hire_position,
                u.force_password_change
            FROM users u
            LEFT JOIN org_units ou ON ou.id = u.org_unit_id
            WHERE u.id = ?
            """,
            (user["id"],),
        ).fetchone()
    return {"profile": user_dict(row or user)}


@router.patch("/api/profile/me")
def update_profile(payload: ProfilePayload, request: Request, user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        current_row = conn.execute(
            "SELECT full_name FROM users WHERE id = ?",
            (user["id"],),
        ).fetchone()
        if not current_row:
            raise HTTPException(status_code=404, detail="Пользователь не найден")

        current_full_name = (current_row["full_name"] or "").strip()
        requested_full_name = payload.full_name.strip()
        is_admin = str(user["role"]) == "admin"
        if not is_admin and requested_full_name != current_full_name:
            raise HTTPException(status_code=403, detail="Изменение ФИО доступно только администратору")

        target_full_name = requested_full_name if is_admin else current_full_name
        conn.execute(
            """
            UPDATE users
            SET full_name = ?, bio = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                target_full_name,
                payload.bio.strip(),
                now_utc().isoformat(),
                user["id"],
            ),
        )
    audit_log(user["id"], "PROFILE_UPDATED", payload.model_dump(), request.client.host if request.client else None)
    return {"message": "Профиль обновлен"}


@router.post("/api/profile/password")
def change_password(payload: PasswordChangePayload, request: Request, user=Depends(current_user)) -> dict:
    if payload.new_password != payload.confirm_new_password:
        raise HTTPException(status_code=400, detail="Подтверждение пароля не совпадает")
    with db_conn() as conn:
        db_user = conn.execute(
            "SELECT id, password_hash, password_salt FROM users WHERE id = ?",
            (user["id"],),
        ).fetchone()
        if not db_user or not verify_password(payload.current_password, db_user["password_hash"], db_user["password_salt"]):
            raise HTTPException(status_code=400, detail="Текущий пароль указан неверно")

        validate_password_policy(payload.new_password)
        pwd_hash, pwd_salt = hash_password(payload.new_password)
        conn.execute(
            "UPDATE users SET password_hash = ?, password_salt = ?, force_password_change = 0, updated_at = ? WHERE id = ?",
            (pwd_hash, pwd_salt, now_utc().isoformat(), user["id"]),
        )

    audit_log(user["id"], "PASSWORD_CHANGED", {}, request.client.host if request.client else None)
    return {"message": "Пароль обновлен"}


@router.post("/api/profile/password/force")
def force_change_password(payload: ForcePasswordChangePayload, request: Request, user=Depends(current_user)) -> dict:
    if payload.new_password != payload.confirm_new_password:
        raise HTTPException(status_code=400, detail="Подтверждение пароля не совпадает")
    validate_password_policy(payload.new_password)
    pwd_hash, pwd_salt = hash_password(payload.new_password)
    with db_conn() as conn:
        db_user = conn.execute("SELECT id, force_password_change FROM users WHERE id = ?", (user["id"],)).fetchone()
        if not db_user:
            raise HTTPException(status_code=404, detail="Пользователь не найден")
        conn.execute(
            "UPDATE users SET password_hash = ?, password_salt = ?, force_password_change = 0, updated_at = ? WHERE id = ?",
            (pwd_hash, pwd_salt, now_utc().isoformat(), user["id"]),
        )

    audit_log(user["id"], "PASSWORD_CHANGED_FORCED", {}, request.client.host if request.client else None)
    return {"message": "Пароль обновлен"}


@router.post("/api/profile/posts")
def create_profile_post(payload: WallPostPayload, request: Request, user=Depends(current_user)) -> dict:
    if user["role"] == "admin":
        raise HTTPException(status_code=403, detail="Администратор публикует записи только в общей стене")
    ts = now_utc().isoformat()
    monitor_result = enforce_security_monitor(
        user=user,
        action="profile_post_create",
        resource_type="wall_post",
        resource_id=None,
        ip_address=request.client.host if request.client else None,
        content_texts=[payload.title.strip(), payload.text.strip()],
        metadata={"from_profile": True},
    )
    with db_conn() as conn:
        conn.execute(
            """
            INSERT INTO wall_posts (author_id, title, text, is_published, created_at, updated_at)
            VALUES (?, ?, ?, 1, ?, ?)
            """,
            (user["id"], payload.title.strip(), payload.text.strip(), ts, ts),
        )
    audit_log(user["id"], "POST_CREATED", {"from_profile": True, "is_published": True}, request.client.host if request.client else None)
    return {"message": "Запись опубликована", "security_monitor": monitor_result}
