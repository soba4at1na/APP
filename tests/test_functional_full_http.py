import json
import os
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request


BASE_URL = os.getenv("APP_BASE_URL", "http://127.0.0.1:8010").rstrip("/")
ADMIN_USERNAME = os.getenv("APP_ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("APP_ADMIN_PASSWORD", "admin123")
EMPLOYEE_USERNAME = os.getenv("APP_EMPLOYEE_USERNAME", "employee")
EMPLOYEE_PASSWORD = os.getenv("APP_EMPLOYEE_PASSWORD", "employee123")


def api_call(
    path: str,
    method: str = "GET",
    token: str | None = None,
    payload: dict | None = None,
    expect_json: bool = True,
) -> tuple[int, object, dict[str, str]]:
    body = None
    headers: dict[str, str] = {}
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(f"{BASE_URL}{path}", data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
            out_headers = {k.lower(): v for k, v in resp.headers.items()}
            if expect_json:
                data = json.loads(raw or "{}")
            else:
                data = raw
            return resp.status, data, out_headers
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8") or "{}"
        out_headers = {k.lower(): v for k, v in exc.headers.items()}
        if expect_json:
            data = json.loads(raw) if raw.startswith("{") else {"detail": raw}
        else:
            data = raw
        return exc.code, data, out_headers


def make_password(base: str, settings: dict) -> str:
    min_len = int(settings.get("password_min_length", 8) or 8)
    need_upper = bool(settings.get("password_require_upper", False))
    need_digit = bool(settings.get("password_require_digit", False))
    chars = list(base)
    if need_upper and not any(c.isupper() for c in chars):
        chars.append("A")
    if need_digit and not any(c.isdigit() for c in chars):
        chars.append("7")
    while len(chars) < min_len:
        chars.append("x")
    return "".join(chars)


class FullFunctionalHttpTests(unittest.TestCase):
    admin_token: str
    employee_token: str
    admin_id: int
    employee_id: int
    qa_user_id: int | None = None
    qa_username: str
    qa_password: str

    @classmethod
    def setUpClass(cls) -> None:
        status, data, _ = api_call("/api/auth/login", method="POST", payload={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD})
        if status != 200:
            raise RuntimeError(f"Не удалось войти админом: {status} {data}")
        cls.admin_token = str(data["session_token"])
        cls.admin_id = int(data["user"]["id"])

        status, data, _ = api_call(
            "/api/auth/login",
            method="POST",
            payload={"username": EMPLOYEE_USERNAME, "password": EMPLOYEE_PASSWORD},
        )
        if status != 200:
            raise RuntimeError(f"Не удалось войти сотрудником: {status} {data}")
        cls.employee_token = str(data["session_token"])
        cls.employee_id = int(data["user"]["id"])

    def test_01_readonly_core_endpoints(self) -> None:
        status, data, _ = api_call("/api/auth/me", token=self.admin_token)
        self.assertEqual(status, 200, data)
        self.assertEqual(data["user"]["username"], ADMIN_USERNAME)

        status, data, _ = api_call("/api/dashboard/stats", token=self.admin_token)
        self.assertEqual(status, 200, data)
        self.assertIn("tasks_open", data)

        status, data, _ = api_call("/api/meta/options", token=self.admin_token)
        self.assertEqual(status, 200, data)
        self.assertIn("org_units", data)
        self.assertGreaterEqual(len(data.get("org_units", [])), 1)

        status, data, _ = api_call("/api/org/structure", token=self.admin_token)
        self.assertEqual(status, 200, data)
        self.assertGreaterEqual(len(data.get("items", [])), 1)
        unit_id = int(data["items"][0]["id"])

        status, data, _ = api_call(f"/api/org/units/{unit_id}", token=self.admin_token)
        self.assertEqual(status, 200, data)
        self.assertIn("unit", data)
        self.assertIn("members", data)

        status, data, _ = api_call(f"/api/org/units/{unit_id}/head-options", token=self.admin_token)
        self.assertEqual(status, 200, data)
        self.assertIn("candidates", data)

        status, data, _ = api_call("/api/wall/posts", token=self.admin_token)
        self.assertEqual(status, 200, data)
        self.assertIn("items", data)

        status, data, _ = api_call("/api/tasks", token=self.admin_token)
        self.assertEqual(status, 200, data)
        self.assertIn("items", data)

        status, data, _ = api_call("/api/reports/overview", token=self.admin_token)
        self.assertEqual(status, 200, data)
        self.assertIn("summary", data)

        status, data, _ = api_call("/api/reports/management?period=week", token=self.admin_token)
        self.assertEqual(status, 200, data)
        self.assertIn("execution_control", data)

        status, export_data, headers = api_call("/api/reports/management/export?period=week", token=self.admin_token)
        self.assertEqual(status, 200)
        self.assertIn("application/json", headers.get("content-type", ""))
        self.assertIn("overview", export_data)

    def test_02_users_meta_profile_security_crud(self) -> None:
        status, settings_resp, _ = api_call("/api/security/settings", token=self.admin_token)
        self.assertEqual(status, 200, settings_resp)
        settings = settings_resp["settings"]

        status, users_resp, _ = api_call("/api/users", token=self.admin_token)
        self.assertEqual(status, 200, users_resp)
        self.assertGreaterEqual(len(users_resp.get("items", [])), 2)

        status, options, _ = api_call("/api/meta/options", token=self.admin_token)
        self.assertEqual(status, 200, options)
        org_units = options.get("org_units", [])
        self.assertGreaterEqual(len(org_units), 1)
        org_unit_id = int(org_units[0]["id"])

        ts = int(time.time())
        type(self).qa_username = f"qa_u_{ts}"
        type(self).qa_password = make_password(f"QaPass{ts}", settings)
        full_name = f"QA Автотест {ts}"

        create_payload = {
            "username": type(self).qa_username,
            "full_name": full_name,
            "password": type(self).qa_password,
            "role": "employee",
            "position": "",
            "department": "",
            "hire_date": "2026-04-01",
            "hire_position": "",
            "org_unit_id": org_unit_id,
        }
        status, data, _ = api_call("/api/users", method="POST", token=self.admin_token, payload=create_payload)
        self.assertEqual(status, 200, data)

        status, users_resp, _ = api_call("/api/users", token=self.admin_token)
        self.assertEqual(status, 200)
        qa_row = next((x for x in users_resp["items"] if x["username"] == type(self).qa_username), None)
        self.assertIsNotNone(qa_row, "Созданный пользователь не найден")
        type(self).qa_user_id = int(qa_row["id"])

        status, data, _ = api_call(
            f"/api/users/{type(self).qa_user_id}",
            method="PATCH",
            token=self.admin_token,
            payload={"full_name": f"{full_name} Обновлен", "force_password_change": False},
        )
        self.assertEqual(status, 200, data)

        status, qa_login, _ = api_call(
            "/api/auth/login",
            method="POST",
            payload={"username": type(self).qa_username, "password": type(self).qa_password},
        )
        self.assertEqual(status, 200, qa_login)
        qa_token = str(qa_login["session_token"])

        status, profile, _ = api_call("/api/profile/me", token=qa_token)
        self.assertEqual(status, 200, profile)
        old_bio = str(profile["profile"].get("bio", ""))

        status, _, _ = api_call(
            "/api/profile/me",
            method="PATCH",
            token=qa_token,
            payload={"full_name": f"{full_name} Самостоятельно", "bio": "Попытка смены ФИО"},
        )
        self.assertEqual(status, 403)

        status, _, _ = api_call(
            "/api/profile/me",
            method="PATCH",
            token=qa_token,
            payload={"full_name": f"{full_name} Обновлен", "bio": "Автотест био"},
        )
        self.assertEqual(status, 200)
        status, profile2, _ = api_call("/api/profile/me", token=qa_token)
        self.assertEqual(status, 200)
        self.assertEqual(profile2["profile"]["bio"], "Автотест био")

        status, _, _ = api_call(
            "/api/profile/me",
            method="PATCH",
            token=qa_token,
            payload={"full_name": f"{full_name} Обновлен", "bio": old_bio},
        )
        self.assertEqual(status, 200)

        status, public_profile, _ = api_call(f"/api/users/{type(self).qa_user_id}/public", token=self.admin_token)
        self.assertEqual(status, 200, public_profile)
        self.assertEqual(int(public_profile["profile"]["id"]), int(type(self).qa_user_id))

        dep_name = f"ТестОтдел{ts}"
        pos_name = f"ТестПозиция{ts}"
        status, _, _ = api_call("/api/meta/departments", method="POST", token=self.admin_token, payload={"name": dep_name})
        self.assertEqual(status, 200)
        status, _, _ = api_call("/api/meta/positions", method="POST", token=self.admin_token, payload={"name": pos_name})
        self.assertEqual(status, 200)
        status, _, _ = api_call("/api/meta/departments", method="DELETE", token=self.admin_token, payload={"name": dep_name})
        self.assertEqual(status, 200)
        status, _, _ = api_call("/api/meta/positions", method="DELETE", token=self.admin_token, payload={"name": pos_name})
        self.assertEqual(status, 200)

    def test_03_wall_documents_friends(self) -> None:
        self.assertIsNotNone(type(self).qa_user_id)
        qa_user_id = int(type(self).qa_user_id or 0)

        status, qa_login, _ = api_call(
            "/api/auth/login",
            method="POST",
            payload={"username": type(self).qa_username, "password": type(self).qa_password},
        )
        self.assertEqual(status, 200, qa_login)
        qa_token = str(qa_login["session_token"])

        title = f"Автотест-пост {int(time.time())}"
        status, data, _ = api_call(
            "/api/wall/posts",
            method="POST",
            token=self.admin_token,
            payload={"title": title, "text": "Текст автотеста", "is_published": True},
        )
        self.assertEqual(status, 200, data)

        status, posts, _ = api_call("/api/wall/posts", token=self.admin_token)
        self.assertEqual(status, 200)
        post = next((x for x in posts["items"] if x.get("title") == title), None)
        self.assertIsNotNone(post, "Пост не найден")
        post_id = int(post["id"])

        status, _, _ = api_call(f"/api/wall/posts/{post_id}/like", method="POST", token=self.employee_token, payload={})
        self.assertEqual(status, 200)
        status, _, _ = api_call(
            f"/api/wall/posts/{post_id}/comments",
            method="POST",
            token=self.employee_token,
            payload={"text": "Комментарий автотеста"},
        )
        self.assertEqual(status, 200)
        status, comments, _ = api_call(f"/api/wall/posts/{post_id}/comments", token=self.admin_token)
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(comments.get("items", [])), 1)

        profile_post_title = f"Профиль-пост {int(time.time())}"
        status, _, _ = api_call(
            "/api/profile/posts",
            method="POST",
            token=qa_token,
            payload={"title": profile_post_title, "text": "Личный пост для модерации", "is_published": True},
        )
        self.assertEqual(status, 200)
        status, profile_posts, _ = api_call(f"/api/users/{qa_user_id}/posts", token=self.admin_token)
        self.assertEqual(status, 200)
        profile_post = next((x for x in profile_posts.get("items", []) if x.get("title") == profile_post_title), None)
        self.assertIsNotNone(profile_post, "Личный пост не найден")
        profile_post_id = int(profile_post["id"])

        status, _, _ = api_call(
            f"/api/wall/posts/{profile_post_id}/moderate",
            method="POST",
            token=self.admin_token,
            payload={"action": "hide", "comment": "Автотест hide"},
        )
        self.assertEqual(status, 200)
        status, _, _ = api_call(
            f"/api/wall/posts/{profile_post_id}/moderate",
            method="POST",
            token=self.admin_token,
            payload={"action": "unhide", "comment": "Автотест unhide"},
        )
        self.assertEqual(status, 200)
        status, _, _ = api_call(f"/api/wall/posts/{profile_post_id}", method="DELETE", token=qa_token)
        self.assertEqual(status, 200)
        status, _, _ = api_call(f"/api/wall/posts/{post_id}", method="DELETE", token=self.admin_token)
        self.assertEqual(status, 200)

        doc_title = f"Документ автотест {int(time.time())}"
        status, _, _ = api_call(
            "/api/documents",
            method="POST",
            token=self.admin_token,
            payload={"title": doc_title, "description": "Проверка", "url": "https://example.com"},
        )
        self.assertEqual(status, 200)
        status, docs, _ = api_call("/api/documents", token=self.admin_token)
        self.assertEqual(status, 200)
        doc = next((x for x in docs.get("items", []) if x.get("title") == doc_title), None)
        self.assertIsNotNone(doc, "Документ не найден")
        status, _, _ = api_call(f"/api/documents/{int(doc['id'])}", method="DELETE", token=self.admin_token)
        self.assertEqual(status, 200)

        status, _, _ = api_call(f"/api/friends/{qa_user_id}", method="POST", token=self.employee_token, payload={})
        self.assertEqual(status, 200)
        status, incoming, _ = api_call("/api/friends/requests/incoming", token=qa_token)
        self.assertEqual(status, 200)
        req = next(
            (x for x in incoming.get("items", []) if int((x.get("user") or {}).get("id", 0)) == self.employee_id),
            None,
        )
        if req is not None:
            req_id = int(req["request_id"])
            status, _, _ = api_call(f"/api/friends/requests/{req_id}/accept", method="POST", token=qa_token, payload={})
            self.assertEqual(status, 200)
        status, friends_qa, _ = api_call("/api/friends", token=qa_token)
        self.assertEqual(status, 200)
        self.assertTrue(any(int(x["id"]) == self.employee_id for x in friends_qa.get("items", [])))
        status, _, _ = api_call(f"/api/friends/{qa_user_id}", method="DELETE", token=self.employee_token)
        self.assertEqual(status, 200)

    def test_04_tasks_templates_reports_security_notifications(self) -> None:
        title = f"Задача автотест {int(time.time())}"
        status, data, _ = api_call(
            "/api/tasks",
            method="POST",
            token=self.admin_token,
            payload={
                "title": title,
                "description": "Проверка полного цикла задачи",
                "assigned_to": self.employee_id,
                "acceptor_user_id": self.admin_id,
                "priority": "medium",
                "estimate_hours": 5,
                "due_date": None,
            },
        )
        self.assertEqual(status, 200, data)

        status, tasks, _ = api_call("/api/tasks", token=self.admin_token)
        self.assertEqual(status, 200)
        row = next((x for x in tasks.get("items", []) if x.get("title") == title), None)
        self.assertIsNotNone(row, "Не найдена созданная задача")
        task_id = int(row["id"])

        status, _, _ = api_call(
            f"/api/tasks/{task_id}",
            method="PATCH",
            token=self.employee_token,
            payload={"status": "in_progress", "executor_comment": "Начал выполнение"},
        )
        self.assertEqual(status, 200)
        status, wl_resp, _ = api_call(
            f"/api/tasks/{task_id}/worklogs",
            method="POST",
            token=self.employee_token,
            payload={
                "hours": 1.5,
                "comment": "Сделал этап 1",
                "artifact_url": "https://example.com/wl",
                "artifact_title": "WL",
            },
        )
        self.assertEqual(status, 200, wl_resp)
        self.assertIn("worklog_id", wl_resp)
        status, wl_list, _ = api_call(f"/api/tasks/{task_id}/worklogs", token=self.admin_token)
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(wl_list.get("items", [])), 1)

        status, _, _ = api_call(
            f"/api/tasks/{task_id}",
            method="PATCH",
            token=self.employee_token,
            payload={
                "status": "pending_review",
                "executor_comment": "Готово к проверке",
                "executor_artifact_url": "https://example.com/final",
                "executor_artifact_title": "Итог",
            },
        )
        self.assertEqual(status, 200)
        status, history, _ = api_call(f"/api/tasks/{task_id}/history", token=self.admin_token)
        self.assertEqual(status, 200)
        events = {x.get("event_type") for x in history.get("items", [])}
        self.assertIn("worklog_added", events)
        self.assertIn("submitted_for_review", events)

        status, _, _ = api_call(
            f"/api/tasks/{task_id}/review",
            method="POST",
            token=self.admin_token,
            payload={"approve": True, "comment": "Ок"},
        )
        self.assertEqual(status, 200)

        goal_title = f"Цель автотест {int(time.time())}"
        status, _, _ = api_call(
            "/api/reports/goals",
            method="POST",
            token=self.admin_token,
            payload={
                "title": goal_title,
                "description": "Проверка",
                "owner_user_id": self.employee_id,
                "target_value": 10,
                "current_value": 2,
                "status": "active",
            },
        )
        self.assertEqual(status, 200)
        status, mgmt, _ = api_call("/api/reports/management?period=week", token=self.admin_token)
        self.assertEqual(status, 200)
        goals = mgmt.get("goals", {}).get("items", [])
        goal = next((g for g in goals if g.get("title") == goal_title), None)
        self.assertIsNotNone(goal, "Цель не найдена")
        goal_id = int(goal["id"])
        status, _, _ = api_call(
            f"/api/reports/goals/{goal_id}/links",
            method="POST",
            token=self.admin_token,
            payload={"task_id": task_id},
        )
        self.assertEqual(status, 200)
        status, _, _ = api_call(
            f"/api/reports/goals/{goal_id}",
            method="PATCH",
            token=self.admin_token,
            payload={"current_value": 4},
        )
        self.assertEqual(status, 200)
        status, _, _ = api_call(
            f"/api/reports/goals/{goal_id}/links/{task_id}",
            method="DELETE",
            token=self.admin_token,
        )
        self.assertEqual(status, 200)
        status, _, _ = api_call(f"/api/reports/goals/{goal_id}", method="DELETE", token=self.admin_token)
        self.assertEqual(status, 200)

        risk_title = f"Риск автотест {int(time.time())}"
        status, _, _ = api_call(
            "/api/reports/risks",
            method="POST",
            token=self.admin_token,
            payload={
                "task_id": task_id,
                "title": risk_title,
                "description": "Проверка риска",
                "probability": 2,
                "impact": 3,
                "owner_user_id": self.employee_id,
                "status": "open",
            },
        )
        self.assertEqual(status, 200)
        status, mgmt2, _ = api_call("/api/reports/management?period=week", token=self.admin_token)
        self.assertEqual(status, 200)
        risks = mgmt2.get("risks", {}).get("items", [])
        risk = next((r for r in risks if r.get("title") == risk_title), None)
        self.assertIsNotNone(risk, "Риск не найден")
        risk_id = int(risk["id"])
        status, _, _ = api_call(
            f"/api/reports/risks/{risk_id}",
            method="PATCH",
            token=self.admin_token,
            payload={"status": "mitigated"},
        )
        self.assertEqual(status, 200)
        status, _, _ = api_call(f"/api/reports/risks/{risk_id}", method="DELETE", token=self.admin_token)
        self.assertEqual(status, 200)

        status, _, _ = api_call(f"/api/tasks/{task_id}", method="DELETE", token=self.admin_token)
        self.assertEqual(status, 200)

        t_title = f"Шаблон автотест {int(time.time())}"
        status, _, _ = api_call(
            "/api/task-templates",
            method="POST",
            token=self.admin_token,
            payload={
                "title": t_title,
                "description": "Шаблон проверки",
                "assigned_to": self.employee_id,
                "priority": "low",
                "schedule_type": "weekly",
                "weekday": 1,
                "due_hour": 11,
                "is_active": True,
            },
        )
        self.assertEqual(status, 200)
        status, tpl_list, _ = api_call("/api/task-templates", token=self.admin_token)
        self.assertEqual(status, 200)
        tpl = next((x for x in tpl_list.get("items", []) if x.get("title") == t_title), None)
        self.assertIsNotNone(tpl, "Шаблон не найден")
        tpl_id = int(tpl["id"])
        status, run_resp, _ = api_call(f"/api/task-templates/{tpl_id}/run", method="POST", token=self.admin_token, payload={})
        self.assertEqual(status, 200, run_resp)
        task_from_tpl = int(run_resp["task_id"])
        status, _, _ = api_call(f"/api/task-templates/{tpl_id}", method="DELETE", token=self.admin_token)
        self.assertEqual(status, 200)
        status, _, _ = api_call(f"/api/tasks/{task_from_tpl}", method="DELETE", token=self.admin_token)
        self.assertEqual(status, 200)

        status, settings_resp, _ = api_call("/api/security/settings", token=self.admin_token)
        self.assertEqual(status, 200)
        current_settings = settings_resp["settings"]
        status, _, _ = api_call("/api/security/settings", method="PATCH", token=self.admin_token, payload=current_settings)
        self.assertEqual(status, 200)
        status, _, _ = api_call("/api/security/attempts", token=self.admin_token)
        self.assertEqual(status, 200)
        status, _, _ = api_call(f"/api/security/attempts/user/{self.employee_id}", method="DELETE", token=self.admin_token)
        self.assertEqual(status, 200)
        status, sessions, _ = api_call("/api/security/sessions", token=self.admin_token)
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(sessions.get("items", [])), 1)
        status, _, _ = api_call("/api/security/incidents", token=self.admin_token)
        self.assertEqual(status, 200)
        status, _, _ = api_call("/api/security/monitor/summary", token=self.admin_token)
        self.assertEqual(status, 200)
        status, feeds, _ = api_call("/api/security/threat-feeds", token=self.admin_token)
        self.assertEqual(status, 200)
        self.assertIn("items", feeds)
        status, _, _ = api_call("/api/security/threat-feeds/preview?source=bdu_fstec&limit=3", token=self.admin_token)
        self.assertEqual(status, 200)
        status, _, _ = api_call("/api/security/integrity/status", token=self.admin_token)
        self.assertEqual(status, 200)
        status, _, _ = api_call("/api/security/integrity/history", token=self.admin_token)
        self.assertEqual(status, 200)
        status, _, _ = api_call("/api/security/audit-report/latest", token=self.admin_token)
        self.assertEqual(status, 200)

        status, notif, _ = api_call("/api/notifications", token=self.admin_token)
        self.assertEqual(status, 200)
        self.assertIn("items", notif)
        ids = [int(x["id"]) for x in notif.get("items", [])[:5]]
        status, _, _ = api_call("/api/notifications/read", method="POST", token=self.admin_token, payload={"ids": ids})
        self.assertEqual(status, 200)

    def test_99_cleanup_disable_autotest_user(self) -> None:
        if type(self).qa_user_id is None:
            self.skipTest("Автотестовый пользователь не создавался")
        status, data, _ = api_call(
            f"/api/users/{int(type(self).qa_user_id)}",
            method="PATCH",
            token=self.admin_token,
            payload={"is_active": False, "force_password_change": False},
        )
        self.assertEqual(status, 200, data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
