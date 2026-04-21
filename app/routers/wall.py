from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.core.auth import audit_log, current_user
from app.core.db import db_conn, now_utc
from app.core.security_monitor import enforce_security_monitor
from app.schemas import WallCommentPayload, WallModerationPayload, WallPostPayload

router = APIRouter(tags=["wall"])


def _is_friend(user_a: int, user_b: int) -> bool:
    if user_a == user_b:
        return True
    low, high = sorted((user_a, user_b))
    with db_conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM friendships WHERE user_low = ? AND user_high = ?",
            (low, high),
        ).fetchone()
    return bool(row)


def _can_edit_post(viewer: dict, author_id: int, author_role: str) -> bool:
    if int(author_id) == int(viewer["id"]):
        return True
    if viewer["role"] != "admin":
        return False
    # Администратор может редактировать только посты администраторов в общей стене,
    # но не посты сотрудников с их личных страниц.
    return author_role == "admin"


def _can_moderate_post(viewer: dict, author_id: int, author_role: str) -> bool:
    if viewer["role"] != "admin":
        return False
    if int(author_id) == int(viewer["id"]):
        return False
    return author_role != "admin"


def _posts_rows(
    viewer_id: int,
    viewer_role: str,
    *,
    search: str = "",
    author_id: int | None = None,
    limit: int = 30,
    offset: int = 0,
):
    search_q = search.strip().casefold()
    where: list[str] = []
    params: list[object] = []

    if viewer_role == "admin":
        where.append("1=1")
    else:
        where.append(
            """
            p.is_published = 1
            AND (
                u.role = 'admin'
                OR p.author_id = ?
                OR EXISTS(
                    SELECT 1
                    FROM friendships f
                    WHERE (f.user_low = p.author_id AND f.user_high = ?)
                       OR (f.user_high = p.author_id AND f.user_low = ?)
                )
            )
            """
        )
        params.extend([viewer_id, viewer_id, viewer_id])

    if author_id is not None:
        where.append("p.author_id = ?")
        params.append(author_id)

    sql_base = f"""
        SELECT
            p.id,
            p.title,
            p.text,
            p.is_published,
            p.created_at,
            p.updated_at,
            p.author_id,
            u.full_name AS author_name,
            u.username AS author_username,
            u.role AS author_role,
            (SELECT COUNT(*) FROM wall_likes wl WHERE wl.post_id = p.id) AS likes_count,
            (SELECT COUNT(*) FROM wall_comments wc WHERE wc.post_id = p.id) AS comments_count,
            EXISTS(SELECT 1 FROM wall_likes wl2 WHERE wl2.post_id = p.id AND wl2.user_id = ?) AS viewer_liked
        FROM wall_posts p
        JOIN users u ON u.id = p.author_id
        WHERE {' AND '.join(where)}
        ORDER BY p.created_at DESC
    """
    params = [viewer_id, *params]
    with db_conn() as conn:
        if not search_q:
            sql = f"{sql_base} LIMIT ? OFFSET ?"
            return conn.execute(sql, tuple([*params, limit, offset])).fetchall()
        rows = conn.execute(sql_base, tuple(params)).fetchall()
    filtered = []
    for row in rows:
        haystack = f"{row['title'] or ''} {row['text'] or ''}".casefold()
        if search_q in haystack:
            filtered.append(row)
    return filtered[offset:offset + limit]


@router.get("/api/wall/posts")
def list_wall_posts(
    search: str = Query(default="", max_length=120),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user=Depends(current_user),
) -> dict[str, Any]:
    rows = _posts_rows(user["id"], user["role"], search=search, limit=limit, offset=offset)

    return {
        "items": [
            {
                "id": row["id"],
                "title": row["title"] or "",
                "text": row["text"],
                "is_published": bool(row["is_published"]),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "author_id": row["author_id"],
                "author_name": row["author_name"],
                "author_username": row["author_username"],
                "author_role": row["author_role"],
                "likes_count": row["likes_count"],
                "comments_count": row["comments_count"],
                "viewer_liked": bool(row["viewer_liked"]),
                "can_edit": _can_edit_post(user, row["author_id"], row["author_role"]),
                "can_moderate": _can_moderate_post(user, row["author_id"], row["author_role"]),
            }
            for row in rows
        ]
    }


@router.get("/api/users/{target_user_id}/posts")
def list_user_posts(
    target_user_id: int,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user=Depends(current_user),
) -> dict[str, Any]:
    with db_conn() as conn:
        target = conn.execute("SELECT id, is_active, role FROM users WHERE id = ?", (target_user_id,)).fetchone()
    if not target or target["is_active"] != 1:
        raise HTTPException(status_code=404, detail="Пользователь не найден")

    viewer_role = user["role"]
    if int(user["id"]) == int(target_user_id):
        viewer_role = "admin"
    if viewer_role != "admin" and target["role"] != "admin" and not _is_friend(int(user["id"]), int(target_user_id)):
        return {"items": []}
    rows = _posts_rows(user["id"], viewer_role, author_id=target_user_id, limit=limit, offset=offset)

    return {
        "items": [
            {
                "id": row["id"],
                "title": row["title"] or "",
                "text": row["text"],
                "is_published": bool(row["is_published"]),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "author_id": row["author_id"],
                "author_name": row["author_name"],
                "author_username": row["author_username"],
                "author_role": row["author_role"],
                "likes_count": row["likes_count"],
                "comments_count": row["comments_count"],
                "viewer_liked": bool(row["viewer_liked"]),
                "can_edit": _can_edit_post(user, row["author_id"], row["author_role"]),
                "can_moderate": _can_moderate_post(user, row["author_id"], row["author_role"]),
            }
            for row in rows
        ]
    }


