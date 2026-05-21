import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core.crypto import hash_password

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DB_DIR = BASE_DIR / "data"
DB_DIR.mkdir(exist_ok=True)
DB_PATH = DB_DIR / "portal.db"
UPLOADS_DIR = DB_DIR / "uploads"
UPLOADS_DIR.mkdir(exist_ok=True)


SESSION_COOKIE = "session_token"
SESSION_HOURS = 8
FAILED_LIMIT = 6
BLOCK_MINUTES = 15


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def db_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 30000")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA wal_autocheckpoint = 1000")
    conn.execute("PRAGMA temp_store = MEMORY")
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def add_column_if_missing(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    cols = conn.execute(f"PRAGMA table_info({table})").fetchall()
    existing = {row["name"] for row in cols}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db() -> None:
    with db_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                full_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                password_salt TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('employee', 'admin')),
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                token_hash TEXT NOT NULL UNIQUE,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS content (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                is_published INTEGER NOT NULL DEFAULT 1,
                created_by INTEGER,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                action TEXT NOT NULL,
                details TEXT,
                ip_address TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS auth_attempts (
                username TEXT NOT NULL,
                ip_address TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                blocked_until TEXT,
                last_attempt_at TEXT NOT NULL,
                PRIMARY KEY (username, ip_address)
            );

            CREATE TABLE IF NOT EXISTS wall_posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                author_id INTEGER NOT NULL,
                title TEXT NOT NULL DEFAULT '',
                text TEXT NOT NULL,
                is_published INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (author_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS wall_comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id INTEGER NOT NULL,
                author_id INTEGER NOT NULL,
                text TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (post_id) REFERENCES wall_posts(id) ON DELETE CASCADE,
                FOREIGN KEY (author_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS wall_likes (
                post_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (post_id, user_id),
                FOREIGN KEY (post_id) REFERENCES wall_posts(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                assigned_to INTEGER NOT NULL,
                created_by INTEGER NOT NULL,
                acceptor_user_id INTEGER,
                priority TEXT NOT NULL CHECK(priority IN ('low','medium','high')),
                status TEXT NOT NULL CHECK(status IN ('new','in_progress','pending_review','done','archived','rework','overdue')),
                estimate_hours REAL NOT NULL DEFAULT 0,
                spent_hours REAL NOT NULL DEFAULT 0,
                executor_comment TEXT,
                executor_artifact_url TEXT,
                executor_artifact_title TEXT,
                review_comment TEXT,
                reviewed_by INTEGER,
                reviewed_at TEXT,
                due_date TEXT,
                deadline_reminded_at TEXT,
                sla_escalated_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (assigned_to) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (acceptor_user_id) REFERENCES users(id) ON DELETE SET NULL,
                FOREIGN KEY (reviewed_by) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS task_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER NOT NULL,
                event_type TEXT NOT NULL,
                from_status TEXT,
                to_status TEXT,
                changed_by INTEGER,
                comment TEXT,
                metadata TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE,
                FOREIGN KEY (changed_by) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE INDEX IF NOT EXISTS idx_task_history_task_id
            ON task_history(task_id, id DESC);

            CREATE TABLE IF NOT EXISTS task_worklogs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER NOT NULL,
                user_id INTEGER,
                hours_delta REAL NOT NULL,
                comment TEXT NOT NULL DEFAULT '',
                artifact_url TEXT NOT NULL DEFAULT '',
                artifact_title TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL DEFAULT 'manual',
                created_at TEXT NOT NULL,
                FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE INDEX IF NOT EXISTS idx_task_worklogs_task_id
            ON task_worklogs(task_id, id DESC);

            CREATE TABLE IF NOT EXISTS task_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                requester_id INTEGER NOT NULL,
                target_user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                priority TEXT NOT NULL CHECK(priority IN ('low','medium','high')),
                estimate_hours REAL NOT NULL DEFAULT 0,
                due_date TEXT,
                status TEXT NOT NULL CHECK(status IN ('pending','approved','rejected')),
                decision_comment TEXT,
                decided_by INTEGER,
                decided_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (requester_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (target_user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (decided_by) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS task_templates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                assigned_to INTEGER NOT NULL,
                created_by INTEGER NOT NULL,
                priority TEXT NOT NULL CHECK(priority IN ('low','medium','high')),
                schedule_type TEXT NOT NULL CHECK(schedule_type IN ('weekly','monthly')),
                weekday INTEGER,
                day_of_month INTEGER,
                due_hour INTEGER NOT NULL DEFAULT 18,
                is_active INTEGER NOT NULL DEFAULT 1,
                last_period_key TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (assigned_to) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                kind TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                payload TEXT,
                dedupe_key TEXT,
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE UNIQUE INDEX IF NOT EXISTS idx_notifications_dedupe
            ON notifications(user_id, dedupe_key)
            WHERE dedupe_key IS NOT NULL;

            CREATE TABLE IF NOT EXISTS security_incidents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                username TEXT,
                incident_key TEXT UNIQUE,
                incident_type TEXT NOT NULL,
                severity TEXT NOT NULL CHECK(severity IN ('low','medium','high')),
                message TEXT NOT NULL,
                ip_address TEXT,
                metadata TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS weekly_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                period_key TEXT NOT NULL UNIQUE,
                report_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS project_goals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                owner_user_id INTEGER,
                department TEXT,
                target_value INTEGER NOT NULL DEFAULT 0,
                current_value INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','completed','on_hold')),
                period_start TEXT,
                period_end TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (owner_user_id) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS goal_task_links (
                goal_id INTEGER NOT NULL,
                task_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (goal_id, task_id),
                FOREIGN KEY (goal_id) REFERENCES project_goals(id) ON DELETE CASCADE,
                FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_goal_task_links_task
            ON goal_task_links(task_id);

            CREATE TABLE IF NOT EXISTS task_risks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                probability INTEGER NOT NULL CHECK(probability >= 1 AND probability <= 5),
                impact INTEGER NOT NULL CHECK(impact >= 1 AND impact <= 5),
                owner_user_id INTEGER,
                response_deadline TEXT,
                status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','mitigated','accepted','closed')),
                created_by INTEGER,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE,
                FOREIGN KEY (owner_user_id) REFERENCES users(id) ON DELETE SET NULL,
                FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE INDEX IF NOT EXISTS idx_task_risks_status
            ON task_risks(status, updated_at DESC);

            CREATE TABLE IF NOT EXISTS automation_state (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                url TEXT NOT NULL,
                storage_type TEXT NOT NULL DEFAULT 'link',
                file_path TEXT,
                file_name TEXT,
                file_size INTEGER,
                mime_type TEXT,
                uploaded_by INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (uploaded_by) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS security_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS security_config_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_user_id INTEGER,
                changed_keys TEXT NOT NULL,
                before_json TEXT NOT NULL,
                after_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (actor_user_id) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS security_monitor_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                action TEXT NOT NULL,
                resource_type TEXT,
                resource_id TEXT,
                decision TEXT NOT NULL CHECK(decision IN ('allow','warn','deny')),
                severity TEXT NOT NULL CHECK(severity IN ('low','medium','high')),
                reason TEXT,
                details TEXT,
                ip_address TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE INDEX IF NOT EXISTS idx_security_monitor_log_created_at
            ON security_monitor_log(created_at DESC);

            CREATE TABLE IF NOT EXISTS integrity_baseline (
                path TEXT PRIMARY KEY,
                sha256 TEXT NOT NULL,
                is_critical INTEGER NOT NULL DEFAULT 1,
                last_checked_at TEXT,
                last_status TEXT NOT NULL DEFAULT 'unknown' CHECK(last_status IN ('unknown','ok','changed','missing','error')),
                last_hash TEXT,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS integrity_checks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                path TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('ok','changed','missing','error')),
                expected_sha256 TEXT,
                actual_sha256 TEXT,
                details TEXT,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_integrity_checks_created_at
            ON integrity_checks(created_at DESC);

            CREATE TABLE IF NOT EXISTS threat_feeds (
                source TEXT PRIMARY KEY,
                file_path TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                records_count INTEGER NOT NULL DEFAULT 0,
                last_success_at TEXT,
                last_error TEXT,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS security_audit_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                report_type TEXT NOT NULL,
                summary TEXT NOT NULL,
                report_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_security_audit_reports_created_at
            ON security_audit_reports(created_at DESC);

            CREATE TABLE IF NOT EXISTS friendships (
                user_low INTEGER NOT NULL,
                user_high INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (user_low, user_high),
                FOREIGN KEY (user_low) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (user_high) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS friend_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                requester_id INTEGER NOT NULL,
                target_id INTEGER NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('pending', 'accepted', 'rejected', 'canceled')),
                created_at TEXT NOT NULL,
                decided_at TEXT,
                FOREIGN KEY (requester_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (target_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS positions (
                name TEXT PRIMARY KEY
            );

            CREATE TABLE IF NOT EXISTS departments (
                name TEXT PRIMARY KEY
            );

            CREATE TABLE IF NOT EXISTS org_units (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                parent_id INTEGER,
                head_user_id INTEGER,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (parent_id) REFERENCES org_units(id) ON DELETE SET NULL,
                FOREIGN KEY (head_user_id) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE INDEX IF NOT EXISTS idx_users_org_unit_id
            ON users(org_unit_id);
            """
        )

        add_column_if_missing(conn, "wall_posts", "title", "TEXT NOT NULL DEFAULT ''")
        add_column_if_missing(conn, "users", "position", "TEXT DEFAULT ''")
        add_column_if_missing(conn, "users", "department", "TEXT DEFAULT ''")
        add_column_if_missing(conn, "users", "bio", "TEXT DEFAULT ''")
        add_column_if_missing(conn, "users", "hire_date", "TEXT DEFAULT ''")
        add_column_if_missing(conn, "users", "hire_position", "TEXT DEFAULT ''")
        add_column_if_missing(conn, "users", "org_unit_id", "INTEGER")
        add_column_if_missing(conn, "users", "force_password_change", "INTEGER NOT NULL DEFAULT 0")
        add_column_if_missing(conn, "documents", "storage_type", "TEXT NOT NULL DEFAULT 'link'")
        add_column_if_missing(conn, "documents", "file_path", "TEXT")
        add_column_if_missing(conn, "documents", "file_name", "TEXT")
        add_column_if_missing(conn, "documents", "file_size", "INTEGER")
        add_column_if_missing(conn, "documents", "mime_type", "TEXT")
        add_column_if_missing(conn, "tasks", "executor_comment", "TEXT")
        add_column_if_missing(conn, "tasks", "deadline_reminded_at", "TEXT")
        add_column_if_missing(conn, "tasks", "sla_escalated_at", "TEXT")
        add_column_if_missing(conn, "tasks", "acceptor_user_id", "INTEGER")
        add_column_if_missing(conn, "tasks", "estimate_hours", "REAL NOT NULL DEFAULT 0")
        add_column_if_missing(conn, "tasks", "spent_hours", "REAL NOT NULL DEFAULT 0")
        add_column_if_missing(conn, "tasks", "executor_artifact_url", "TEXT")
        add_column_if_missing(conn, "tasks", "executor_artifact_title", "TEXT")
        add_column_if_missing(conn, "sessions", "device_id", "TEXT DEFAULT ''")
        add_column_if_missing(conn, "sessions", "ip_address", "TEXT DEFAULT ''")
        add_column_if_missing(conn, "sessions", "user_agent", "TEXT DEFAULT ''")
        # Legacy cleanup: обнуляем "битые" ссылки users.org_unit_id, если подразделение удалено.
        conn.execute(
            """
            UPDATE users
            SET org_unit_id = NULL
            WHERE org_unit_id IS NOT NULL
              AND NOT EXISTS (SELECT 1 FROM org_units ou WHERE ou.id = users.org_unit_id)
            """
        )
        # Источник истины для текстового department — оргструктура.
        conn.execute(
            """
            UPDATE users
            SET department = COALESCE((SELECT ou.name FROM org_units ou WHERE ou.id = users.org_unit_id), '')
            WHERE COALESCE(department, '') <> COALESCE((SELECT ou2.name FROM org_units ou2 WHERE ou2.id = users.org_unit_id), '')
            """
        )
        # Гарантируем, что справочник должностей содержит все используемые значения.
        conn.execute(
            """
            INSERT OR IGNORE INTO positions (name)
            SELECT DISTINCT TRIM(position)
            FROM users
            WHERE COALESCE(TRIM(position), '') <> ''
            """
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO positions (name)
            SELECT DISTINCT TRIM(hire_position)
            FROM users
            WHERE COALESCE(TRIM(hire_position), '') <> ''
            """
        )
        # Автосинхронизация denormalized-поля users.department по оргструктуре.
        conn.executescript(
            """
            CREATE TRIGGER IF NOT EXISTS trg_users_department_sync_after_insert
            AFTER INSERT ON users
            FOR EACH ROW
            BEGIN
                UPDATE users
                SET department = COALESCE((SELECT name FROM org_units WHERE id = NEW.org_unit_id), '')
                WHERE id = NEW.id;
            END;

            CREATE TRIGGER IF NOT EXISTS trg_users_department_sync_after_org_change
            AFTER UPDATE OF org_unit_id ON users
            FOR EACH ROW
            BEGIN
                UPDATE users
                SET department = COALESCE((SELECT name FROM org_units WHERE id = NEW.org_unit_id), '')
                WHERE id = NEW.id;
            END;

            CREATE TRIGGER IF NOT EXISTS trg_org_units_name_propagate_to_users
            AFTER UPDATE OF name ON org_units
            FOR EACH ROW
            BEGIN
                UPDATE users
                SET department = NEW.name
                WHERE org_unit_id = NEW.id;
            END;

            CREATE TRIGGER IF NOT EXISTS trg_org_units_delete_cleanup_users
            AFTER DELETE ON org_units
            FOR EACH ROW
            BEGIN
                UPDATE users
                SET org_unit_id = NULL,
                    department = ''
                WHERE org_unit_id = OLD.id;
            END;
            """
        )
        conn.execute(
            """
            UPDATE tasks
            SET executor_comment = COALESCE(executor_comment, review_comment, '')
            WHERE status = 'pending_review'
              AND COALESCE(TRIM(executor_comment), '') = ''
              AND COALESCE(TRIM(review_comment), '') <> ''
            """
        )
        conn.execute("UPDATE tasks SET executor_artifact_url = COALESCE(executor_artifact_url, '')")
        conn.execute("UPDATE tasks SET executor_artifact_title = COALESCE(executor_artifact_title, '')")
        conn.execute(
            """
            UPDATE tasks
            SET acceptor_user_id = created_by
            WHERE acceptor_user_id IS NULL
            """
        )
        conn.execute(
            """
            UPDATE tasks
            SET acceptor_user_id = (
                SELECT tr.requester_id
                FROM task_history th
                JOIN task_requests tr
                  ON tr.id = CAST(json_extract(th.metadata, '$.task_request_id') AS INTEGER)
                WHERE th.task_id = tasks.id
                  AND th.event_type = 'created'
                  AND json_extract(th.metadata, '$.source') = 'task_request'
                ORDER BY th.id DESC
                LIMIT 1
            )
            WHERE EXISTS (
                SELECT 1
                FROM task_history th
                WHERE th.task_id = tasks.id
                  AND th.event_type = 'created'
                  AND json_extract(th.metadata, '$.source') = 'task_request'
            )
            """
        )

        position_map = {
            "CISO": "Директор по ИБ",
            "Engineer": "Инженер",
            "System Administrator": "Системный администратор",
            "Default Employee": "Сотрудник",
            "Администратор системы": "Системный администратор",
        }
        department_map = {
            "Security": "Информационная безопасность",
            "IT": "ИТ",
            "ИБ": "Информационная безопасность",
        }
        for src, dst in position_map.items():
            conn.execute("UPDATE users SET position = ? WHERE position = ?", (dst, src))
            conn.execute("UPDATE users SET hire_position = ? WHERE hire_position = ?", (dst, src))
            conn.execute("INSERT OR IGNORE INTO positions (name) VALUES (?)", (dst,))
            conn.execute("DELETE FROM positions WHERE name = ?", (src,))
        for src, dst in department_map.items():
            conn.execute("UPDATE users SET department = ? WHERE department = ?", (dst, src))
            conn.execute("INSERT OR IGNORE INTO departments (name) VALUES (?)", (dst,))
            conn.execute("DELETE FROM departments WHERE name = ?", (src,))

        conn.execute(
            "UPDATE users SET position = CASE WHEN role = 'admin' THEN 'Системный администратор' ELSE 'Инженер' END WHERE COALESCE(TRIM(position), '') = ''"
        )
        conn.execute(
            "UPDATE users SET department = CASE WHEN role = 'admin' THEN 'Информационная безопасность' ELSE 'ИТ' END WHERE COALESCE(TRIM(department), '') = ''"
        )
        conn.execute(
            "UPDATE users SET hire_position = position WHERE COALESCE(TRIM(hire_position), '') = ''"
        )
        conn.execute(
            "UPDATE users SET hire_date = SUBSTR(created_at, 1, 10) WHERE COALESCE(TRIM(hire_date), '') = ''"
        )

        task_sql_row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='tasks'"
        ).fetchone()
        task_sql = (task_sql_row["sql"] or "") if task_sql_row else ""
        if (
            "pending_review" not in task_sql
            or "overdue" not in task_sql
            or "deadline_reminded_at" not in task_sql
            or "sla_escalated_at" not in task_sql
            or "executor_artifact_url" not in task_sql
        ):
            conn.execute("ALTER TABLE tasks RENAME TO tasks_old")
            conn.executescript(
                """
                CREATE TABLE tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    assigned_to INTEGER NOT NULL,
                    created_by INTEGER NOT NULL,
                    acceptor_user_id INTEGER,
                    priority TEXT NOT NULL CHECK(priority IN ('low','medium','high')),
                    status TEXT NOT NULL CHECK(status IN ('new','in_progress','pending_review','done','archived','rework','overdue')),
                    estimate_hours REAL NOT NULL DEFAULT 0,
                    spent_hours REAL NOT NULL DEFAULT 0,
                    executor_comment TEXT,
                    executor_artifact_url TEXT,
                    executor_artifact_title TEXT,
                    review_comment TEXT,
                    reviewed_by INTEGER,
                    reviewed_at TEXT,
                    due_date TEXT,
                    deadline_reminded_at TEXT,
                    sla_escalated_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (assigned_to) REFERENCES users(id) ON DELETE CASCADE,
                    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE CASCADE,
                    FOREIGN KEY (acceptor_user_id) REFERENCES users(id) ON DELETE SET NULL,
                    FOREIGN KEY (reviewed_by) REFERENCES users(id) ON DELETE SET NULL
                );
                """
            )
            old_cols = {r["name"] for r in conn.execute("PRAGMA table_info(tasks_old)").fetchall()}
            status_expr = "CASE WHEN status = 'done' THEN 'archived' ELSE status END" if "status" in old_cols else "'new'"
            deadline_expr = "deadline_reminded_at" if "deadline_reminded_at" in old_cols else "NULL"
            sla_expr = "sla_escalated_at" if "sla_escalated_at" in old_cols else "NULL"
            reviewed_by_expr = "reviewed_by" if "reviewed_by" in old_cols else "NULL"
            reviewed_at_expr = "reviewed_at" if "reviewed_at" in old_cols else "NULL"
            review_comment_expr = "review_comment" if "review_comment" in old_cols else "''"
            executor_comment_expr = "COALESCE(executor_comment, '')" if "executor_comment" in old_cols else "''"
            executor_artifact_url_expr = "COALESCE(executor_artifact_url, '')" if "executor_artifact_url" in old_cols else "''"
            executor_artifact_title_expr = "COALESCE(executor_artifact_title, '')" if "executor_artifact_title" in old_cols else "''"
            estimate_hours_expr = "COALESCE(estimate_hours, 0)" if "estimate_hours" in old_cols else "0"
            spent_hours_expr = "COALESCE(spent_hours, 0)" if "spent_hours" in old_cols else "0"
            acceptor_expr = "COALESCE(acceptor_user_id, created_by)" if "acceptor_user_id" in old_cols else "created_by"
            due_date_expr = "due_date" if "due_date" in old_cols else "NULL"
            created_at_expr = "created_at" if "created_at" in old_cols else f"'{now_utc().isoformat()}'"
            updated_at_expr = "updated_at" if "updated_at" in old_cols else f"'{now_utc().isoformat()}'"
            conn.execute(
                f"""
                INSERT INTO tasks (
                    id,
                    title,
                    description,
                    assigned_to,
                    created_by,
                    acceptor_user_id,
                    priority,
                    status,
                    estimate_hours,
                    spent_hours,
                    executor_comment,
                    executor_artifact_url,
                    executor_artifact_title,
                    review_comment,
                    reviewed_by,
                    reviewed_at,
                    due_date,
                    deadline_reminded_at,
                    sla_escalated_at,
                    created_at,
                    updated_at
                )
                SELECT
                    id,
                    title,
                    description,
                    assigned_to,
                    created_by,
                    {acceptor_expr},
                    priority,
                    {status_expr},
                    {estimate_hours_expr},
                    {spent_hours_expr},
                    {executor_comment_expr},
                    {executor_artifact_url_expr},
                    {executor_artifact_title_expr},
                    {review_comment_expr},
                    {reviewed_by_expr},
                    {reviewed_at_expr},
                    {due_date_expr},
                    {deadline_expr},
                    {sla_expr},
                    {created_at_expr},
                    {updated_at_expr}
                FROM tasks_old
                """
            )
            conn.execute("DROP TABLE tasks_old")

        tr_cols = {r["name"] for r in conn.execute("PRAGMA table_info(task_requests)").fetchall()}
        if "estimate_hours" not in tr_cols:
            conn.execute("ALTER TABLE task_requests ADD COLUMN estimate_hours REAL NOT NULL DEFAULT 0")

        def insert_task_history_seed(
            task_id: int,
            event_type: str,
            *,
            from_status: str | None = None,
            to_status: str | None = None,
            changed_by: int | None = None,
            comment: str = "",
            metadata: dict | None = None,
            created_at: str | None = None,
        ) -> None:
            conn.execute(
                """
                INSERT INTO task_history (
                    task_id, event_type, from_status, to_status, changed_by, comment, metadata, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(task_id),
                    event_type,
                    from_status,
                    to_status,
                    changed_by,
                    comment.strip(),
                    json.dumps(metadata or {}, ensure_ascii=False),
                    created_at or now_utc().isoformat(),
                ),
            )

        existing_history_task_ids = {
            int(r["task_id"])
            for r in conn.execute("SELECT DISTINCT task_id FROM task_history").fetchall()
        }
        task_rows_for_history = conn.execute(
            """
            SELECT
                id, status, assigned_to, created_by, reviewed_by, reviewed_at, review_comment,
                executor_comment, due_date, priority, created_at, updated_at
            FROM tasks
            """
        ).fetchall()
        for row in task_rows_for_history:
            task_id = int(row["id"])
            if task_id in existing_history_task_ids:
                continue

            created_at = row["created_at"] or now_utc().isoformat()
            insert_task_history_seed(
                task_id,
                "created",
                to_status="new",
                changed_by=row["created_by"],
                comment="Задача создана",
                metadata={"priority": row["priority"], "due_date": row["due_date"]},
                created_at=created_at,
            )
            status = row["status"] or "new"
            if status == "new":
                continue

            event_type = "status_changed"
            from_status: str | None = "new"
            actor_id = row["assigned_to"]
            event_comment = ""
            event_time = row["updated_at"] or created_at
            if status == "in_progress":
                event_type = "work_started"
                event_comment = "Исполнитель взял задачу в работу"
            elif status == "pending_review":
                event_type = "submitted_for_review"
                from_status = "in_progress"
                event_comment = (row["executor_comment"] or "").strip()
            elif status == "archived":
                event_type = "approved"
                from_status = "pending_review"
                actor_id = row["reviewed_by"] or row["created_by"]
                event_comment = (row["review_comment"] or "Подтверждено администратором").strip()
                event_time = row["reviewed_at"] or event_time
            elif status == "rework":
                event_type = "returned_for_rework"
                from_status = "pending_review"
                actor_id = row["reviewed_by"] or row["created_by"]
                event_comment = (row["review_comment"] or "Возвращено на доработку").strip()
                event_time = row["reviewed_at"] or event_time
            elif status == "overdue":
                event_type = "sla_escalated"
                from_status = "in_progress"
                actor_id = None
                event_comment = "Автоматическая эскалация SLA"

            insert_task_history_seed(
                task_id,
                event_type,
                from_status=from_status,
                to_status=status,
                changed_by=actor_id,
                comment=event_comment,
                metadata={"backfilled": True},
                created_at=event_time,
            )

        admin = conn.execute("SELECT id FROM users WHERE username = ?", ("admin",)).fetchone()
        if not admin:
            admin_hash, admin_salt = hash_password("admin123")
            employee_hash, employee_salt = hash_password("employee123")
            ts = now_utc().isoformat()
            conn.execute(
                """
                INSERT INTO users (username, full_name, password_hash, password_salt, role, is_active, created_at, updated_at, position, department, bio, hire_date, hire_position)
                VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?)
                """,
                ("admin", "Системный администратор", admin_hash, admin_salt, "admin", ts, ts, "Директор по ИБ", "Информационная безопасность", "Администратор портала", ts[:10], "Директор по ИБ"),
            )
            conn.execute(
                """
                INSERT INTO users (username, full_name, password_hash, password_salt, role, is_active, created_at, updated_at, position, department, bio, hire_date, hire_position)
                VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?)
                """,
                ("employee", "Сотрудник по умолчанию", employee_hash, employee_salt, "employee", ts, ts, "Инженер", "ИТ", "Сотрудник портала", ts[:10], "Инженер"),
            )
        conn.execute(
            """
            UPDATE users
            SET full_name = 'Сотрудник по умолчанию', updated_at = ?
            WHERE username = 'employee' AND full_name LIKE 'Default Employee%'
            """,
            (now_utc().isoformat(),),
        )

        demo_seed_users = [
            ("demo_lead", "Иван Петров", "employee", "Руководитель отдела", "ИТ", "Руководитель ИТ-департамента"),
            ("demo_dev", "Мария Смирнова", "employee", "Старший инженер", "Разработка", "Тимлид разработки"),
            ("demo_analyst", "Алексей Морозов", "employee", "Аналитик", "Аналитика", "Руководитель аналитики"),
            ("demo_support", "Ольга Соколова", "employee", "Руководитель отдела", "Поддержка", "Руководитель службы поддержки"),
            ("demo_hr", "Елена Орлова", "employee", "Руководитель отдела", "Администрация", "Руководитель кадровой службы"),
            ("demo_fin", "Дмитрий Воронов", "employee", "Аналитик", "Администрация", "Финансовый контролер"),
            ("demo_engineer", "Никита Кузнецов", "employee", "Инженер", "Разработка", "Backend инженер"),
            ("demo_junior", "Анна Белова", "employee", "Стажер", "Поддержка", "Младший специалист поддержки"),
        ]
        for username, full_name, role, position, department, bio in demo_seed_users:
            exists = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
            if exists:
                continue
            pwd_hash, pwd_salt = hash_password("employee123")
            ts = now_utc().isoformat()
            conn.execute(
                """
                INSERT INTO users (username, full_name, password_hash, password_salt, role, is_active, created_at, updated_at, position, department, bio, hire_date, hire_position)
                VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?)
                """,
                (username, full_name, pwd_hash, pwd_salt, role, ts, ts, position, department, bio, ts[:10], position),
            )

        if conn.execute("SELECT COUNT(*) AS cnt FROM wall_posts").fetchone()["cnt"] == 0:
            ts = now_utc().isoformat()
            conn.execute(
                "INSERT INTO wall_posts (author_id, text, is_published, created_at, updated_at) VALUES (1, ?, 1, ?, ?)",
                ("Добро пожаловать в корпоративную стену. Здесь публикуются новости, объявления и рабочие апдейты.", ts, ts),
            )

        if conn.execute("SELECT COUNT(*) AS cnt FROM tasks").fetchone()["cnt"] == 0:
            ts = now_utc().isoformat()
            conn.execute(
                """
                INSERT INTO tasks (title, description, assigned_to, created_by, acceptor_user_id, priority, status, due_date, created_at, updated_at)
                VALUES (?, ?, 2, 1, 1, 'medium', 'new', ?, ?, ?)
                """,
                ("Заполнить профиль", "Добавить актуальные данные сотрудника в личном кабинете.", ts, ts, ts),
            )

        if conn.execute("SELECT COUNT(*) AS cnt FROM documents").fetchone()["cnt"] == 0:
            conn.execute(
                """
                INSERT INTO documents (title, description, url, uploaded_by, created_at)
                VALUES (?, ?, ?, 1, ?)
                """,
                ("Политика ИБ", "Базовые правила безопасной работы.", "https://example.org/security-policy", now_utc().isoformat()),
            )

        for name in (
            "Стажер",
            "Инженер",
            "Старший инженер",
            "Аналитик",
            "Разработчик",
            "Тимлид",
            "Руководитель отдела",
            "Системный администратор",
            "Директор по ИБ",
            "Сотрудник",
        ):
            conn.execute("INSERT OR IGNORE INTO positions (name) VALUES (?)", (name,))

        for name in (
            "Информационная безопасность",
            "ИТ",
            "Разработка",
            "Аналитика",
            "Поддержка",
            "Администрация",
        ):
            conn.execute("INSERT OR IGNORE INTO departments (name) VALUES (?)", (name,))

        ts = now_utc().isoformat()
        org_unit_map = [
            ("Дирекция", None),
            ("ИТ-департамент", "Дирекция"),
            ("Отдел разработки", "ИТ-департамент"),
            ("Отдел аналитики", "ИТ-департамент"),
            ("Служба поддержки", "ИТ-департамент"),
            ("Отдел кадров", "Дирекция"),
            ("Финансовый отдел", "Дирекция"),
            ("Отдел информационной безопасности", "Дирекция"),
        ]
        for name, _ in org_unit_map:
            conn.execute(
                "INSERT OR IGNORE INTO org_units (name, parent_id, head_user_id, created_at, updated_at) VALUES (?, NULL, NULL, ?, ?)",
                (name, ts, ts),
            )

        for name, parent_name in org_unit_map:
            if not parent_name:
                continue
            parent = conn.execute("SELECT id FROM org_units WHERE name = ?", (parent_name,)).fetchone()
            if parent:
                conn.execute("UPDATE org_units SET parent_id = ?, updated_at = ? WHERE name = ?", (parent["id"], ts, name))

        # Синхронизация: каждый отдел должен иметь подразделение с тем же названием,
        # чтобы новый отдел появлялся в выпадающем списке org_unit при создании сотрудника.
        dir_unit = conn.execute("SELECT id FROM org_units WHERE name = 'Дирекция'").fetchone()
        dep_rows = conn.execute("SELECT name FROM departments ORDER BY name COLLATE NOCASE").fetchall()
        for dep_row in dep_rows:
            dep_name = str(dep_row["name"] or "").strip()
            if not dep_name:
                continue
            exists_unit = conn.execute("SELECT 1 FROM org_units WHERE name = ? LIMIT 1", (dep_name,)).fetchone()
            if exists_unit:
                continue
            conn.execute(
                "INSERT INTO org_units (name, parent_id, head_user_id, created_at, updated_at) VALUES (?, ?, NULL, ?, ?)",
                (dep_name, int(dir_unit["id"]) if dir_unit else None, ts, ts),
            )

        unit_by_department = {
            "Разработка": "Отдел разработки",
            "Аналитика": "Отдел аналитики",
            "Поддержка": "Служба поддержки",
            "Администрация": "Отдел кадров",
            "Информационная безопасность": "Отдел информационной безопасности",
            "ИТ": "ИТ-департамент",
        }
        for dep, unit_name in unit_by_department.items():
            unit = conn.execute("SELECT id FROM org_units WHERE name = ?", (unit_name,)).fetchone()
            if unit:
                conn.execute(
                    "UPDATE users SET org_unit_id = ? WHERE department = ? AND (org_unit_id IS NULL OR org_unit_id = 0)",
                    (unit["id"], dep),
                )

        dir_unit = conn.execute("SELECT id FROM org_units WHERE name = 'Дирекция'").fetchone()
        if dir_unit:
            conn.execute(
                "UPDATE users SET org_unit_id = ? WHERE (org_unit_id IS NULL OR org_unit_id = 0) AND role = 'admin'",
                (dir_unit["id"],),
            )
            conn.execute(
                "UPDATE users SET org_unit_id = ? WHERE org_unit_id IS NULL OR org_unit_id = 0",
                (dir_unit["id"],),
            )

        admin_user = conn.execute("SELECT id FROM users WHERE username = 'admin'").fetchone()
        employee_user = conn.execute("SELECT id FROM users WHERE username = 'employee'").fetchone()
        lead_user = conn.execute("SELECT id FROM users WHERE username = 'demo_lead'").fetchone()
        dev_user = conn.execute("SELECT id FROM users WHERE username = 'demo_dev'").fetchone()
        engineer_user = conn.execute("SELECT id FROM users WHERE username = 'demo_engineer'").fetchone()
        analyst_user = conn.execute("SELECT id FROM users WHERE username = 'demo_analyst'").fetchone()
        support_user = conn.execute("SELECT id FROM users WHERE username = 'demo_support'").fetchone()
        hr_user = conn.execute("SELECT id FROM users WHERE username = 'demo_hr'").fetchone()
        fin_user = conn.execute("SELECT id FROM users WHERE username = 'demo_fin'").fetchone()
        org_heads_norm = conn.execute(
            "SELECT value FROM automation_state WHERE key = 'org_heads_normalized_v1'"
        ).fetchone()
        if not org_heads_norm:
            used_head_ids: set[int] = set()
            head_plan = [
                ("Дирекция", [admin_user], "Директор по ИБ"),
                ("Отдел информационной безопасности", [employee_user, admin_user], "Руководитель отдела"),
                ("ИТ-департамент", [lead_user, admin_user], "Руководитель отдела"),
                ("Отдел разработки", [dev_user, engineer_user, lead_user], "Руководитель отдела"),
                ("Отдел аналитики", [analyst_user], "Руководитель отдела"),
                ("Служба поддержки", [support_user], "Руководитель отдела"),
                ("Отдел кадров", [hr_user], "Руководитель отдела"),
                ("Финансовый отдел", [fin_user], "Руководитель отдела"),
            ]

            for unit_name, candidates, head_position in head_plan:
                chosen: sqlite3.Row | None = None
                for cand in candidates:
                    if cand and int(cand["id"]) not in used_head_ids:
                        chosen = cand
                        break
                if not chosen:
                    for cand in candidates:
                        if cand:
                            chosen = cand
                            break
                if not chosen:
                    continue
                conn.execute(
                    "UPDATE org_units SET head_user_id = ?, updated_at = ? WHERE name = ?",
                    (chosen["id"], ts, unit_name),
                )
                conn.execute(
                    "UPDATE users SET position = ?, updated_at = ? WHERE id = ?",
                    (head_position, ts, chosen["id"]),
                )
                used_head_ids.add(int(chosen["id"]))

            conn.execute(
                """
                INSERT INTO automation_state (key, value, updated_at)
                VALUES ('org_heads_normalized_v1', '1', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (ts,),
            )

        pos_consistency = conn.execute(
            "SELECT value FROM automation_state WHERE key = 'org_head_positions_consistent_v1'"
        ).fetchone()
        if not pos_consistency:
            # Убираем "Руководитель отдела" у тех, кто не назначен фактическим head подразделения.
            conn.execute(
                """
                UPDATE users
                SET position = 'Сотрудник', updated_at = ?
                WHERE position = 'Руководитель отдела'
                  AND id NOT IN (
                    SELECT DISTINCT head_user_id
                    FROM org_units
                    WHERE head_user_id IS NOT NULL
                  )
                """,
                (ts,),
            )
            conn.execute(
                """
                INSERT INTO automation_state (key, value, updated_at)
                VALUES ('org_head_positions_consistent_v1', '1', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (ts,),
            )

        # --- Реалистичное демо-наполнение: профили, соц-связи, контент, документы, задачи ---
        user_rows = conn.execute(
            "SELECT id, username FROM users WHERE is_active = 1"
        ).fetchall()
        user_ids = {r["username"]: int(r["id"]) for r in user_rows}

        def uid(username: str) -> int | None:
            return user_ids.get(username)

        profile_overrides = {
            "admin": ("Руководит корпоративным порталом, контролирует безопасность и процесс согласования задач.", "Информационная безопасность"),
            "employee": ("Координирует работу с внутренними системами и помогает командам с запросами.", "ИТ"),
            "demo_lead": ("Руководит ИТ-направлением, планирует релизы и координирует команды.", "ИТ"),
            "demo_dev": ("Развивает сервисы портала, отвечает за стабильность и качество кода.", "Разработка"),
            "demo_analyst": ("Собирает требования бизнеса, оформляет постановки и контрольные точки.", "Аналитика"),
            "demo_support": ("Управляет сервис-деском и SLA по обращениям сотрудников.", "Поддержка"),
            "demo_hr": ("Курирует адаптацию сотрудников, кадровый документооборот и обучение.", "Администрация"),
            "demo_fin": ("Формирует сводные финансовые отчеты и бюджетные планы.", "Администрация"),
            "demo_engineer": ("Разрабатывает внутренние интеграции и автоматизирует процессы.", "Разработка"),
            "demo_junior": ("Обрабатывает запросы первой линии и ведет базу знаний.", "Поддержка"),
        }
        for username, (bio, department) in profile_overrides.items():
            conn.execute(
                """
                UPDATE users
                SET bio = ?, department = ?, updated_at = ?
                WHERE username = ?
                """,
                (bio, department, now_utc().isoformat(), username),
            )

        def ensure_friendship(a_username: str, b_username: str) -> None:
            a_id = uid(a_username)
            b_id = uid(b_username)
            if not a_id or not b_id or a_id == b_id:
                return
            low, high = sorted((a_id, b_id))
            conn.execute(
                """
                INSERT OR IGNORE INTO friendships (user_low, user_high, created_at)
                VALUES (?, ?, ?)
                """,
                (low, high, now_utc().isoformat()),
            )

        def ensure_pending_request(requester_username: str, target_username: str) -> None:
            requester_id = uid(requester_username)
            target_id = uid(target_username)
            if not requester_id or not target_id or requester_id == target_id:
                return
            low, high = sorted((requester_id, target_id))
            exists_friend = conn.execute(
                "SELECT 1 FROM friendships WHERE user_low = ? AND user_high = ?",
                (low, high),
            ).fetchone()
            if exists_friend:
                return
            exists_req = conn.execute(
                """
                SELECT 1
                FROM friend_requests
                WHERE requester_id = ? AND target_id = ?
                LIMIT 1
                """,
                (requester_id, target_id),
            ).fetchone()
            if exists_req:
                return
            conn.execute(
                """
                INSERT INTO friend_requests (requester_id, target_id, status, created_at)
                VALUES (?, ?, 'pending', ?)
                """,
                (requester_id, target_id, now_utc().isoformat()),
            )

        for pair in (
            ("employee", "demo_dev"),
            ("employee", "demo_analyst"),
            ("employee", "demo_support"),
            ("demo_lead", "demo_dev"),
            ("demo_lead", "demo_analyst"),
            ("demo_lead", "demo_engineer"),
            ("demo_dev", "demo_engineer"),
            ("demo_support", "demo_junior"),
            ("demo_hr", "demo_fin"),
        ):
            ensure_friendship(*pair)

        for req in (
            ("demo_junior", "employee"),
            ("demo_engineer", "demo_support"),
            ("demo_fin", "admin"),
        ):
            ensure_pending_request(*req)

        now_ts = now_utc()

        def ts_minus(minutes: int) -> str:
            return (now_ts - timedelta(minutes=minutes)).isoformat()

        def ensure_post(author_username: str, title: str, text: str, is_published: int, minutes_ago: int) -> int | None:
            author_id = uid(author_username)
            if not author_id:
                return None
            existing = conn.execute(
                "SELECT id FROM wall_posts WHERE author_id = ? AND title = ?",
                (author_id, title),
            ).fetchone()
            if existing:
                return int(existing["id"])
            created_at = ts_minus(minutes_ago)
            row = conn.execute(
                """
                INSERT INTO wall_posts (author_id, title, text, is_published, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                RETURNING id
                """,
                (author_id, title, text, is_published, created_at, created_at),
            ).fetchone()
            return int(row["id"]) if row else None

        post_ids: dict[str, int] = {}
        posts_seed = [
            (
                "admin",
                "План работ на неделю",
                "Коллеги, до пятницы закрываем приоритетные задачи по релизу портала и обновляем внутреннюю документацию.",
                1,
                430,
            ),
            (
                "admin",
                "Обновление политики ИБ",
                "С 20 апреля вводим обязательную проверку сложности паролей и ежеквартальный пересмотр прав доступа.",
                1,
                320,
            ),
            (
                "admin",
                "Черновик: план на май",
                "Предварительный черновой план с фокусом на автоматизацию отчетности и кадрового модуля.",
                0,
                240,
            ),
            (
                "employee",
                "Закрыт этап интеграции заявок",
                "Синхронизировали заявки между внутренним порталом и сервис-деском, время обработки сократилось примерно на 18%.",
                1,
                200,
            ),
            (
                "demo_dev",
                "Рефакторинг модуля задач",
                "Разбили сервис задач на более читаемые слои, упростили логику проверки и архивирования.",
                1,
                180,
            ),
            (
                "demo_analyst",
                "Согласован новый шаблон отчета",
                "Бизнес подтвердил структуру еженедельного отчета по нагрузке отдела поддержки.",
                1,
                165,
            ),
            (
                "demo_support",
                "Пик обращений закрыт",
                "За сегодня закрыли 34 обращения первой линии, среднее время ответа — 11 минут.",
                1,
                150,
            ),
            (
                "demo_hr",
                "Адаптация новых сотрудников",
                "Подготовили onboarding-чеклист, добавили шаблоны для первичного инструктажа и выдачи доступов.",
                1,
                130,
            ),
        ]
        for author, title, text, published, minutes in posts_seed:
            post_id = ensure_post(author, title, text, published, minutes)
            if post_id:
                post_ids[title] = post_id

        def ensure_comment(post_title: str, author_username: str, text: str, minutes_ago: int) -> None:
            post_id = post_ids.get(post_title)
            author_id = uid(author_username)
            if not post_id or not author_id:
                return
            exists = conn.execute(
                """
                SELECT 1
                FROM wall_comments
                WHERE post_id = ? AND author_id = ? AND text = ?
                LIMIT 1
                """,
                (post_id, author_id, text),
            ).fetchone()
            if exists:
                return
            conn.execute(
                """
                INSERT INTO wall_comments (post_id, author_id, text, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (post_id, author_id, text, ts_minus(minutes_ago)),
            )

        def ensure_like(post_title: str, username: str, minutes_ago: int) -> None:
            post_id = post_ids.get(post_title)
            user_id = uid(username)
            if not post_id or not user_id:
                return
            conn.execute(
                """
                INSERT OR IGNORE INTO wall_likes (post_id, user_id, created_at)
                VALUES (?, ?, ?)
                """,
                (post_id, user_id, ts_minus(minutes_ago)),
            )

        comments_seed = [
            ("План работ на неделю", "demo_lead", "Принял, по задачам разработки до вечера дам статус.", 300),
            ("План работ на неделю", "employee", "По интеграциям готов подключиться после обеда.", 296),
            ("Обновление политики ИБ", "demo_support", "Понял, обновлю инструкцию для первой линии.", 250),
            ("Рефакторинг модуля задач", "demo_engineer", "Отлично, после обеда возьму проверку производительности.", 140),
            ("Закрыт этап интеграции заявок", "demo_analyst", "Хороший результат, добавлю это в отчет руководству.", 120),
            ("Адаптация новых сотрудников", "demo_junior", "Спасибо, чеклист реально ускорил ввод в работу.", 90),
        ]
        for seed in comments_seed:
            ensure_comment(*seed)

        likes_seed = [
            ("План работ на неделю", "employee", 290),
            ("План работ на неделю", "demo_dev", 288),
            ("План работ на неделю", "demo_analyst", 287),
            ("Обновление политики ИБ", "demo_lead", 245),
            ("Обновление политики ИБ", "demo_support", 244),
            ("Закрыт этап интеграции заявок", "demo_dev", 118),
            ("Рефакторинг модуля задач", "employee", 138),
            ("Рефакторинг модуля задач", "demo_lead", 136),
            ("Пик обращений закрыт", "employee", 128),
            ("Адаптация новых сотрудников", "demo_fin", 84),
        ]
        for seed in likes_seed:
            ensure_like(*seed)

        docs_seed = [
            (
                "Регламент обработки инцидентов",
                "Порядок регистрации, эскалации и закрытия ИТ-инцидентов.",
                "https://intra.example.local/docs/incidents",
                "admin",
                220,
            ),
            (
                "Шаблон еженедельного статуса отдела",
                "Форма отчета для руководителей подразделений.",
                "https://intra.example.local/docs/weekly-status",
                "demo_analyst",
                180,
            ),
            (
                "Инструкция по адаптации сотрудника",
                "Пошаговый onboarding для новых сотрудников компании.",
                "https://intra.example.local/docs/onboarding",
                "demo_hr",
                160,
            ),
            (
                "Контакты и SLA службы поддержки",
                "Каналы связи, приоритеты и сроки обработки обращений.",
                "https://intra.example.local/docs/support-sla",
                "demo_support",
                150,
            ),
        ]
        for title, description, url, author_username, minutes_ago in docs_seed:
            exists = conn.execute(
                "SELECT 1 FROM documents WHERE title = ? LIMIT 1",
                (title,),
            ).fetchone()
            author_id = uid(author_username) or uid("admin")
            if exists or not author_id:
                continue
            created_at = ts_minus(minutes_ago)
            conn.execute(
                """
                INSERT INTO documents (title, description, url, storage_type, uploaded_by, created_at)
                VALUES (?, ?, ?, 'link', ?, ?)
                """,
                (title, description, url, author_id, created_at),
            )

        def ensure_task(
            title: str,
            description: str,
            assigned_username: str,
            created_by_username: str,
            priority: str,
            status: str,
            due_in_days: int,
            created_minutes_ago: int,
            review_comment: str = "",
            reviewed_by_username: str | None = None,
            executor_comment: str = "",
        ) -> None:
            assigned_to = uid(assigned_username)
            created_by = uid(created_by_username)
            reviewed_by = uid(reviewed_by_username) if reviewed_by_username else None
            if not assigned_to or not created_by:
                return
            exists = conn.execute(
                "SELECT 1 FROM tasks WHERE title = ? AND assigned_to = ? LIMIT 1",
                (title, assigned_to),
            ).fetchone()
            if exists:
                return
            created_at = ts_minus(created_minutes_ago)
            due_date = (now_ts + timedelta(days=due_in_days)).isoformat()
            reviewed_at = ts_minus(max(created_minutes_ago - 20, 1)) if reviewed_by else None
            conn.execute(
                """
                INSERT INTO tasks (
                    title, description, assigned_to, created_by, acceptor_user_id, priority, status,
                    executor_comment, review_comment, reviewed_by, reviewed_at, due_date, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    title,
                    description,
                    assigned_to,
                    created_by,
                    created_by,
                    priority,
                    status,
                    executor_comment,
                    review_comment,
                    reviewed_by,
                    reviewed_at,
                    due_date,
                    created_at,
                    created_at,
                ),
            )

        tasks_seed = [
            (
                "Подготовить отчет по инцидентам за март",
                "Собрать статистику инцидентов, причины и меры предотвращения для совещания директора.",
                "demo_analyst",
                "admin",
                "high",
                "pending_review",
                2,
                210,
                "Ожидает проверки администратора",
                None,
            ),
            (
                "Обновить базу знаний поддержки",
                "Актуализировать статьи по типовым проблемам входа и восстановления доступа.",
                "demo_support",
                "demo_lead",
                "medium",
                "in_progress",
                4,
                170,
                "",
                None,
            ),
            (
                "Проверить резервное копирование",
                "Провести контрольное восстановление и зафиксировать результат в журнале.",
                "employee",
                "admin",
                "high",
                "new",
                1,
                120,
                "",
                None,
            ),
            (
                "Доработать форму кадрового запроса",
                "Добавить валидацию и подсказки по обязательным полям.",
                "demo_engineer",
                "demo_hr",
                "medium",
                "rework",
                3,
                95,
                "Нужно уточнить текст ошибок и подписи полей",
                "admin",
            ),
            (
                "Подготовить квартальный фин.срез",
                "Собрать данные по затратам подразделений и сформировать сводный файл.",
                "demo_fin",
                "admin",
                "medium",
                "archived",
                -1,
                260,
                "Принято администратором",
                "admin",
            ),
            (
                "Проверить журнал уязвимостей",
                "Провести ревизию критичных уязвимостей, подтвердить статус исправлений и обновить отчет.",
                "employee",
                "admin",
                "high",
                "in_progress",
                0,
                80,
                "Обновил список CVE и подготовил список рисков.",
                None,
            ),
            (
                "Сверить доступы по кадровым изменениям",
                "Проверить, что доступы уволенных сотрудников отозваны, и зафиксировать расхождения.",
                "demo_hr",
                "admin",
                "high",
                "pending_review",
                1,
                72,
                "Сверка выполнена, требуется подтверждение.",
                None,
            ),
            (
                "Подготовить план обучения поддержки",
                "Составить программу обучения первой линии по новым процессам приема заявок.",
                "demo_support",
                "demo_lead",
                "medium",
                "new",
                6,
                66,
                "",
                None,
            ),
            (
                "Уточнить структуру KPI по разработке",
                "Собрать обратную связь от лидов и обновить матрицу KPI на квартал.",
                "demo_dev",
                "demo_analyst",
                "medium",
                "rework",
                2,
                60,
                "Нужно добавить метрики времени восстановления и стабильности релизов.",
                "admin",
            ),
            (
                "Подготовить ежемесячный отчет по бюджету ИТ",
                "Свести фактические и плановые расходы, выделить отклонения и причины.",
                "demo_fin",
                "admin",
                "medium",
                "new",
                10,
                54,
                "",
                None,
            ),
        ]
        for task in tasks_seed:
            ensure_task(*task)

        history_tasks_seeded = conn.execute(
            "SELECT value FROM automation_state WHERE key = 'demo_history_tasks_v1'"
        ).fetchone()
        if not history_tasks_seeded:
            historical_assignees = [
                "employee",
                "demo_engineer",
                "demo_dev",
                "demo_support",
                "demo_analyst",
                "demo_fin",
                "demo_hr",
                "demo_junior",
            ]
            historical_creators = ["admin", "demo_lead", "demo_hr", "demo_analyst"]
            status_cycle = ["archived", "archived", "in_progress", "new", "rework", "pending_review", "overdue"]
            priority_cycle = ["low", "medium", "high", "medium"]

            for week in range(2, 27):
                for idx in range(3):
                    assigned_username = historical_assignees[(week + idx) % len(historical_assignees)]
                    creator_username = historical_creators[(week + idx) % len(historical_creators)]
                    status = status_cycle[(week + idx) % len(status_cycle)]
                    priority = priority_cycle[(week + idx) % len(priority_cycle)]
                    created_minutes_ago = week * 7 * 24 * 60 + idx * 180
                    due_in_days = -(week * 7 - (idx + 2))
                    title = f"Историческая задача W{week:02d}-{idx + 1}"
                    description = (
                        f"Ретро-данные для аналитики: неделя {week}, слот {idx + 1}. "
                        "Используется для сравнения динамики по неделям и месяцам."
                    )

                    review_comment = ""
                    reviewed_by_username: str | None = None
                    executor_comment = ""
                    if status == "archived":
                        review_comment = "Подтверждено проверяющим"
                        reviewed_by_username = "admin"
                        executor_comment = "Работа завершена и передана на проверку."
                    elif status == "rework":
                        review_comment = "Возврат на доработку: требуется уточнение данных."
                        reviewed_by_username = "admin"
                        executor_comment = "Отправлено на проверку, требуется корректировка."
                    elif status == "pending_review":
                        executor_comment = "Исполнено, ожидаю решения проверяющего."
                    elif status == "in_progress":
                        executor_comment = "В процессе выполнения."

                    ensure_task(
                        title,
                        description,
                        assigned_username,
                        creator_username,
                        priority,
                        status,
                        due_in_days,
                        created_minutes_ago,
                        review_comment,
                        reviewed_by_username,
                        executor_comment,
                    )

            conn.execute(
                """
                INSERT INTO automation_state (key, value, updated_at)
                VALUES ('demo_history_tasks_v1', '1', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (now_utc().isoformat(),),
            )

        weekly_reports_seeded = conn.execute(
            "SELECT value FROM automation_state WHERE key = 'demo_weekly_reports_seed_v1'"
        ).fetchone()
        if not weekly_reports_seeded:
            department_names = [
                "ИТ",
                "Разработка",
                "Аналитика",
                "Поддержка",
                "Администрация",
                "Информационная безопасность",
            ]
            for week in range(2, 22):
                ref_dt = now_ts - timedelta(days=7 * week)
                iso = ref_dt.isocalendar()
                period_key = f"{iso.year}-W{iso.week:02d}"
                exists = conn.execute(
                    "SELECT 1 FROM weekly_reports WHERE period_key = ? LIMIT 1",
                    (period_key,),
                ).fetchone()
                if exists:
                    continue
                base = 7 + (week % 5)
                report = {
                    "period": period_key,
                    "generated_at": (ref_dt + timedelta(days=7, hours=9)).isoformat(),
                    "overdue": int(max(1, base - 2 + (week % 3))),
                    "pending_review": int(max(1, base - 3 + ((week + 1) % 4))),
                    "security_incidents_7d": int(week % 3),
                    "active_users_7d": int(8 + (week % 5)),
                    "department_load": [
                        {
                            "department": dep,
                            "open_tasks": int(max(1, base + ((idx * 2 + week) % 6) - 2)),
                        }
                        for idx, dep in enumerate(department_names)
                    ],
                    "department_weekly": [
                        {
                            "department": dep,
                            "created_7d": int(base + ((idx + week) % 4)),
                            "completed_7d": int(max(1, base - 2 + ((idx + week) % 3))),
                            "returned_rework_7d": int((idx + week) % 3),
                            "overdue_open": int(max(0, (base // 2) - 2 + ((idx + week) % 2))),
                        }
                        for idx, dep in enumerate(department_names)
                    ],
                }
                created_at = (ref_dt + timedelta(days=7, hours=9)).isoformat()
                conn.execute(
                    """
                    INSERT INTO weekly_reports (period_key, report_json, created_at)
                    VALUES (?, ?, ?)
                    """,
                    (period_key, json.dumps(report, ensure_ascii=False), created_at),
                )
            conn.execute(
                """
                INSERT INTO automation_state (key, value, updated_at)
                VALUES ('demo_weekly_reports_seed_v1', '1', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (now_utc().isoformat(),),
            )

        history_tasks_seeded_v2 = conn.execute(
            "SELECT value FROM automation_state WHERE key = 'demo_history_tasks_v2'"
        ).fetchone()
        if not history_tasks_seeded_v2:
            historical_assignees = [
                "employee",
                "demo_engineer",
                "demo_dev",
                "demo_support",
                "demo_analyst",
                "demo_fin",
                "demo_hr",
                "demo_junior",
            ]
            historical_creators = ["admin", "demo_lead", "demo_hr", "demo_analyst"]
            status_cycle = ["archived", "archived", "archived", "rework", "pending_review", "in_progress", "new", "overdue"]
            priority_cycle = ["low", "medium", "high", "medium"]

            for week in range(27, 79):
                for idx in range(4):
                    assigned_username = historical_assignees[(week + idx) % len(historical_assignees)]
                    creator_username = historical_creators[(week + idx * 2) % len(historical_creators)]
                    status = status_cycle[(week + idx) % len(status_cycle)]
                    priority = priority_cycle[(week + idx) % len(priority_cycle)]
                    created_minutes_ago = week * 7 * 24 * 60 + idx * 240
                    due_in_days = -(week * 7 - (idx + 2))
                    title = f"Архивная задача W{week:02d}-{idx + 1}"
                    description = (
                        f"Расширенный ретро-набор для сравнения периодов: неделя {week}, слот {idx + 1}. "
                        "Используется в аналитике по нагрузке и динамике выполнения задач."
                    )

                    review_comment = ""
                    reviewed_by_username: str | None = None
                    executor_comment = ""
                    if status == "archived":
                        review_comment = "Работа принята и отправлена в архив."
                        reviewed_by_username = "admin"
                        executor_comment = "Задача выполнена в полном объеме."
                    elif status == "rework":
                        review_comment = "Возврат на доработку после проверки."
                        reviewed_by_username = "admin"
                        executor_comment = "Передано на проверку с комментариями."
                    elif status == "pending_review":
                        executor_comment = "Завершено, ожидается решение проверяющего."
                    elif status == "in_progress":
                        executor_comment = "Выполняется по плану."

                    ensure_task(
                        title,
                        description,
                        assigned_username,
                        creator_username,
                        priority,
                        status,
                        due_in_days,
                        created_minutes_ago,
                        review_comment,
                        reviewed_by_username,
                        executor_comment,
                    )

            conn.execute(
                """
                INSERT INTO automation_state (key, value, updated_at)
                VALUES ('demo_history_tasks_v2', '1', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (now_utc().isoformat(),),
            )

        weekly_reports_seeded_v2 = conn.execute(
            "SELECT value FROM automation_state WHERE key = 'demo_weekly_reports_seed_v2'"
        ).fetchone()
        if not weekly_reports_seeded_v2:
            department_names = [
                "ИТ",
                "Разработка",
                "Аналитика",
                "Поддержка",
                "Администрация",
                "Информационная безопасность",
            ]
            for week in range(22, 79):
                ref_dt = now_ts - timedelta(days=7 * week)
                iso = ref_dt.isocalendar()
                period_key = f"{iso.year}-W{iso.week:02d}"
                exists = conn.execute(
                    "SELECT 1 FROM weekly_reports WHERE period_key = ? LIMIT 1",
                    (period_key,),
                ).fetchone()
                if exists:
                    continue
                base = 6 + ((week * 3) % 8)
                report = {
                    "period": period_key,
                    "generated_at": (ref_dt + timedelta(days=7, hours=9)).isoformat(),
                    "overdue": int(max(1, (base // 2) + (week % 3))),
                    "pending_review": int(max(1, (base // 2) + ((week + 1) % 4))),
                    "security_incidents_7d": int((week + 1) % 4),
                    "active_users_7d": int(7 + ((week * 2) % 7)),
                    "department_load": [
                        {
                            "department": dep,
                            "open_tasks": int(max(1, base + ((idx + week) % 5) - 2)),
                        }
                        for idx, dep in enumerate(department_names)
                    ],
                    "department_weekly": [
                        {
                            "department": dep,
                            "created_7d": int(base + ((idx + week) % 5)),
                            "completed_7d": int(max(1, base - 2 + ((idx + week) % 4))),
                            "returned_rework_7d": int((idx + week) % 3),
                            "overdue_open": int(max(0, (base // 3) + ((idx + week) % 3) - 1)),
                        }
                        for idx, dep in enumerate(department_names)
                    ],
                }
                created_at = (ref_dt + timedelta(days=7, hours=9)).isoformat()
                conn.execute(
                    """
                    INSERT INTO weekly_reports (period_key, report_json, created_at)
                    VALUES (?, ?, ?)
                    """,
                    (period_key, json.dumps(report, ensure_ascii=False), created_at),
                )

            conn.execute(
                """
                INSERT INTO automation_state (key, value, updated_at)
                VALUES ('demo_weekly_reports_seed_v2', '1', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (now_utc().isoformat(),),
            )

        admin_id = uid("admin")
        if admin_id:
            template_seed = [
                (
                    "Еженедельный отчет подразделения",
                    "Подготовить и отправить еженедельный отчет по KPI, рискам и блокерам подразделения.",
                    uid("demo_lead") or admin_id,
                    admin_id,
                    "high",
                    "weekly",
                    4,
                    None,
                    18,
                ),
                (
                    "Проверка бэкапов",
                    "Проверить статус резервного копирования и зафиксировать результат в журнале.",
                    uid("employee") or admin_id,
                    admin_id,
                    "medium",
                    "weekly",
                    0,
                    None,
                    12,
                ),
                (
                    "Ежемесячная сверка документов",
                    "Проверить актуальность корпоративных регламентов и закрыть устаревшие версии.",
                    uid("demo_hr") or admin_id,
                    admin_id,
                    "medium",
                    "monthly",
                    None,
                    1,
                    11,
                ),
            ]
            for title, description, assigned_to, created_by, priority, schedule_type, weekday, day_of_month, due_hour in template_seed:
                exists = conn.execute(
                    "SELECT 1 FROM task_templates WHERE title = ? AND assigned_to = ? LIMIT 1",
                    (title, assigned_to),
                ).fetchone()
                if exists:
                    continue
                created_at = now_utc().isoformat()
                conn.execute(
                    """
                    INSERT INTO task_templates (
                        title, description, assigned_to, created_by, priority,
                        schedule_type, weekday, day_of_month, due_hour, is_active,
                        last_period_key, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, NULL, ?, ?)
                    """,
                    (
                        title,
                        description,
                        assigned_to,
                        created_by,
                        priority,
                        schedule_type,
                        weekday,
                        day_of_month,
                        due_hour,
                        created_at,
                        created_at,
                    ),
                )

        def ensure_task_request(
            requester_username: str,
            target_username: str,
            title: str,
            description: str,
            priority: str,
            status: str,
            minutes_ago: int,
            due_in_days: int,
            decision_comment: str = "",
            decided_by_username: str | None = None,
        ) -> None:
            requester_id = uid(requester_username)
            target_user_id = uid(target_username)
            if not requester_id or not target_user_id or requester_id == target_user_id:
                return
            exists = conn.execute(
                """
                SELECT 1
                FROM task_requests
                WHERE requester_id = ? AND target_user_id = ? AND title = ?
                LIMIT 1
                """,
                (requester_id, target_user_id, title),
            ).fetchone()
            if exists:
                return

            decided_by = uid(decided_by_username) if decided_by_username else None
            created_at = ts_minus(minutes_ago)
            decided_at = ts_minus(max(minutes_ago - 20, 1)) if status in {"approved", "rejected"} and decided_by else None
            due_date = (now_ts + timedelta(days=due_in_days)).isoformat()
            conn.execute(
                """
                INSERT INTO task_requests (
                    requester_id, target_user_id, title, description, priority, due_date,
                    status, decision_comment, decided_by, decided_at, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    requester_id,
                    target_user_id,
                    title,
                    description,
                    priority,
                    due_date,
                    status,
                    decision_comment,
                    decided_by,
                    decided_at,
                    created_at,
                    decided_at or created_at,
                ),
            )

        requests_seed = [
            (
                "demo_lead",
                "demo_engineer",
                "Запрос: тестирование нагрузки API",
                "Провести нагрузочный прогон ключевых API перед релизом и приложить отчет.",
                "high",
                "pending",
                140,
                2,
                "",
                None,
            ),
            (
                "demo_hr",
                "demo_fin",
                "Запрос: сверка кадровых начислений",
                "Проверить корректность начислений по новым сотрудникам за текущий месяц.",
                "medium",
                "approved",
                220,
                4,
                "Подтверждено, задача поставлена",
                "admin",
            ),
            (
                "demo_support",
                "demo_junior",
                "Запрос: обновление FAQ первой линии",
                "Обновить FAQ и добавить новые кейсы входа в систему.",
                "low",
                "rejected",
                200,
                5,
                "Сейчас приоритет на SLA-очередь, вернуться к задаче после релиза.",
                "admin",
            ),
        ]
        for req in requests_seed:
            ensure_task_request(*req)

        # Для согласованных запросов поддерживаем реалистичную связку "запрос -> поставленная задача".
        ensure_task(
            "Сверка кадровых начислений",
            "Проверить корректность начислений по новым сотрудникам за текущий месяц.",
            "demo_fin",
            "admin",
            "medium",
            "in_progress",
            4,
            180,
            "",
            None,
        )

        goals_seeded = conn.execute(
            "SELECT value FROM automation_state WHERE key = 'demo_goals_seed_v1'"
        ).fetchone()
        if not goals_seeded:
            goals_seed = [
                (
                    "Снижение просрочек SLA",
                    "Снизить долю просроченных задач в ИТ и поддержке.",
                    "demo_lead",
                    "ИТ",
                    20,
                    11,
                    "active",
                    (now_ts - timedelta(days=21)).isoformat(),
                    (now_ts + timedelta(days=40)).isoformat(),
                ),
                (
                    "Стабилизация релизного процесса",
                    "Поднять долю задач, закрытых без возврата на доработку.",
                    "demo_dev",
                    "Разработка",
                    15,
                    9,
                    "active",
                    (now_ts - timedelta(days=15)).isoformat(),
                    (now_ts + timedelta(days=45)).isoformat(),
                ),
                (
                    "Кадровые операции без задержек",
                    "Сократить время обработки кадровых задач и согласований.",
                    "demo_hr",
                    "Администрация",
                    12,
                    12,
                    "completed",
                    (now_ts - timedelta(days=60)).isoformat(),
                    (now_ts - timedelta(days=5)).isoformat(),
                ),
            ]
            for title, description, owner_username, department, target_value, current_value, status, period_start, period_end in goals_seed:
                owner_id = uid(owner_username) or uid("admin")
                exists = conn.execute(
                    "SELECT id FROM project_goals WHERE title = ? LIMIT 1",
                    (title,),
                ).fetchone()
                if exists:
                    continue
                ts = now_utc().isoformat()
                conn.execute(
                    """
                    INSERT INTO project_goals (
                        title, description, owner_user_id, department, target_value, current_value, status,
                        period_start, period_end, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        title,
                        description,
                        owner_id,
                        department,
                        int(target_value),
                        int(current_value),
                        status,
                        period_start,
                        period_end,
                        ts,
                        ts,
                    ),
                )

            # Привязываем ключевые задачи к целям.
            goal_rows = conn.execute("SELECT id, title FROM project_goals").fetchall()
            goal_by_title = {str(r["title"]): int(r["id"]) for r in goal_rows}
            link_pairs = [
                ("Снижение просрочек SLA", "Проверить резервное копирование"),
                ("Снижение просрочек SLA", "Проверить журнал уязвимостей"),
                ("Стабилизация релизного процесса", "Уточнить структуру KPI по разработке"),
                ("Стабилизация релизного процесса", "Подготовить план обучения поддержки"),
                ("Кадровые операции без задержек", "Сверка кадровых начислений"),
            ]
            for goal_title, task_title in link_pairs:
                goal_id = goal_by_title.get(goal_title)
                task = conn.execute("SELECT id FROM tasks WHERE title = ? LIMIT 1", (task_title,)).fetchone()
                if not goal_id or not task:
                    continue
                conn.execute(
                    """
                    INSERT OR IGNORE INTO goal_task_links (goal_id, task_id, created_at)
                    VALUES (?, ?, ?)
                    """,
                    (goal_id, int(task["id"]), now_utc().isoformat()),
                )

            conn.execute(
                """
                INSERT INTO automation_state (key, value, updated_at)
                VALUES ('demo_goals_seed_v1', '1', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (now_utc().isoformat(),),
            )

        risks_seeded = conn.execute(
            "SELECT value FROM automation_state WHERE key = 'demo_task_risks_seed_v1'"
        ).fetchone()
        if not risks_seeded:
            risk_seed = [
                (
                    "Проверить журнал уязвимостей",
                    "Риск срыва срока из-за неполных данных по CVE",
                    "Требуется сверка статуса уязвимостей с инфраструктурой.",
                    4,
                    5,
                    "employee",
                    (now_ts + timedelta(days=2)).isoformat(),
                    "open",
                ),
                (
                    "Сверка кадровых начислений",
                    "Риск повторной доработки отчета",
                    "Возможны расхождения при неполных данных от смежных подразделений.",
                    3,
                    4,
                    "demo_fin",
                    (now_ts + timedelta(days=4)).isoformat(),
                    "mitigated",
                ),
                (
                    "Подготовить квартальный фин.срез",
                    "Риск задержки из-за ручной консолидации",
                    "Высокая трудоемкость ручной проверки может сместить дедлайн.",
                    3,
                    5,
                    "demo_hr",
                    (now_ts + timedelta(days=1)).isoformat(),
                    "open",
                ),
            ]
            for task_title, title, description, probability, impact, owner_username, deadline, status in risk_seed:
                task = conn.execute("SELECT id FROM tasks WHERE title = ? LIMIT 1", (task_title,)).fetchone()
                owner_id = uid(owner_username) or uid("admin")
                if not task or not owner_id:
                    continue
                exists = conn.execute(
                    "SELECT 1 FROM task_risks WHERE task_id = ? AND title = ? LIMIT 1",
                    (int(task["id"]), title),
                ).fetchone()
                if exists:
                    continue
                ts = now_utc().isoformat()
                conn.execute(
                    """
                    INSERT INTO task_risks (
                        task_id, title, description, probability, impact, owner_user_id, response_deadline, status,
                        created_by, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        int(task["id"]),
                        title,
                        description,
                        int(probability),
                        int(impact),
                        owner_id,
                        deadline,
                        status,
                        uid("admin") or owner_id,
                        ts,
                        ts,
                    ),
                )

            conn.execute(
                """
                INSERT INTO automation_state (key, value, updated_at)
                VALUES ('demo_task_risks_seed_v1', '1', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (now_utc().isoformat(),),
            )

        demo_activity_seeded = conn.execute(
            "SELECT value FROM automation_state WHERE key = 'demo_activity_seed_v2'"
        ).fetchone()
        if not demo_activity_seeded:
            notification_rows = [
                (
                    uid("admin"),
                    "task_deadline_reminder",
                    "Напоминание по сроку задачи",
                    "Через 1 час дедлайн по задаче «Проверить журнал уязвимостей».",
                    {"task_hint": "Проверить журнал уязвимостей"},
                    0,
                    ts_minus(55),
                ),
                (
                    uid("admin"),
                    "task_request",
                    "Новый запрос на задачу",
                    "Поступил запрос от руководителя подразделения на постановку задачи сотруднику.",
                    {"kind": "task_request"},
                    0,
                    ts_minus(48),
                ),
                (
                    uid("demo_fin"),
                    "task_assigned",
                    "Новая задача",
                    "Вам назначена задача «Сверка кадровых начислений».",
                    {"kind": "task_assigned"},
                    0,
                    ts_minus(44),
                ),
                (
                    uid("employee"),
                    "weekly_report_reminder",
                    "Еженедельный отчет",
                    "Напоминание: отправьте еженедельный отчет до конца рабочего дня.",
                    {"period": now_ts.isocalendar().week},
                    1,
                    ts_minus(36),
                ),
                (
                    uid("demo_support"),
                    "friend_request",
                    "Новая заявка в друзья",
                    "Проверьте входящие заявки в разделе «Друзья».",
                    {"kind": "friend_request"},
                    0,
                    ts_minus(28),
                ),
            ]
            for user_id, kind, title, message, payload, is_read, created_at in notification_rows:
                if not user_id:
                    continue
                conn.execute(
                    """
                    INSERT INTO notifications (user_id, kind, title, message, payload, dedupe_key, is_read, created_at)
                    VALUES (?, ?, ?, ?, ?, NULL, ?, ?)
                    """,
                    (
                        user_id,
                        kind,
                        title,
                        message,
                        json.dumps(payload or {}, ensure_ascii=False),
                        int(is_read),
                        created_at,
                    ),
                )

            actors = [uid("admin"), uid("employee"), uid("demo_lead"), uid("demo_dev"), uid("demo_support")]
            actions = [
                "LOGIN_SUCCESS",
                "TASK_UPDATED",
                "WALL_POST_CREATED",
                "WALL_COMMENT_CREATED",
                "DOCUMENT_CREATED",
                "TASK_REQUEST_CREATED",
                "PASSWORD_CHANGED",
                "PROFILE_UPDATED",
            ]
            for idx in range(1, 41):
                actor = actors[idx % len(actors)]
                if not actor:
                    continue
                action = actions[idx % len(actions)]
                conn.execute(
                    """
                    INSERT INTO audit_logs (user_id, action, details, ip_address, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        actor,
                        action,
                        json.dumps({"seed": True, "seq": idx, "message": "Демо-активность"}, ensure_ascii=False),
                        f"10.10.0.{(idx % 30) + 10}",
                        ts_minus(600 - idx * 7),
                    ),
                )

            conn.execute(
                """
                INSERT INTO automation_state (key, value, updated_at)
                VALUES ('demo_activity_seed_v2', '1', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (now_utc().isoformat(),),
            )

        demo_activity_history_seeded = conn.execute(
            "SELECT value FROM automation_state WHERE key = 'demo_activity_history_v1'"
        ).fetchone()
        if not demo_activity_history_seeded:
            actors = [uid("admin"), uid("employee"), uid("demo_lead"), uid("demo_dev"), uid("demo_support"), uid("demo_hr")]
            actions = [
                "LOGIN_SUCCESS",
                "TASK_UPDATED",
                "WALL_POST_CREATED",
                "WALL_COMMENT_CREATED",
                "DOCUMENT_CREATED",
                "TASK_REQUEST_CREATED",
                "PASSWORD_CHANGED",
                "PROFILE_UPDATED",
                "TASK_APPROVED",
                "TASK_REWORK_REQUESTED",
            ]
            for idx in range(1, 181):
                actor = actors[idx % len(actors)]
                if not actor:
                    continue
                action = actions[idx % len(actions)]
                conn.execute(
                    """
                    INSERT INTO audit_logs (user_id, action, details, ip_address, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        actor,
                        action,
                        json.dumps({"seed": True, "kind": "history", "seq": idx}, ensure_ascii=False),
                        f"10.20.{idx % 11}.{(idx % 200) + 10}",
                        ts_minus(24 * 60 * (idx * 2)),
                    ),
                )

            incident_types = ["failed_logins_spike", "new_ip_detected", "login_out_of_hours", "bruteforce_suspected"]
            severities = ["low", "medium", "high"]
            for idx in range(1, 41):
                user_id = actors[idx % len(actors)]
                username = conn.execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone() if user_id else None
                conn.execute(
                    """
                    INSERT OR IGNORE INTO security_incidents (
                        user_id, username, incident_key, incident_type, severity, message, ip_address, metadata, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_id,
                        username["username"] if username else None,
                        f"seed_incident_history_{idx}",
                        incident_types[idx % len(incident_types)],
                        severities[idx % len(severities)],
                        "Историческая запись для анализа динамики безопасности.",
                        f"172.16.{idx % 16}.{(idx % 220) + 5}",
                        json.dumps({"seed": True, "batch": "history_v1"}, ensure_ascii=False),
                        ts_minus(24 * 60 * (idx * 3)),
                    ),
                )

            conn.execute(
                """
                INSERT INTO automation_state (key, value, updated_at)
                VALUES ('demo_activity_history_v1', '1', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (now_utc().isoformat(),),
            )

        # После полного сидирования гарантируем историю жизненного цикла по каждой задаче.
        task_rows_for_history = conn.execute(
            """
            SELECT
                id, status, assigned_to, created_by, reviewed_by, reviewed_at, review_comment,
                executor_comment, due_date, priority, created_at, updated_at
            FROM tasks
            """
        ).fetchall()
        for row in task_rows_for_history:
            task_id = int(row["id"])
            has_history = conn.execute(
                "SELECT 1 FROM task_history WHERE task_id = ? LIMIT 1",
                (task_id,),
            ).fetchone()
            if has_history:
                continue

            created_at = row["created_at"] or now_utc().isoformat()
            insert_task_history_seed(
                task_id,
                "created",
                to_status="new",
                changed_by=row["created_by"],
                comment="Задача создана",
                metadata={"priority": row["priority"], "due_date": row["due_date"]},
                created_at=created_at,
            )
            status = row["status"] or "new"
            if status == "new":
                continue

            event_type = "status_changed"
            from_status: str | None = "new"
            actor_id = row["assigned_to"]
            event_comment = ""
            event_time = row["updated_at"] or created_at
            if status == "in_progress":
                event_type = "work_started"
                event_comment = "Исполнитель взял задачу в работу"
            elif status == "pending_review":
                event_type = "submitted_for_review"
                from_status = "in_progress"
                event_comment = (row["executor_comment"] or "").strip()
            elif status == "archived":
                event_type = "approved"
                from_status = "pending_review"
                actor_id = row["reviewed_by"] or row["created_by"]
                event_comment = (row["review_comment"] or "Подтверждено администратором").strip()
                event_time = row["reviewed_at"] or event_time
            elif status == "rework":
                event_type = "returned_for_rework"
                from_status = "pending_review"
                actor_id = row["reviewed_by"] or row["created_by"]
                event_comment = (row["review_comment"] or "Возвращено на доработку").strip()
                event_time = row["reviewed_at"] or event_time
            elif status == "overdue":
                event_type = "sla_escalated"
                from_status = "in_progress"
                actor_id = None
                event_comment = "Автоматическая эскалация SLA"

            insert_task_history_seed(
                task_id,
                event_type,
                from_status=from_status,
                to_status=status,
                changed_by=actor_id,
                comment=event_comment,
                metadata={"backfilled": True},
                created_at=event_time,
            )
