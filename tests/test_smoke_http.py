import json
import os
import time
import unittest
import urllib.error
import urllib.request


BASE_URL = os.getenv("APP_BASE_URL", "http://127.0.0.1:8010").rstrip("/")


def api_call(path: str, method: str = "GET", token: str | None = None, payload: dict | None = None) -> tuple[int, dict]:
    body = None
    headers: dict[str, str] = {}
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(f"{BASE_URL}{path}", data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode("utf-8") or "{}"
            return resp.status, json.loads(raw)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8") or "{}"
        data = json.loads(raw) if raw.startswith("{") else {"detail": raw}
        return exc.code, data


class SmokeHttpTests(unittest.TestCase):
    admin_token: str
    employee_token: str
    admin_id: int
    employee_id: int

    @classmethod
    def setUpClass(cls) -> None:
        status, data = api_call("/api/auth/login", method="POST", payload={"username": "admin", "password": "admin123"})
        if status != 200:
            raise RuntimeError(f"Не удалось войти админом: {status} {data}")
        cls.admin_token = data["session_token"]
        cls.admin_id = int(data["user"]["id"])

        status, data = api_call("/api/auth/login", method="POST", payload={"username": "employee", "password": "employee123"})
        if status != 200:
            raise RuntimeError(f"Не удалось войти сотрудником: {status} {data}")
        cls.employee_token = data["session_token"]
        cls.employee_id = int(data["user"]["id"])

    def test_auth_me(self) -> None:
        status, data = api_call("/api/auth/me", token=self.admin_token)
        self.assertEqual(status, 200)
        self.assertEqual(int(data["user"]["id"]), self.admin_id)
        self.assertEqual(data["user"]["username"], "admin")

    def test_meta_contains_org_units(self) -> None:
        status, data = api_call("/api/meta/options", token=self.admin_token)
        self.assertEqual(status, 200)
        self.assertIn("org_units", data)
        self.assertGreaterEqual(len(data["org_units"]), 5)

    def test_org_endpoints(self) -> None:
        status, data = api_call("/api/org/structure", token=self.admin_token)
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(data["items"]), 5)
        first_unit_id = int(data["items"][0]["id"])

        status, unit_data = api_call(f"/api/org/units/{first_unit_id}", token=self.admin_token)
        self.assertEqual(status, 200)
        self.assertIn("unit", unit_data)
        self.assertIn("members", unit_data)
        self.assertIn("children", unit_data)

    def test_public_profile_contains_org(self) -> None:
        status, data = api_call(f"/api/users/{self.employee_id}/public", token=self.admin_token)
        self.assertEqual(status, 200)
        profile = data["profile"]
        self.assertIn("org_unit_id", profile)
        self.assertIn("org_unit_name", profile)

    def test_employee_security_scope(self) -> None:
        status, _ = api_call("/api/security/settings", token=self.employee_token)
        self.assertEqual(status, 403)

        status, data = api_call("/api/security/sessions", token=self.employee_token)
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(data["items"]), 1)
        self.assertTrue(all(int(item["user_id"]) == self.employee_id for item in data["items"]))

    def test_admin_extended_security_endpoints(self) -> None:
        status, monitor = api_call("/api/security/monitor/summary", token=self.admin_token)
        self.assertEqual(status, 200, monitor)
        self.assertIn("summary", monitor)

        status, feeds = api_call("/api/security/threat-feeds", token=self.admin_token)
        self.assertEqual(status, 200, feeds)
        self.assertIn("items", feeds)
        self.assertGreaterEqual(len(feeds["items"]), 1)

        status, integrity = api_call("/api/security/integrity/status", token=self.admin_token)
        self.assertEqual(status, 200, integrity)
        self.assertIn("summary", integrity)
        self.assertIn("items", integrity)

        status, latest = api_call("/api/security/audit-report/latest", token=self.admin_token)
        self.assertEqual(status, 200, latest)
        self.assertIn("item", latest)

        status, preview = api_call("/api/security/threat-feeds/preview?source=bdu_fstec&limit=3", token=self.admin_token)
        self.assertEqual(status, 200, preview)
        self.assertIn("items", preview)

    def test_task_history_access_control(self) -> None:
        status, data = api_call("/api/tasks", token=self.admin_token)
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(data["items"]), 1)
        task_id = int(data["items"][0]["id"])

        status, history = api_call(f"/api/tasks/{task_id}/history", token=self.admin_token)
        self.assertEqual(status, 200)
        self.assertIn("items", history)
        self.assertGreaterEqual(len(history["items"]), 1)

        foreign_task = next((t for t in data["items"] if int(t["assigned_to"]) != self.employee_id), None)
        if foreign_task:
            status, denied = api_call(
                f"/api/tasks/{int(foreign_task['id'])}/history",
                token=self.employee_token,
            )
            self.assertEqual(status, 403, denied)

    def test_task_history_tracks_lifecycle(self) -> None:
        title = f"Автотест жизненного цикла {int(time.time())}"
        create_payload = {
            "title": title,
            "description": "Проверка истории жизненного цикла.",
            "assigned_to": self.employee_id,
            "priority": "medium",
            "due_date": None,
        }
        status, data = api_call("/api/tasks", method="POST", token=self.admin_token, payload=create_payload)
        self.assertEqual(status, 200, data)

        status, tasks = api_call("/api/tasks", token=self.admin_token)
        self.assertEqual(status, 200)
        created = next((t for t in tasks["items"] if t["title"] == title), None)
        self.assertIsNotNone(created, "Созданная задача не найдена в списке")
        task_id = int(created["id"])

        status, _ = api_call(
            f"/api/tasks/{task_id}",
            method="PATCH",
            token=self.employee_token,
            payload={"status": "in_progress", "executor_comment": "Начал работу"},
        )
        self.assertEqual(status, 200)

        status, worklog_created = api_call(
            f"/api/tasks/{task_id}/worklogs",
            method="POST",
            token=self.employee_token,
            payload={
                "hours": 1.0,
                "comment": "Выполнил основной этап",
                "artifact_url": "https://example.com/worklog-proof",
                "artifact_title": "Пруф выполнения",
            },
        )
        self.assertEqual(status, 200, worklog_created)
        self.assertIn("worklog_id", worklog_created)

        status, _ = api_call(
            f"/api/tasks/{task_id}",
            method="PATCH",
            token=self.employee_token,
            payload={
                "status": "pending_review",
                "executor_comment": "Завершено, отправляю на проверку",
                "executor_artifact_title": "Ссылка на результат",
                "executor_artifact_url": "https://example.com/result",
            },
        )
        self.assertEqual(status, 200)

        status, history = api_call(f"/api/tasks/{task_id}/history", token=self.admin_token)
        self.assertEqual(status, 200)
        items = history["items"]
        self.assertGreaterEqual(len(items), 3)
        events = {item["event_type"] for item in items}
        self.assertIn("created", events)
        self.assertIn("worklog_added", events)
        self.assertIn("submitted_for_review", events)
        self.assertTrue(any(item.get("to_status") == "pending_review" for item in items))

        status, _ = api_call(f"/api/tasks/{task_id}", method="DELETE", token=self.admin_token)
        self.assertEqual(status, 200)


if __name__ == "__main__":
    unittest.main()
