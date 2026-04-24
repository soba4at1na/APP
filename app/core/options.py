from fastapi import HTTPException

from app.core.db import db_conn


def _sync_user_departments_with_org_units(conn) -> None:
    # Нормализуем "department" по фактическому org_unit_id, чтобы старые значения
    # не блокировали операции с отделами и не давали рассинхрон в интерфейсе.
    conn.execute(
        """
        UPDATE users
        SET department = COALESCE((SELECT name FROM org_units ou WHERE ou.id = users.org_unit_id), '')
        WHERE COALESCE(department, '') <> COALESCE((SELECT name FROM org_units ou2 WHERE ou2.id = users.org_unit_id), '')
        """
    )


def _sync_departments_with_org_units(conn) -> None:
    # Поддерживаем legacy-таблицу departments синхронной с текущей оргструктурой.
    # Источник истины по отделам/подразделениям: org_units.
    unit_rows = conn.execute("SELECT name FROM org_units").fetchall()
    unit_names = {str(r["name"] or "").strip() for r in unit_rows if str(r["name"] or "").strip()}
    dep_rows = conn.execute("SELECT name FROM departments").fetchall()
    dep_names = {str(r["name"] or "").strip() for r in dep_rows if str(r["name"] or "").strip()}
    missing = sorted(unit_names - dep_names)
    for name in missing:
        conn.execute("INSERT INTO departments (name) VALUES (?)", (name,))
    obsolete = sorted(dep_names - unit_names)
    for name in obsolete:
        used = conn.execute("SELECT COUNT(*) AS cnt FROM users WHERE COALESCE(department, '') = ?", (name,)).fetchone()
        if int(used["cnt"] or 0) == 0:
            conn.execute("DELETE FROM departments WHERE name = ?", (name,))


def list_positions() -> list[str]:
    with db_conn() as conn:
        rows = conn.execute("SELECT name FROM positions ORDER BY name COLLATE NOCASE").fetchall()
    return [r["name"] for r in rows]


def list_departments() -> list[str]:
    with db_conn() as conn:
        _sync_departments_with_org_units(conn)
        _sync_user_departments_with_org_units(conn)
        rows = conn.execute("SELECT name FROM departments ORDER BY name COLLATE NOCASE").fetchall()
    return [r["name"] for r in rows]


def list_org_units() -> list[dict]:
    with db_conn() as conn:
        rows = conn.execute(
            """
            SELECT u.id, u.name, u.parent_id, p.name AS parent_name, u.head_user_id, h.full_name AS head_name
            FROM org_units u
            LEFT JOIN org_units p ON p.id = u.parent_id
            LEFT JOIN users h ON h.id = u.head_user_id
            ORDER BY COALESCE(u.parent_id, 0), u.name COLLATE NOCASE
            """
        ).fetchall()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "parent_id": r["parent_id"],
            "parent_name": r["parent_name"] or "",
            "head_user_id": r["head_user_id"],
            "head_name": r["head_name"] or "",
        }
        for r in rows
    ]


def validate_position_department(position: str, department: str) -> None:
    position = position.strip()
    department = department.strip()
    with db_conn() as conn:
        pos_ok = conn.execute("SELECT 1 FROM positions WHERE name = ?", (position,)).fetchone()
        dep_ok = conn.execute("SELECT 1 FROM departments WHERE name = ?", (department,)).fetchone()
    if not pos_ok:
        raise HTTPException(status_code=400, detail="Некорректная должность")
    if not dep_ok:
        raise HTTPException(status_code=400, detail="Некорректный отдел")


def validate_position(position: str) -> None:
    value = position.strip()
    with db_conn() as conn:
        pos_ok = conn.execute("SELECT 1 FROM positions WHERE name = ?", (value,)).fetchone()
    if not pos_ok:
        raise HTTPException(status_code=400, detail="Некорректная должность")


