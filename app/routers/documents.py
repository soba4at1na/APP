import base64
import binascii
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request

from app.core.auth import audit_log, current_user, require_admin
from app.core.db import UPLOADS_DIR, db_conn, now_utc
from app.core.security_monitor import enforce_security_monitor
from app.schemas import DocumentPayload

router = APIRouter(tags=["documents"])


@router.get("/api/documents")
def list_documents(user=Depends(current_user)) -> dict:
    _ = user
    with db_conn() as conn:
        rows = conn.execute(
            """
            SELECT d.id, d.title, d.description, d.url, d.created_at, d.storage_type, d.file_name, d.file_size, d.mime_type, d.uploaded_by AS author_id, u.full_name AS author_name
            FROM documents d
            JOIN users u ON u.id = d.uploaded_by
            ORDER BY d.created_at DESC
            """
        ).fetchall()

    return {
        "items": [
            {
                "id": r["id"],
                "title": r["title"],
                "description": r["description"],
                "url": r["url"],
                "created_at": r["created_at"],
                "author_id": r["author_id"],
                "author_name": r["author_name"],
                "storage_type": r["storage_type"] or "link",
                "file_name": r["file_name"] or "",
                "file_size": int(r["file_size"] or 0),
                "mime_type": r["mime_type"] or "",
            }
            for r in rows
        ]
    }


@router.post("/api/documents")
def create_document(payload: DocumentPayload, request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)
    monitor_result = enforce_security_monitor(
        user=user,
        action="document_create_link",
        resource_type="document",
        resource_id=None,
        ip_address=request.client.host if request.client else None,
        content_texts=[payload.title.strip(), payload.description.strip(), payload.url.strip()],
        metadata={"storage_type": "link"},
    )
    with db_conn() as conn:
        conn.execute(
            """
            INSERT INTO documents (title, description, url, storage_type, uploaded_by, created_at)
            VALUES (?, ?, ?, 'link', ?, ?)
            """,
            (payload.title.strip(), payload.description.strip(), payload.url.strip(), user["id"], now_utc().isoformat()),
        )

    audit_log(user["id"], "DOC_CREATED", payload.model_dump(), request.client.host if request.client else None)
    return {"message": "Документ добавлен", "security_monitor": monitor_result}


@router.post("/api/documents/upload")
def upload_document(payload: dict, request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)
    safe_title = str(payload.get("title", "")).strip()
    safe_description = str(payload.get("description", "")).strip()
    file_name = str(payload.get("file_name", "")).strip()
    mime_type = str(payload.get("mime_type", "")).strip() or "application/octet-stream"
    content_b64 = str(payload.get("content_base64", "")).strip()
    if not safe_title:
        raise HTTPException(status_code=400, detail="Название документа обязательно")
    if not file_name:
        raise HTTPException(status_code=400, detail="Файл не передан")
    if not content_b64:
        raise HTTPException(status_code=400, detail="Содержимое файла не передано")
    ext = Path(file_name).suffix
    stored_name = f"{uuid4().hex}{ext}"
    dst = UPLOADS_DIR / stored_name
    try:
        content = base64.b64decode(content_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Некорректный формат файла") from exc
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="Пустой файл не допускается")
    if len(content) > 25 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Файл слишком большой (максимум 25 МБ)")
    monitor_result = enforce_security_monitor(
        user=user,
        action="document_upload",
        resource_type="document",
        resource_id=None,
        ip_address=request.client.host if request.client else None,
        content_texts=[safe_title, safe_description, file_name],
        metadata={"storage_type": "file", "file_name": file_name, "file_size": len(content)},
    )
    dst.write_bytes(content)

    file_url = f"/files/{stored_name}"
    with db_conn() as conn:
        conn.execute(
            """
            INSERT INTO documents (title, description, url, storage_type, file_path, file_name, file_size, mime_type, uploaded_by, created_at)
            VALUES (?, ?, ?, 'file', ?, ?, ?, ?, ?, ?)
            """,
            (
                safe_title,
                safe_description,
                file_url,
                str(dst),
                file_name,
                len(content),
                mime_type,
                user["id"],
                now_utc().isoformat(),
            ),
        )

    audit_log(
        user["id"],
        "DOC_CREATED",
        {"title": safe_title, "storage_type": "file", "file_name": file_name, "file_size": len(content)},
        request.client.host if request.client else None,
    )
    return {"message": "Файл документа загружен", "security_monitor": monitor_result}


@router.delete("/api/documents/{doc_id}")
def delete_document(doc_id: int, request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)
    file_path: str | None = None
    with db_conn() as conn:
        doc = conn.execute("SELECT storage_type, file_path FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if not doc:
            raise HTTPException(status_code=404, detail="Документ не найден")
        file_path = doc["file_path"] if doc["storage_type"] == "file" else None
        conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))

    if file_path:
        p = Path(file_path)
        if p.exists():
            p.unlink(missing_ok=True)

    audit_log(user["id"], "DOC_DELETED", {"doc_id": doc_id}, request.client.host if request.client else None)
    return {"message": "Документ удален"}
