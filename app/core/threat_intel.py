from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.core.db import BASE_DIR, db_conn, now_utc

THREAT_FEEDS_DIR = BASE_DIR / "data" / "threat_feeds"
THREAT_FEEDS_DIR.mkdir(parents=True, exist_ok=True)

AUTO_LAST_SUCCESS_KEY = "threat_feeds_last_auto_update_at"
AUTO_LAST_ATTEMPT_KEY = "threat_feeds_last_auto_attempt_at"
AUTO_INTERVAL_DAYS = 7
AUTO_ATTEMPT_COOLDOWN_HOURS = 6

REMOTE_FEEDS: dict[str, dict[str, str]] = {
    "cve": {
        "title": "CVE (CISA KEV)",
        "url": "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json",
        "file_name": "cve_kev.json",
    },
    "mitre_attack": {
        "title": "MITRE ATT&CK Enterprise",
        "url": "https://raw.githubusercontent.com/mitre-attack/attack-stix-data/master/enterprise-attack/enterprise-attack.json",
        "file_name": "mitre_attack_enterprise.json",
    },
}

LOCAL_FEEDS: dict[str, dict[str, str]] = {
    "bdu_fstec": {
        "title": "БДУ ФСТЭК",
        "file_name": "bdu_fstec_local.json",
    }
}

ALL_FEEDS = {**REMOTE_FEEDS, **LOCAL_FEEDS}


class ThreatFeedError(RuntimeError):
    pass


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


def _feed_path(source: str) -> Path:
    conf = ALL_FEEDS.get(source)
    if not conf:
        raise ThreatFeedError(f"Unknown feed source: {source}")
    return THREAT_FEEDS_DIR / conf["file_name"]


