from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core.db import BASE_DIR, db_conn, now_utc

AUTO_LAST_CHECK_KEY = "integrity_last_auto_check_at"
AUTO_LAST_ATTEMPT_KEY = "integrity_last_auto_attempt_at"
AUTO_INTERVAL_HOURS = 24
AUTO_ATTEMPT_COOLDOWN_HOURS = 2


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _critical_paths() -> list[Path]:
    patterns = [
        "app/main.py",
        "app/schemas.py",
        "app/templates/index.html",
        "app/static/app.js",
        "app/static/styles.css",
        "app/core/*.py",
        "app/routers/*.py",
    ]
    seen: set[str] = set()
    paths: list[Path] = []
    for pattern in patterns:
        for path in BASE_DIR.glob(pattern):
            if not path.is_file():
                continue
            key = str(path.resolve()).lower()
            if key in seen:
                continue
            seen.add(key)
            paths.append(path)
    paths.sort(key=lambda p: str(p).lower())
    return paths


def _rel_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(BASE_DIR.resolve())).replace("\\", "/")
    except ValueError:
        return str(path.resolve()).replace("\\", "/")


def rebuild_integrity_baseline() -> dict:
    files = _critical_paths()
    now_iso = now_utc().isoformat()
    with db_conn() as conn:
        conn.execute("DELETE FROM integrity_baseline")
        for path in files:
            rel = _rel_path(path)
            sha = _sha256_file(path)
            conn.execute(
                """
                INSERT INTO integrity_baseline (path, sha256, is_critical, last_checked_at, last_status, last_hash, updated_at)
                VALUES (?, ?, 1, ?, 'ok', ?, ?)
                """,
                (rel, sha, now_iso, sha, now_iso),
            )
            conn.execute(
                """
                INSERT INTO integrity_checks (path, status, expected_sha256, actual_sha256, details, created_at)
                VALUES (?, 'ok', ?, ?, ?, ?)
                """,
                (rel, sha, sha, json.dumps({"source": "baseline_rebuild"}, ensure_ascii=False), now_iso),
            )
    return {"message": "Эталон целостности пересоздан", "tracked_files": len(files), "created_at": now_iso}


def ensure_integrity_baseline() -> None:
    with db_conn() as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM integrity_baseline").fetchone()
    if int(row["cnt"] or 0) == 0:
        rebuild_integrity_baseline()