def validate_org_unit(org_unit_id: int | None) -> None:
    if org_unit_id is None:
        return
    with db_conn() as conn:
        row = conn.execute("SELECT 1 FROM org_units WHERE id = ?", (org_unit_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=400, detail="Некорректное подразделение")


def infer_org_unit_id_by_department(department: str, role: str = "employee") -> int | None:
    dep = (department or "").strip().lower()
    preferred = "Дирекция" if role == "admin" else "ИТ-департамент"
    by_dep = {
        "разработка": "Отдел разработки",
        "аналитика": "Отдел аналитики",
        "поддержка": "Служба поддержки",
        "администрация": "Отдел кадров",
        "информационная безопасность": "Отдел информационной безопасности",
        "ит": "ИТ-департамент",
    }
    target = by_dep.get(dep, preferred)
    with db_conn() as conn:
        row = conn.execute("SELECT id FROM org_units WHERE name = ?", (target,)).fetchone()
        if row:
            return int(row["id"])
        fallback = conn.execute("SELECT id FROM org_units WHERE name = ?", (preferred,)).fetchone()
        if fallback:
            return int(fallback["id"])
    return None


def add_position(name: str) -> None:
    value = name.strip()
    if not value:
        raise HTTPException(status_code=400, detail="Пустое значение должности")
    with db_conn() as conn:
        exists = conn.execute("SELECT 1 FROM positions WHERE name = ?", (value,)).fetchone()
        if exists:
            raise HTTPException(status_code=400, detail="Такая должность уже существует")
        conn.execute("INSERT INTO positions (name) VALUES (?)", (value,))


def add_department(name: str) -> None:
    value = name.strip()
    if not value:
        raise HTTPException(status_code=400, detail="Пустое значение отдела")
    with db_conn() as conn:
        exists = conn.execute("SELECT 1 FROM departments WHERE name = ?", (value,)).fetchone()
        if exists:
            raise HTTPException(status_code=400, detail="Такой отдел уже существует")
        conn.execute("INSERT INTO departments (name) VALUES (?)", (value,))
        # Отдел должен быть доступен в выборе сотрудника, который работает через org_units.
        root = conn.execute("SELECT id FROM org_units WHERE name = 'Дирекция' LIMIT 1").fetchone()
        now_row = conn.execute("SELECT datetime('now') AS ts").fetchone()
        ts = now_row["ts"] if now_row else "1970-01-01T00:00:00"
        existing_unit = conn.execute("SELECT id FROM org_units WHERE name = ? LIMIT 1", (value,)).fetchone()
        if not existing_unit:
            conn.execute(
                """
                INSERT INTO org_units (name, parent_id, head_user_id, created_at, updated_at)
                VALUES (?, ?, NULL, ?, ?)
                """,
                (value, int(root["id"]) if root else None, ts, ts),
            )


def delete_position(name: str) -> None:
    value = name.strip()
    with db_conn() as conn:
        used = conn.execute("SELECT COUNT(*) AS cnt FROM users WHERE position = ?", (value,)).fetchone()["cnt"]
        if used > 0:
            raise HTTPException(status_code=400, detail="Нельзя удалить должность: она назначена пользователям")
        deleted = conn.execute("DELETE FROM positions WHERE name = ?", (value,))
        if deleted.rowcount == 0:
            raise HTTPException(status_code=404, detail="Должность не найдена")


def delete_department(name: str) -> None:
    value = name.strip()
    with db_conn() as conn:
        _sync_user_departments_with_org_units(conn)
        unit = conn.execute("SELECT id FROM org_units WHERE name = ? LIMIT 1", (value,)).fetchone()
        if unit:
            unit_id = int(unit["id"])
            assigned_active = conn.execute(
                "SELECT COUNT(*) AS cnt FROM users WHERE org_unit_id = ? AND is_active = 1",
                (unit_id,),
            ).fetchone()["cnt"]
            if assigned_active > 0:
                raise HTTPException(status_code=400, detail="Нельзя удалить отдел: в подразделении есть пользователи")
            # Неактивные карточки не должны блокировать удаление пустого отдела.
            conn.execute(
                "UPDATE users SET org_unit_id = NULL, department = '' WHERE org_unit_id = ? AND is_active = 0",
                (unit_id,),
            )
            children = conn.execute("SELECT COUNT(*) AS cnt FROM org_units WHERE parent_id = ?", (int(unit["id"]),)).fetchone()["cnt"]
            if children > 0:
                raise HTTPException(status_code=400, detail="Нельзя удалить отдел: есть подчиненные подразделения")
            conn.execute("DELETE FROM org_units WHERE id = ?", (unit_id,))
        deleted = conn.execute("DELETE FROM departments WHERE name = ?", (value,))
        if deleted.rowcount == 0:
            raise HTTPException(status_code=404, detail="Отдел не найден")