def _sha256_of_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_of_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ThreatFeedError(f"Cannot read feed file {path.name}: {exc}") from exc


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _download_json(url: str, *, timeout_seconds: int = 8, max_bytes: int = 90 * 1024 * 1024) -> Any:
    req = urllib.request.Request(
        url,
        method="GET",
        headers={"User-Agent": "CorporatePortalThreatIntel/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            data = resp.read(max_bytes + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ThreatFeedError(f"Download failed: {exc}") from exc
    if len(data) > max_bytes:
        raise ThreatFeedError("Feed response is too large")
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ThreatFeedError(f"Invalid JSON payload: {exc}") from exc


def _count_records(source: str, payload: Any) -> int:
    if source == "cve":
        vulnerabilities = payload.get("vulnerabilities") if isinstance(payload, dict) else None
        return len(vulnerabilities or [])
    if source == "mitre_attack":
        objects = payload.get("objects") if isinstance(payload, dict) else None
        if not isinstance(objects, list):
            return 0
        return sum(1 for item in objects if isinstance(item, dict) and item.get("type") == "attack-pattern")
    if source == "bdu_fstec":
        if isinstance(payload, list):
            return len(payload)
        if isinstance(payload, dict):
            if isinstance(payload.get("items"), list):
                return len(payload["items"])
            if isinstance(payload.get("records"), list):
                return len(payload["records"])
        return 0
    return 0


def _upsert_feed_status(
    conn,
    *,
    source: str,
    file_path: Path,
    sha256: str,
    records_count: int,
    last_success_at: str | None,
    last_error: str | None,
) -> None:
    now_iso = now_utc().isoformat()
    conn.execute(
        """
        INSERT INTO threat_feeds (source, file_path, sha256, records_count, last_success_at, last_error, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(source) DO UPDATE SET
            file_path = excluded.file_path,
            sha256 = excluded.sha256,
            records_count = excluded.records_count,
            last_success_at = excluded.last_success_at,
            last_error = excluded.last_error,
            updated_at = excluded.updated_at
        """,
        (
            source,
            str(file_path),
            sha256,
            int(records_count),
            last_success_at,
            last_error,
            now_iso,
        ),
    )


def _ensure_bdu_local_file() -> Path:
    path = _feed_path("bdu_fstec")
    if path.exists():
        return path
    payload = {
        "source": "manual",
        "description": "Локальная копия БДУ ФСТЭК. Заполняется вручную администратором.",
        "updated_at": now_utc().isoformat(),
        "items": [],
    }
    _write_json(path, payload)
    return path


def ensure_threat_feeds_initialized() -> None:
    bdu_path = _ensure_bdu_local_file()
    with db_conn() as conn:
        # Локальный БДУ-файл всегда должен быть отражен в БД.
        bdu_payload = _read_json(bdu_path)
        _upsert_feed_status(
            conn,
            source="bdu_fstec",
            file_path=bdu_path,
            sha256=_sha256_of_file(bdu_path),
            records_count=_count_records("bdu_fstec", bdu_payload),
            last_success_at=now_utc().isoformat(),
            last_error=None,
        )
        for source in REMOTE_FEEDS:
            row = conn.execute("SELECT 1 FROM threat_feeds WHERE source = ?", (source,)).fetchone()
            if row:
                continue
            path = _feed_path(source)
            if path.exists():
                payload = _read_json(path)
                _upsert_feed_status(
                    conn,
                    source=source,
                    file_path=path,
                    sha256=_sha256_of_file(path),
                    records_count=_count_records(source, payload),
                    last_success_at=now_utc().isoformat(),
                    last_error=None,
                )
            else:
                _upsert_feed_status(
                    conn,
                    source=source,
                    file_path=path,
                    sha256="",
                    records_count=0,
                    last_success_at=None,
                    last_error="Локальная копия не загружена",
                )


def update_threat_feeds(*, include_remote: bool = True) -> dict:
    ensure_threat_feeds_initialized()
    results: list[dict[str, Any]] = []
    now_iso = now_utc().isoformat()

    if include_remote:
        for source, conf in REMOTE_FEEDS.items():
            path = _feed_path(source)
            with db_conn() as conn:
                prev = conn.execute(
                    "SELECT sha256, records_count, last_success_at FROM threat_feeds WHERE source = ?",
                    (source,),
                ).fetchone()
            prev_sha = (prev["sha256"] if prev else "") or ""
            prev_records = int(prev["records_count"] or 0) if prev else 0
            prev_last_success = (prev["last_success_at"] if prev else None)

            try:
                payload = _download_json(conf["url"])
                raw_bytes = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
                sha = _sha256_of_bytes(raw_bytes)
                records = _count_records(source, payload)
                changed = bool(sha and sha != prev_sha)
                if changed or not path.exists():
                    _write_json(path, payload)
                with db_conn() as conn:
                    _upsert_feed_status(
                        conn,
                        source=source,
                        file_path=path,
                        sha256=sha,
                        records_count=records,
                        last_success_at=now_iso,
                        last_error=None,
                    )
                results.append(
                    {
                        "source": source,
                        "title": conf["title"],
                        "status": "updated" if changed else "unchanged",
                        "changed": changed,
                        "records_count": records,
                        "sha256": sha,
                        "file_path": str(path),
                    }
                )
            except Exception as exc:  # noqa: BLE001 - фиксируем ошибку источника и продолжаем остальные
                with db_conn() as conn:
                    _upsert_feed_status(
                        conn,
                        source=source,
                        file_path=path,
                        sha256=prev_sha,
                        records_count=prev_records,
                        last_success_at=prev_last_success,
                        last_error=str(exc)[:500],
                    )
                results.append(
                    {
                        "source": source,
                        "title": conf["title"],
                        "status": "error",
                        "error": str(exc),
                        "file_path": str(path),
                    }
                )

    bdu_path = _ensure_bdu_local_file()
    bdu_payload = _read_json(bdu_path)
    bdu_sha = _sha256_of_file(bdu_path)
    bdu_count = _count_records("bdu_fstec", bdu_payload)
    with db_conn() as conn:
        prev_bdu = conn.execute(
            "SELECT sha256 FROM threat_feeds WHERE source = 'bdu_fstec'",
        ).fetchone()
    bdu_changed = bool(bdu_sha and bdu_sha != ((prev_bdu["sha256"] if prev_bdu else "") or ""))
    with db_conn() as conn:
        _upsert_feed_status(
            conn,
            source="bdu_fstec",
            file_path=bdu_path,
            sha256=bdu_sha,
            records_count=bdu_count,
            last_success_at=now_iso,
            last_error=None,
        )
    results.append(
        {
            "source": "bdu_fstec",
            "title": LOCAL_FEEDS["bdu_fstec"]["title"],
            "status": "updated" if bdu_changed else "unchanged",
            "changed": bdu_changed,
            "records_count": bdu_count,
            "sha256": bdu_sha,
            "file_path": str(bdu_path),
        }
    )

    return {"updated_at": now_iso, "results": results}


def list_threat_feeds() -> dict:
    ensure_threat_feeds_initialized()
    with db_conn() as conn:
        rows = conn.execute(
            """
            SELECT source, file_path, sha256, records_count, last_success_at, last_error, updated_at
            FROM threat_feeds
            ORDER BY CASE source WHEN 'cve' THEN 1 WHEN 'mitre_attack' THEN 2 WHEN 'bdu_fstec' THEN 3 ELSE 100 END
            """
        ).fetchall()
    items: list[dict[str, Any]] = []
    for row in rows:
        source = str(row["source"])
        conf = ALL_FEEDS.get(source, {})
        items.append(
            {
                "source": source,
                "title": conf.get("title", source),
                "file_path": row["file_path"],
                "sha256": row["sha256"],
                "records_count": int(row["records_count"] or 0),
                "last_success_at": row["last_success_at"],
                "last_error": row["last_error"] or "",
                "updated_at": row["updated_at"],
                "is_remote": source in REMOTE_FEEDS,
            }
        )
    return {"items": items}


def import_local_bdu_feed(payload: Any) -> dict:
    if isinstance(payload, dict):
        normalized = payload
    elif isinstance(payload, list):
        normalized = {"source": "manual", "updated_at": now_utc().isoformat(), "items": payload}
    else:
        raise ThreatFeedError("Неподдерживаемый формат локальной БДУ-копии")

    path = _ensure_bdu_local_file()
    _write_json(path, normalized)

    with db_conn() as conn:
        _upsert_feed_status(
            conn,
            source="bdu_fstec",
            file_path=path,
            sha256=_sha256_of_file(path),
            records_count=_count_records("bdu_fstec", normalized),
            last_success_at=now_utc().isoformat(),
            last_error=None,
        )

    return {
        "message": "Локальная копия БДУ обновлена",
        "source": "bdu_fstec",
        "file_path": str(path),
    }


def feed_preview(source: str, *, limit: int = 30) -> dict:
    src = source.strip().lower()
    if src not in ALL_FEEDS:
        raise ThreatFeedError("Неизвестный источник")
    path = _feed_path(src)
    if not path.exists():
        return {"source": src, "items": []}
    payload = _read_json(path)

    if src == "cve":
        rows = payload.get("vulnerabilities") if isinstance(payload, dict) else []
        items = []
        for item in rows[:limit]:
            if not isinstance(item, dict):
                continue
            items.append(
                {
                    "cve": item.get("cveID") or "",
                    "vendor": item.get("vendorProject") or "",
                    "product": item.get("product") or "",
                    "short_description": item.get("shortDescription") or "",
                    "date_added": item.get("dateAdded") or "",
                    "due_date": item.get("dueDate") or "",
                    "known_ransomware": item.get("knownRansomwareCampaignUse") or "",
                }
            )
        return {"source": src, "items": items}

    if src == "mitre_attack":
        objects = payload.get("objects") if isinstance(payload, dict) else []
        items = []
        for obj in objects:
            if not isinstance(obj, dict) or obj.get("type") != "attack-pattern":
                continue
            items.append(
                {
                    "id": obj.get("id") or "",
                    "name": obj.get("name") or "",
                    "description": str(obj.get("description") or "")[:240],
                    "created": obj.get("created") or "",
                }
            )
            if len(items) >= limit:
                break
        return {"source": src, "items": items}

    if isinstance(payload, dict):
        if isinstance(payload.get("items"), list):
            items = payload["items"][:limit]
        elif isinstance(payload.get("records"), list):
            items = payload["records"][:limit]
        else:
            items = []
    elif isinstance(payload, list):
        items = payload[:limit]
    else:
        items = []
    return {"source": src, "items": items}


def auto_update_threat_feeds_if_due(now_dt: datetime | None = None) -> dict:
    now_dt = now_dt or now_utc()
    ensure_threat_feeds_initialized()

    with db_conn() as conn:
        last_success_row = conn.execute("SELECT value FROM automation_state WHERE key = ?", (AUTO_LAST_SUCCESS_KEY,)).fetchone()
        last_attempt_row = conn.execute("SELECT value FROM automation_state WHERE key = ?", (AUTO_LAST_ATTEMPT_KEY,)).fetchone()
        last_success = _parse_dt(last_success_row["value"] if last_success_row else None)
        last_attempt = _parse_dt(last_attempt_row["value"] if last_attempt_row else None)

        if last_attempt and last_attempt > now_dt - timedelta(hours=AUTO_ATTEMPT_COOLDOWN_HOURS):
            return {"ran": False, "reason": "cooldown"}
        if last_success and last_success > now_dt - timedelta(days=AUTO_INTERVAL_DAYS):
            return {"ran": False, "reason": "fresh"}

        conn.execute(
            """
            INSERT INTO automation_state (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (AUTO_LAST_ATTEMPT_KEY, now_dt.isoformat(), now_dt.isoformat()),
        )

    result = update_threat_feeds(include_remote=True)
    success_remote = sum(
        1
        for x in result["results"]
        if x.get("source") in REMOTE_FEEDS and x.get("status") in {"updated", "unchanged"}
    )

    with db_conn() as conn:
        if success_remote > 0:
            conn.execute(
                """
                INSERT INTO automation_state (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (AUTO_LAST_SUCCESS_KEY, now_dt.isoformat(), now_dt.isoformat()),
            )

    return {"ran": True, "success_remote": success_remote, "result": result}