def run_integrity_check(*, source: str = "manual") -> dict:
    ensure_integrity_baseline()
    now_iso = now_utc().isoformat()
    summary = {"ok": 0, "changed": 0, "missing": 0, "error": 0}
    changed_items: list[dict] = []

    with db_conn() as conn:
        rows = conn.execute("SELECT path, sha256, is_critical FROM integrity_baseline ORDER BY path").fetchall()
        for row in rows:
            rel = str(row["path"])
            expected = str(row["sha256"])
            full_path = (BASE_DIR / rel).resolve()

            status = "ok"
            actual_hash = ""
            details: dict[str, str] = {"source": source}
            try:
                if not full_path.exists() or not full_path.is_file():
                    status = "missing"
                    details["reason"] = "file_not_found"
                else:
                    actual_hash = _sha256_file(full_path)
                    if actual_hash != expected:
                        status = "changed"
                        details["reason"] = "hash_mismatch"
            except Exception as exc:  # noqa: BLE001 - фиксируем проблему конкретного файла
                status = "error"
                details["reason"] = str(exc)[:400]

            summary[status] += 1
            if status in {"changed", "missing", "error"}:
                changed_items.append(
                    {
                        "path": rel,
                        "status": status,
                        "expected_sha256": expected,
                        "actual_sha256": actual_hash,
                    }
                )

            conn.execute(
                """
                INSERT INTO integrity_checks (path, status, expected_sha256, actual_sha256, details, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (rel, status, expected, actual_hash, json.dumps(details, ensure_ascii=False), now_iso),
            )
            conn.execute(
                """
                UPDATE integrity_baseline
                SET last_checked_at = ?, last_status = ?, last_hash = ?, updated_at = ?
                WHERE path = ?
                """,
                (now_iso, status, actual_hash, now_iso, rel),
            )

        conn.execute(
            """
            INSERT INTO security_audit_reports (report_type, summary, report_json, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (
                "integrity_check",
                f"Проверка целостности: ok={summary['ok']}, changed={summary['changed']}, missing={summary['missing']}, error={summary['error']}",
                json.dumps(
                    {
                        "source": source,
                        "summary": summary,
                        "changed_items": changed_items[:80],
                    },
                    ensure_ascii=False,
                ),
                now_iso,
            ),
        )

    return {
        "created_at": now_iso,
        "source": source,
        "summary": summary,
        "changed_items": changed_items,
    }


def get_integrity_status(*, limit: int = 80) -> dict:
    ensure_integrity_baseline()
    with db_conn() as conn:
        rows = conn.execute(
            """
            SELECT b.path, b.sha256, b.last_checked_at, b.last_status, b.last_hash, b.updated_at
            FROM integrity_baseline b
            ORDER BY
                CASE b.last_status WHEN 'changed' THEN 1 WHEN 'missing' THEN 2 WHEN 'error' THEN 3 ELSE 4 END,
                b.path
            """
        ).fetchall()
    items = [
        {
            "path": r["path"],
            "expected_sha256": r["sha256"],
            "last_checked_at": r["last_checked_at"],
            "last_status": r["last_status"],
            "last_hash": r["last_hash"],
            "updated_at": r["updated_at"],
        }
        for r in rows[:limit]
    ]
    summary = {"ok": 0, "changed": 0, "missing": 0, "error": 0, "unknown": 0}
    for r in rows:
        key = str(r["last_status"] or "unknown")
        summary[key] = summary.get(key, 0) + 1
    return {
        "summary": summary,
        "items": items,
        "total": len(rows),
    }


def get_integrity_history(*, limit: int = 200) -> list[dict]:
    with db_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, path, status, expected_sha256, actual_sha256, details, created_at
            FROM integrity_checks
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [
        {
            "id": int(r["id"]),
            "path": r["path"],
            "status": r["status"],
            "expected_sha256": r["expected_sha256"] or "",
            "actual_sha256": r["actual_sha256"] or "",
            "details": r["details"] or "",
            "created_at": r["created_at"],
        }
        for r in rows
    ]


def auto_integrity_check_if_due(now_dt: datetime | None = None) -> dict:
    now_dt = now_dt or now_utc()
    ensure_integrity_baseline()

    with db_conn() as conn:
        last_check_row = conn.execute("SELECT value FROM automation_state WHERE key = ?", (AUTO_LAST_CHECK_KEY,)).fetchone()
        last_attempt_row = conn.execute("SELECT value FROM automation_state WHERE key = ?", (AUTO_LAST_ATTEMPT_KEY,)).fetchone()
        last_check = _parse_dt(last_check_row["value"] if last_check_row else None)
        last_attempt = _parse_dt(last_attempt_row["value"] if last_attempt_row else None)

        if last_attempt and last_attempt > now_dt - timedelta(hours=AUTO_ATTEMPT_COOLDOWN_HOURS):
            return {"ran": False, "reason": "cooldown"}
        if last_check and last_check > now_dt - timedelta(hours=AUTO_INTERVAL_HOURS):
            return {"ran": False, "reason": "fresh"}

        conn.execute(
            """
            INSERT INTO automation_state (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (AUTO_LAST_ATTEMPT_KEY, now_dt.isoformat(), now_dt.isoformat()),
        )

    result = run_integrity_check(source="auto")
    with db_conn() as conn:
        conn.execute(
            """
            INSERT INTO automation_state (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (AUTO_LAST_CHECK_KEY, now_dt.isoformat(), now_dt.isoformat()),
        )
    return {"ran": True, "result": result}