@router.post("/api/wall/posts")
def create_wall_post(payload: WallPostPayload, request: Request, user=Depends(current_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Публикации в общей стене доступны только администратору")
    ts = now_utc().isoformat()
    is_published = payload.is_published
    monitor_result = enforce_security_monitor(
        user=user,
        action="wall_post_create",
        resource_type="wall_post",
        resource_id=None,
        ip_address=request.client.host if request.client else None,
        content_texts=[payload.title.strip(), payload.text.strip()],
        metadata={"is_published": bool(is_published)},
    )

    with db_conn() as conn:
        conn.execute(
            "INSERT INTO wall_posts (author_id, title, text, is_published, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (user["id"], payload.title.strip(), payload.text.strip(), int(is_published), ts, ts),
        )

    audit_log(user["id"], "POST_CREATED", {"is_published": is_published}, request.client.host if request.client else None)
    return {"message": "Пост опубликован", "security_monitor": monitor_result}


@router.patch("/api/wall/posts/{post_id}")
def update_wall_post(post_id: int, payload: WallPostPayload, request: Request, user=Depends(current_user)) -> dict:
    monitor_result = enforce_security_monitor(
        user=user,
        action="wall_post_update",
        resource_type="wall_post",
        resource_id=str(post_id),
        ip_address=request.client.host if request.client else None,
        content_texts=[payload.title.strip(), payload.text.strip()],
        metadata={"is_published": bool(payload.is_published)},
    )
    with db_conn() as conn:
        post = conn.execute(
            """
            SELECT p.author_id, u.role AS author_role
            FROM wall_posts p
            JOIN users u ON u.id = p.author_id
            WHERE p.id = ?
            """,
            (post_id,),
        ).fetchone()
        if not post:
            raise HTTPException(status_code=404, detail="Пост не найден")
        if not _can_edit_post(user, post["author_id"], post["author_role"]):
            raise HTTPException(status_code=403, detail="Нет прав на редактирование")

        if user["role"] == "admin":
            conn.execute(
                "UPDATE wall_posts SET text = ?, is_published = ?, updated_at = ? WHERE id = ?",
                (payload.text.strip(), int(payload.is_published), now_utc().isoformat(), post_id),
            )
            conn.execute(
                "UPDATE wall_posts SET title = ? WHERE id = ?",
                (payload.title.strip(), post_id),
            )
        else:
            conn.execute("UPDATE wall_posts SET text = ?, updated_at = ? WHERE id = ?", (payload.text.strip(), now_utc().isoformat(), post_id))
            conn.execute("UPDATE wall_posts SET title = ? WHERE id = ?", (payload.title.strip(), post_id))

    audit_log(user["id"], "POST_UPDATED", {"post_id": post_id}, request.client.host if request.client else None)
    return {"message": "Пост обновлен", "security_monitor": monitor_result}


@router.post("/api/wall/posts/{post_id}/moderate")
def moderate_wall_post(post_id: int, payload: WallModerationPayload, request: Request, user=Depends(current_user)) -> dict:
    reason = payload.comment.strip()
    with db_conn() as conn:
        post = conn.execute(
            """
            SELECT p.author_id, u.role AS author_role, p.is_published
            FROM wall_posts p
            JOIN users u ON u.id = p.author_id
            WHERE p.id = ?
            """,
            (post_id,),
        ).fetchone()
        if not post:
            raise HTTPException(status_code=404, detail="Пост не найден")
        if not _can_moderate_post(user, post["author_id"], post["author_role"]):
            raise HTTPException(status_code=403, detail="Нет прав на модерацию этого поста")

        action = payload.action
        if action == "hide":
            conn.execute(
                "UPDATE wall_posts SET is_published = 0, updated_at = ? WHERE id = ?",
                (now_utc().isoformat(), post_id),
            )
            audit_action = "POST_MODERATED_HIDE"
            message = "Пост скрыт"
        elif action == "unhide":
            conn.execute(
                "UPDATE wall_posts SET is_published = 1, updated_at = ? WHERE id = ?",
                (now_utc().isoformat(), post_id),
            )
            audit_action = "POST_MODERATED_UNHIDE"
            message = "Пост снова опубликован"
        else:
            conn.execute("DELETE FROM wall_posts WHERE id = ?", (post_id,))
            audit_action = "POST_MODERATED_DELETE"
            message = "Пост удален модератором"

    audit_log(
        user["id"],
        audit_action,
        {"post_id": post_id, "author_id": post["author_id"], "comment": reason},
        request.client.host if request.client else None,
    )
    return {"message": message}


@router.delete("/api/wall/posts/{post_id}")
def delete_wall_post(post_id: int, request: Request, user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        post = conn.execute(
            """
            SELECT p.author_id, u.role AS author_role
            FROM wall_posts p
            JOIN users u ON u.id = p.author_id
            WHERE p.id = ?
            """,
            (post_id,),
        ).fetchone()
        if not post:
            raise HTTPException(status_code=404, detail="Пост не найден")
        if not _can_edit_post(user, post["author_id"], post["author_role"]):
            raise HTTPException(status_code=403, detail="Нет прав на удаление")
        conn.execute("DELETE FROM wall_posts WHERE id = ?", (post_id,))

    audit_log(user["id"], "POST_DELETED", {"post_id": post_id}, request.client.host if request.client else None)
    return {"message": "Пост удален"}


@router.post("/api/wall/posts/{post_id}/like")
def toggle_post_like(post_id: int, request: Request, user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        exists_post = conn.execute("SELECT id FROM wall_posts WHERE id = ?", (post_id,)).fetchone()
        if not exists_post:
            raise HTTPException(status_code=404, detail="Пост не найден")

        like = conn.execute("SELECT 1 FROM wall_likes WHERE post_id = ? AND user_id = ?", (post_id, user["id"])).fetchone()
        if like:
            conn.execute("DELETE FROM wall_likes WHERE post_id = ? AND user_id = ?", (post_id, user["id"]))
            liked = False
        else:
            conn.execute(
                "INSERT INTO wall_likes (post_id, user_id, created_at) VALUES (?, ?, ?)",
                (post_id, user["id"], now_utc().isoformat()),
            )
            liked = True

        total = conn.execute("SELECT COUNT(*) AS cnt FROM wall_likes WHERE post_id = ?", (post_id,)).fetchone()["cnt"]

    audit_log(user["id"], "POST_LIKED" if liked else "POST_UNLIKED", {"post_id": post_id}, request.client.host if request.client else None)
    return {"liked": liked, "likes_count": total}


@router.get("/api/wall/posts/{post_id}/comments")
def list_comments(post_id: int, user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        post = conn.execute("SELECT id FROM wall_posts WHERE id = ?", (post_id,)).fetchone()
        if not post:
            raise HTTPException(status_code=404, detail="Пост не найден")

        rows = conn.execute(
            """
            SELECT c.id, c.text, c.author_id, c.created_at, u.full_name AS author_name
            FROM wall_comments c
            JOIN users u ON u.id = c.author_id
            WHERE c.post_id = ?
            ORDER BY c.created_at ASC
            """,
            (post_id,),
        ).fetchall()

    return {
        "items": [
            {
                "id": row["id"],
                "text": row["text"],
                "author_id": row["author_id"],
                "author_name": row["author_name"],
                "created_at": row["created_at"],
                "can_delete": user["role"] == "admin" or row["author_id"] == user["id"],
            }
            for row in rows
        ]
    }


@router.post("/api/wall/posts/{post_id}/comments")
def add_comment(post_id: int, payload: WallCommentPayload, request: Request, user=Depends(current_user)) -> dict:
    monitor_result = enforce_security_monitor(
        user=user,
        action="wall_comment_create",
        resource_type="wall_comment",
        resource_id=str(post_id),
        ip_address=request.client.host if request.client else None,
        content_texts=[payload.text.strip()],
        metadata={"post_id": int(post_id)},
    )
    with db_conn() as conn:
        post = conn.execute("SELECT id FROM wall_posts WHERE id = ?", (post_id,)).fetchone()
        if not post:
            raise HTTPException(status_code=404, detail="Пост не найден")
        conn.execute(
            "INSERT INTO wall_comments (post_id, author_id, text, created_at) VALUES (?, ?, ?, ?)",
            (post_id, user["id"], payload.text.strip(), now_utc().isoformat()),
        )

    audit_log(user["id"], "COMMENT_ADDED", {"post_id": post_id}, request.client.host if request.client else None)
    return {"message": "Комментарий добавлен", "security_monitor": monitor_result}


@router.delete("/api/wall/comments/{comment_id}")
def delete_comment(comment_id: int, request: Request, user=Depends(current_user)) -> dict:
    with db_conn() as conn:
        comment = conn.execute("SELECT author_id FROM wall_comments WHERE id = ?", (comment_id,)).fetchone()
        if not comment:
            raise HTTPException(status_code=404, detail="Комментарий не найден")
        if user["role"] != "admin" and comment["author_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Нет прав на удаление")
        conn.execute("DELETE FROM wall_comments WHERE id = ?", (comment_id,))

    audit_log(user["id"], "COMMENT_DELETED", {"comment_id": comment_id}, request.client.host if request.client else None)
    return {"message": "Комментарий удален"}
