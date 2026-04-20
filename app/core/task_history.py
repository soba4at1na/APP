import json
import sqlite3


def record_task_event(
    conn: sqlite3.Connection,
    task_id: int,
    *,
    event_type: str,
    changed_by: int | None = None,
    from_status: str | None = None,
    to_status: str | None = None,
    comment: str | None = None,
    metadata: dict | None = None,
    created_at: str | None = None,
) -> None:
    payload = json.dumps(metadata or {}, ensure_ascii=False)
    conn.execute(
        """
        INSERT INTO task_history (
            task_id, event_type, from_status, to_status, changed_by, comment, metadata, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, COALESCE(?, CURRENT_TIMESTAMP))
        """,
        (
            int(task_id),
            event_type,
            from_status,
            to_status,
            changed_by,
            (comment or "").strip(),
            payload,
            created_at,
        ),
    )


def list_task_history(conn: sqlite3.Connection, task_id: int, *, limit: int = 80) -> list[dict]:
    rows = conn.execute(
        """
        SELECT
            th.id,
            th.task_id,
            th.event_type,
            th.from_status,
            th.to_status,
            th.changed_by,
            th.comment,
            th.metadata,
            th.created_at,
            u.full_name AS actor_name,
            u.username AS actor_username
        FROM task_history th
        LEFT JOIN users u ON u.id = th.changed_by
        WHERE th.task_id = ?
        ORDER BY th.id DESC
        LIMIT ?
        """,
        (int(task_id), max(1, min(int(limit), 300))),
    ).fetchall()
    items: list[dict] = []
    for row in rows:
        try:
            metadata = json.loads(row["metadata"] or "{}")
        except json.JSONDecodeError:
            metadata = {}
        items.append(
            {
                "id": int(row["id"]),
                "task_id": int(row["task_id"]),
                "event_type": row["event_type"],
                "from_status": row["from_status"] or "",
                "to_status": row["to_status"] or "",
                "changed_by": row["changed_by"],
                "actor_name": row["actor_name"] or "",
                "actor_username": row["actor_username"] or "",
                "comment": row["comment"] or "",
                "metadata": metadata,
                "created_at": row["created_at"],
            }
        )
    return items
