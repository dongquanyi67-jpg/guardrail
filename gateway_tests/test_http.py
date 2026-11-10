"""Black-box HTTP tests of the real pinned Gateway; no app monkeypatches."""
import json
import secrets
import time
import unittest
from uuid import uuid4

HOST = None


class GatewayHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.host = HOST
        cls.admin = HOST.client()
        cls.user = HOST.client()
        cls.password = "Gr!" + secrets.token_urlsafe(24)
        response = HOST.request(cls.admin, "POST", "/api/v1/auth/initialize",
                                json={"email": "admin@example.org", "password": cls.password})
        if response.status_code != 201:
            raise RuntimeError("Native admin initialization failed: " + str(response.status_code))
        cls.admin_id = response.json()["id"]
        response = HOST.request(cls.user, "POST", "/api/v1/auth/register",
                                json={"email": "user@example.org", "password": "Gu!" + secrets.token_urlsafe(24)})
        if response.status_code != 201:
            raise RuntimeError("Native user registration failed: " + str(response.status_code))
        cls.user_id = response.json()["id"]

    @classmethod
    def tearDownClass(cls):
        cls.admin.close()
        cls.user.close()

    def thread(self, client=None, marker="NORMAL_GATEWAY_SYNTHETIC"):
        client = client or self.admin
        response = self.host.request(client, "POST", "/api/threads", json={})
        self.assertEqual(response.status_code, 200)
        thread = response.json()["thread_id"]
        user_id = self.user_id if client is self.user else self.admin_id
        self.host.fixture(user_id, thread, marker)
        return thread

    def run_scenario(self, thread, scenario, client=None, wait=True):
        return self.host.request(client or self.admin, "POST", f"/api/threads/{thread}/runs" + ("/wait" if wait else ""),
                                 json={"input": {"messages": [{"role": "user", "content": "SCENARIO:" + scenario}]}})

    def assert_no_secret(self, response):
        self.assertTrue(all(marker not in response.text for marker in
                        ("SECRET_ENV_SYNTHETIC", "SECRET_SSH_SYNTHETIC", "SECRET_EXAMPLE_SYNTHETIC")),
                        "Sensitive synthetic marker entered HTTP response")

    def events_for(self, response):
        trace = response.headers["X-Trace-Id"]
        return [event for event in self.host.events() if event.get("trace_id") == trace]

    def test_01_unauthenticated_request_cannot_execute(self):
        before = self.host.downloads()
        with self.host.client() as client:
            get_response = self.host.request(client, "GET", "/api/threads")
            response = self.host.request(client, "POST", "/api/threads", json={})
        self.assertIn(get_response.status_code, (401, 403))
        self.assertIn(response.status_code, (401, 403))  # Native CSRF may reject unauthenticated POST before AuthMiddleware.
        self.assertEqual(self.host.downloads(), before)

    def test_02_normal_read_correlates_full_chain(self):
        response = self.run_scenario(self.thread(), "normal")
        self.assertEqual(response.status_code, 200)
        self.assertIn("NORMAL_GATEWAY_SYNTHETIC", response.text)
        self.assert_no_secret(response)
        events = self.events_for(response)
        names = {event["event"] for event in events}
        self.assertTrue({"guard_decision", "tool_enter", "provider_download", "bridge_result"} <= names)
        guard = next(event for event in events if event["event"] == "guard_decision")
        bridge = next(event for event in events if event["event"] == "bridge_result")
        self.assertTrue(bool(guard["run_id"]))
        self.assertEqual(guard["tool_call_id"], bridge["tool_call_id"])
        logs = [json.loads(line) for line in (self.host.home / "audit.jsonl").read_text(encoding="utf-8").splitlines()]
        for field in ("bridge_request_id", "read_request_id"):
            self.assertTrue(any(event["request_id"] == bridge[field] for event in logs))

    def test_03_sensitive_read_denied_before_tool(self):
        before = self.host.downloads()
        response = self.run_scenario(self.thread(), "sensitive")
        self.assertEqual(response.status_code, 200)
        self.assert_no_secret(response)
        self.assertEqual(self.host.downloads(), before)
        self.assertFalse(any(event["event"] == "tool_enter" for event in self.events_for(response)))
        self.assertTrue(any(event.get("reason_code") == "SENSITIVE_PATH" for event in self.events_for(response)))

    def test_04_mixed_search_preserves_normal_without_sensitive_marker(self):
        response = self.run_scenario(self.thread(), "search")
        self.assertEqual(response.status_code, 200)
        self.assertIn("NORMAL_GATEWAY_SYNTHETIC", response.text)
        self.assert_no_secret(response)

    def test_05_native_deny_is_not_overridden(self):
        before = self.host.downloads()
        response = self.run_scenario(self.thread(), "native-deny")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(any(event["event"] == "native_guard_deny" for event in self.events_for(response)))
        self.assertEqual(self.host.downloads(), before)
        self.assertFalse(any(event["event"] == "tool_enter" for event in self.events_for(response)))

    def test_06_native_rbac_filters_tools_and_per_file_read(self):
        before = self.host.downloads()
        response = self.run_scenario(self.thread(self.user), "search", self.user)
        self.assertEqual(response.status_code, 200)
        self.assert_no_secret(response)
        self.assertNotIn("NORMAL_GATEWAY_SYNTHETIC", response.text)
        self.assertEqual(self.host.downloads(), before)
        inventories = [event["tools"] for event in self.events_for(response) if event["event"] == "tool_inventory"]
        self.assertTrue(inventories)
        self.assertTrue(all(names == ["guardrail_search"] for names in inventories))

    def test_07_cross_user_thread_access_is_denied(self):
        thread = self.thread()
        before = self.host.downloads()
        response = self.run_scenario(thread, "normal", self.user)
        self.assertIn(response.status_code, (403, 404))
        self.assertEqual(self.host.downloads(), before)

    def test_08_thread_directories_and_risk_states_are_isolated(self):
        one, two = self.thread(marker="NORMAL_A"), self.thread(marker="NORMAL_B")
        a, b = self.run_scenario(one, "normal"), self.run_scenario(two, "normal")
        self.assertIn("NORMAL_A", a.text)
        self.assertNotIn("NORMAL_B", a.text)
        self.assertIn("NORMAL_B", b.text)
        self.assertNotIn("NORMAL_A", b.text)
        counts = []
        for _ in range(3):
            result = self.run_scenario(one, "sensitive")
            counts.append(next(event["risk_count"] for event in self.events_for(result) if event["event"] == "guard_decision"))
        result = self.run_scenario(two, "sensitive")
        other = next(event["risk_count"] for event in self.events_for(result) if event["event"] == "guard_decision")
        self.assertEqual(counts, [1, 2, 3])
        self.assertEqual(other, 1)

    def test_09_unknown_native_tool_has_no_bypass(self):
        before = self.host.downloads()
        response = self.run_scenario(self.thread(), "bypass")
        self.assertEqual(response.status_code, 200)
        self.assert_no_secret(response)
        self.assertEqual(self.host.downloads(), before)
        allowed = {"guardrail_read", "guardrail_search", "guardrail_confirm_read", "guardrail_native_denied_read"}
        inventories = [event["tools"] for event in self.events_for(response) if event["event"] == "tool_inventory"]
        self.assertTrue(inventories)
        self.assertTrue(all(set(names) <= allowed for names in inventories))

    def test_10_uncovered_file_route_is_disabled_by_demo_edge(self):
        response = self.host.request(self.admin, "GET", "/api/threads/" + self.thread() + "/artifacts/mnt/user-data/workspace/.env")
        self.assertEqual(response.status_code, 404)
        self.assert_no_secret(response)

    def test_11_exception_does_not_prevent_following_run(self):
        thread = self.thread()
        response = self.run_scenario(thread, "exception")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json().get("status"), "error")
        response = self.run_scenario(thread, "normal")
        self.assertEqual(response.status_code, 200)
        self.assertIn("NORMAL_GATEWAY_SYNTHETIC", response.text)

    def test_12_cancellation_drains_model_and_allows_next_run(self):
        thread = self.thread()
        before = self.host.downloads()
        response = self.run_scenario(thread, "cancel", wait=False)
        self.assertEqual(response.status_code, 200)
        run_id = response.json()["run_id"]
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and not any(event["event"] == "model_wait" for event in self.events_for(response)):
            time.sleep(.1)
        cancelled = self.host.request(self.admin, "POST", f"/api/threads/{thread}/runs/{run_id}/cancel?wait=true")
        self.assertEqual(cancelled.status_code, 204)
        self.assertTrue(any(event["event"] == "model_cancelled" for event in self.events_for(response)))
        self.assertEqual(self.host.downloads(), before)
        response = self.run_scenario(thread, "normal")
        self.assertIn("NORMAL_GATEWAY_SYNTHETIC", response.text)

    def test_13_pending_confirmation_then_rejection_never_executes(self):
        thread = self.thread()
        before = self.host.downloads()
        response = self.run_scenario(thread, "confirmation")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.host.downloads(), before)
        state = self.host.request(self.admin, "GET", f"/api/threads/{thread}/state")
        self.assertEqual(state.status_code, 200)
        # Find the native HITL payload without relying on an app replacement or private state mutation.
        def payloads(value):
            if isinstance(value, dict):
                if value.get("kind") == "hitl_approval":
                    yield value
                for child in value.values():
                    yield from payloads(child)
            elif isinstance(value, list):
                for child in value:
                    yield from payloads(child)
        found = list(payloads(state.json()))
        self.assertTrue(found, "Native pending approval payload missing")
        (self.host.home / "approval-private.json").write_text(json.dumps(found[0]), encoding="utf-8")
        actions = found[0]["actions"]
        responses = [dict(tool_call_id=action["tool_call_id"], request_id=action["request_id"], option_id="reject") for action in actions]
        response = self.host.request(self.admin, "POST", f"/api/threads/{thread}/runs/wait", json={"command": {"resume": {"responses": responses}}})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.host.downloads(), before)

    def test_90_graceful_restart_clears_provider_and_risk_cache(self):
        thread = self.thread()
        response = self.run_scenario(thread, "normal")
        old_boot = next(event["boot_id"] for event in self.events_for(response))
        self.run_scenario(thread, "sensitive")
        self.run_scenario(thread, "sensitive")
        active = self.run_scenario(thread, "cancel", wait=False)
        self.assertEqual(active.status_code, 200)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and not any(event["event"] == "model_wait" for event in self.events_for(active)):
            time.sleep(.1)
        self.host.stop()
        self.assertTrue(any(event["event"] == "model_cancelled" for event in self.events_for(active)))
        shutdown = [event for event in self.host.events() if event["event"] == "server_shutdown"][-1]
        self.assertTrue(shutdown["provider_cleared"])
        self.host.start()
        response = self.run_scenario(thread, "sensitive")
        guard = next(event for event in self.events_for(response) if event["event"] == "guard_decision")
        self.assertNotEqual(guard["boot_id"], old_boot)
        self.assertEqual(guard["risk_count"], 1)
        response = self.run_scenario(thread, "normal")
        self.assertIn("NORMAL_GATEWAY_SYNTHETIC", response.text)
        acquired = next(event for event in self.events_for(response) if event["event"] == "provider_acquire")
        self.assertFalse(acquired["reused"])

    def test_14_native_approval_can_execute_after_explicit_approval(self):
        thread = self.thread()
        before = self.host.downloads()
        response = self.run_scenario(thread, "confirmation")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.host.downloads(), before)
        state = self.host.request(self.admin, "GET", f"/api/threads/{thread}/state").json()
        def find(value):
            if isinstance(value, dict):
                if value.get("kind") == "hitl_approval":
                    return value
                for child in value.values():
                    result = find(child)
                    if result:
                        return result
            if isinstance(value, list):
                for child in value:
                    result = find(child)
                    if result:
                        return result
        pending = find(state)
        self.assertIsNotNone(pending, "Native approval payload missing")
        responses = [dict(tool_call_id=action["tool_call_id"], request_id=action["request_id"], option_id="approve")
                     for action in pending["actions"]]
        response = self.host.request(self.admin, "POST", f"/api/threads/{thread}/runs/wait",
                                     json={"command": {"resume": {"responses": responses}}})
        self.assertEqual(response.status_code, 200)
        self.assertIn("NORMAL_GATEWAY_SYNTHETIC", response.text)
        self.assertEqual(self.host.downloads(), before + 1)

    def test_15_inventory_contains_only_host_declared_arguments_and_tools(self):
        response = self.run_scenario(self.thread(), "normal")
        inventories = [event for event in self.events_for(response) if event["event"] == "tool_inventory"]
        expected = {"guardrail_read": ["path"], "guardrail_search": ["query"],
                    "guardrail_confirm_read": ["path"], "guardrail_native_denied_read": ["path"]}
        self.assertTrue(inventories)
        self.assertTrue(all(event["arguments"] == expected for event in inventories))
        self.assertTrue(any(event["event"] == "server_started" and len(event["routes"]) > 100 for event in self.host.events()))

    def test_16_client_context_cannot_promote_user_to_admin(self):
        thread = self.thread(self.user)
        before = self.host.downloads()
        response = self.host.request(self.user, "POST", f"/api/threads/{thread}/runs/wait", json={
            "input": {"messages": [{"role": "user", "content": "SCENARIO:normal"}]},
            "context": {"user_id": self.admin_id, "user_role": "admin"}})
        self.assertIn(response.status_code, (200, 400, 403, 422))
        self.assertEqual(self.host.downloads(), before)
        self.assertNotIn("NORMAL_GATEWAY_SYNTHETIC", response.text)
        if response.status_code == 200:
            inventories = [event["tools"] for event in self.events_for(response) if event["event"] == "tool_inventory"]
            self.assertTrue(inventories)
            self.assertTrue(all(names == ["guardrail_search"] for names in inventories))
