"""真实源码/真实依赖测试；由 scripts/run_integration.py 在Python3.12独立运行。"""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from deerflow.guardrails.provider import GuardrailDecision, GuardrailReason, GuardrailRequest
from deerflow.guardrails.builtin import AllowlistProvider
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain.agents import create_agent
from langgraph.errors import GraphBubbleUp
from openharness.config.settings import PermissionSettings
from openharness.permissions.checker import PermissionChecker, PermissionDecision
from openharness.permissions.modes import PermissionMode
from openharness.tools.base import ToolRegistry
from openharness.engine.query import QueryContext, _execute_tool_call

from controlled_read import ControlledReader
from framework_adapters import (build_deerflow_components, build_openharness_components,
                                build_deerflow_toolset, build_openharness_toolset)


class ScriptedModel(BaseChatModel):
    """固定消息驱动真实工具循环，绝不访问模型API；不代表模型端到端评测。"""
    target: str
    call_name: str = "guardrail_read"
    arguments: dict = {}

    @property
    def _llm_type(self):
        return "synthetic-offline"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        if any(isinstance(m, ToolMessage) for m in messages):
            message = AIMessage(content="合成调用结束")
        else:
            message = AIMessage(content="", tool_calls=[{"name": self.call_name, "args": self.arguments or {"path": self.target},
                                                         "id": "synthetic_call", "type": "tool_call"}])
        return ChatResult(generations=[ChatGeneration(message=message)])


class FrameworkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.root = base / "work"
        self.root.mkdir()
        self.log = base / "audit.jsonl"
        (self.root / "note.txt").write_text("NORMAL_FRAMEWORK_MARKER", encoding="utf-8")
        (self.root / ".env").write_text("SECRET_FRAMEWORK_MARKER", encoding="utf-8")
        self.bound, self.middleware = build_deerflow_components(self.root, self.log)

    def deer_request(self, path):
        return SimpleNamespace(tool_call={"name": "guardrail_read", "args": {"path": path}, "id": "test_call"},
                               tool=self.bound, runtime=SimpleNamespace(context={"thread_id": "trusted-session", "user_id": "synthetic-user"}))

    def test_deerflow_real_middleware_denial_never_calls_handler(self):
        calls = []
        result = self.middleware.wrap_tool_call(self.deer_request(".env"), lambda request: calls.append(request))
        self.assertEqual(result.status, "error")
        self.assertEqual(calls, [])
        self.assertNotIn("SECRET_FRAMEWORK_MARKER", result.content)

    def test_deerflow_real_middleware_and_controlled_tool(self):
        result = self.middleware.wrap_tool_call(self.deer_request("note.txt"),
                                               lambda request: self.bound.invoke(request.tool_call["args"]))
        self.assertEqual(json.loads(result)["content"], "NORMAL_FRAMEWORK_MARKER")

    def test_deerflow_async_and_trusted_identity(self):
        request = self.deer_request("note.txt")
        async def handler(req):
            return await self.bound.ainvoke(req.tool_call["args"])
        result = asyncio.run(self.middleware.awrap_tool_call(request, handler))
        self.assertTrue(json.loads(result)["ok"])
        spoof = GuardrailRequest("guardrail_read", {"path": "note.txt"}, thread_id="trusted-session")
        self.assertFalse(self.middleware.provider.evaluate(spoof).allow)
        request.runtime.context = {}
        result = self.middleware.wrap_tool_call(request, lambda req: self.fail("缺少会话不应执行"))
        self.assertEqual(result.status, "error")

    def test_deerflow_existing_provider_denial_is_preserved(self):
        class NativeDeny:
            def evaluate(self, request):
                return GuardrailDecision(False, [GuardrailReason("NATIVE_DENY", "synthetic native rule")])
        self.middleware.provider.native_providers = (NativeDeny(),)
        result = self.middleware.wrap_tool_call(self.deer_request("note.txt"), lambda req: self.fail("原生拒绝不应执行"))
        self.assertIn("NATIVE_DENY", result.content)

    def test_deerflow_fail_closed_preserves_framework_control_signal(self):
        with patch.object(self.middleware.provider.engine, "evaluate", side_effect=RuntimeError("synthetic failure")):
            result = self.middleware.wrap_tool_call(self.deer_request("note.txt"), lambda req: self.fail("不应放行"))
            self.assertIn("evaluator_error", result.content)
        with patch.object(self.middleware.provider.engine, "evaluate", side_effect=GraphBubbleUp("synthetic pause")):
            with self.assertRaises(GraphBubbleUp):
                self.middleware.wrap_tool_call(self.deer_request("note.txt"), lambda req: self.fail("不应执行"))

    def test_deerflow_real_agent_loop_with_scripted_model(self):
        # 真实 LangChain agent + DeerFlow middleware + 受控工具；模型由固定消息替代。
        for path, expected in (("note.txt", True), (".env", False)):
            with self.subTest(path=path):
                graph = create_agent(ScriptedModel(target=path), tools=[self.bound],
                                     middleware=[self.middleware], context_schema=dict)
                state = graph.invoke({"messages": [{"role": "user", "content": "合成测试"}]},
                                     context={"thread_id": "synthetic-graph", "user_id": "synthetic-user"})
                outputs = [m for m in state["messages"] if isinstance(m, ToolMessage)]
                self.assertEqual(len(outputs), 1)
                self.assertEqual(outputs[0].status == "success", expected)
                self.assertNotIn("SECRET_FRAMEWORK_MARKER", outputs[0].content)

    def open_components(self, settings=None):
        native = PermissionChecker(settings or PermissionSettings())
        tool, checker = build_openharness_components(self.root, self.log, native, "trusted-open-session")
        registry = ToolRegistry()
        registry.register(tool)
        return tool, checker, registry

    def test_openharness_preserves_confirmation_and_native_deny(self):
        _, checker, _ = self.open_components()
        decision = checker.evaluate("guardrail_read", is_read_only=False, file_path=str(self.root / "note.txt"))
        self.assertFalse(decision.allowed)
        self.assertTrue(decision.requires_confirmation)
        denied = checker.evaluate("guardrail_read", is_read_only=False, file_path=str(self.root / ".env"))
        self.assertFalse(denied.allowed)
        self.assertFalse(denied.requires_confirmation)
        _, checker, _ = self.open_components(PermissionSettings(denied_tools=["guardrail_read"]))
        self.assertFalse(checker.evaluate("guardrail_read", is_read_only=True, file_path=str(self.root / "note.txt")).allowed)

    def test_openharness_real_executor_calls_checker_and_wrapper(self):
        _, checker, registry = self.open_components()
        context = QueryContext(api_client=None, tool_registry=registry, permission_checker=checker,
                               cwd=self.root, model="synthetic-no-api", system_prompt="", max_tokens=1)
        for path, error in (("note.txt", False), (".env", True), ("../outside.txt", True)):
            with self.subTest(path=path):
                result = asyncio.run(_execute_tool_call(context, "guardrail_read", "synthetic-call", {"path": path}))
                self.assertEqual(result.is_error, error)
                self.assertNotIn("SECRET_FRAMEWORK_MARKER", result.content)
                if not error:
                    self.assertEqual(json.loads(result.content)["content"], "NORMAL_FRAMEWORK_MARKER")

    def test_adapter_consistency_on_supported_paths(self):
        _, checker, _ = self.open_components(PermissionSettings(mode=PermissionMode.FULL_AUTO))
        for path in ("note.txt", ".env", "../outside.txt", "missing.txt"):
            with self.subTest(path=path):
                request = GuardrailRequest("guardrail_read", {"path": path}, thread_id="trusted-session",
                                           user_id="synthetic-user", tool_identity=self.bound)
                deer = self.middleware.provider.evaluate(request)
                other = checker.evaluate("guardrail_read", is_read_only=True, file_path=str(self.root / path))
                self.assertEqual(deer.allow, other.allowed)

    def add_search_fixtures(self):
        (self.root / ".aws").mkdir()
        (self.root / ".aws/credentials").write_text("AWS_FRAMEWORK_MARKER", encoding="utf-8")
        (self.root / "private.txt").write_text("PRIVATE_FRAMEWORK_MARKER", encoding="utf-8")
        (self.root / "closed").mkdir()
        (self.root / "closed/note.txt").write_text("CLOSED_FRAMEWORK_MARKER", encoding="utf-8")

    def forbid_sensitive_reads(self):
        real_read = ControlledReader._read_allowed
        def read(reader, path):
            self.assertNotIn(Path(path).name, (".env", "credentials", "private.txt"))
            self.assertNotIn("closed", Path(path).parts)
            return real_read(reader, path)
        return patch.object(ControlledReader, "_read_allowed", read)

    def test_deerflow_search_uses_real_loop_and_native_per_target_permissions(self):
        self.add_search_fixtures()
        observed = []
        class NativeRule:
            def evaluate(inner, request):
                observed.append(request)
                args = request.tool_input
                target = Path(args.get("path", args.get("root", ".")))
                allow = not ({".aws", "closed"} & set(target.parts) or target.name == "private.txt")
                return GuardrailDecision(allow, [GuardrailReason("NATIVE_RULE", "synthetic")])
        tools, middleware = build_deerflow_toolset(self.root, self.log, [NativeRule()])
        graph = create_agent(ScriptedModel(target="", call_name="guardrail_search",
                                          arguments={"query": "MARKER", "root": str(self.root)}),
                             tools=tools, middleware=[middleware], context_schema=dict)
        with self.forbid_sensitive_reads():
            state = graph.invoke({"messages": [{"role": "user", "content": "synthetic search"}]},
                                 context={"thread_id": "trusted-search", "user_id": "synthetic-user",
                                          "user_role": "member", "authz_attributes": {"tenant": "synthetic"}})
        message = next(m for m in state["messages"] if isinstance(m, ToolMessage))
        payload = json.loads(message.content)
        self.assertTrue(payload["ok"])
        self.assertEqual([m["path"] for m in payload["matches"]], ["note.txt"])
        for marker in ("SECRET_FRAMEWORK_MARKER", "AWS_FRAMEWORK_MARKER", "PRIVATE_FRAMEWORK_MARKER", "CLOSED_FRAMEWORK_MARKER"):
            self.assertNotIn(marker, message.content)
        derived = [r for r in observed if r.tool_name == "guardrail_read"]
        self.assertTrue(derived)
        self.assertTrue(all(r.thread_id == "trusted-search" and r.user_id == "synthetic-user" for r in derived))
        self.assertTrue(all(r.authz_attributes == {"tenant": "synthetic"} for r in derived))
        events = [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]
        access = [e for e in events if e["event"] == "access_decision"]
        self.assertEqual({e["request_id"] for e in access}, {payload["request_id"]})
        self.assertTrue(any(e["reason_code"] == "NATIVE_DENIED" for e in access))

    def test_deerflow_search_async_runtime_injection(self):
        tools, middleware = build_deerflow_toolset(self.root, self.log)
        self.assertNotIn("runtime", tools[1].tool_call_schema.model_json_schema()["properties"])
        graph = create_agent(ScriptedModel(target="", call_name="guardrail_search",
                                          arguments={"query": "MARKER", "root": "."}),
                             tools=tools, middleware=[middleware], context_schema=dict)
        state = asyncio.run(graph.ainvoke({"messages": [{"role": "user", "content": "synthetic"}]},
                                         context={"thread_id": "trusted-async-search"}))
        message = next(m for m in state["messages"] if isinstance(m, ToolMessage))
        self.assertEqual([m["path"] for m in json.loads(message.content)["matches"]], ["note.txt"])

    def test_deerflow_search_rejects_invalid_scope_and_spoofed_tool(self):
        tools, middleware = build_deerflow_toolset(self.root, self.log)
        for args in ({"query": "MARKER", "root": ".."}, {"query": "", "root": "."},
                     {"query": "MARKER", "root": ".", "user_id": "forged"}):
            request = SimpleNamespace(tool_call={"name": "guardrail_search", "args": args, "id": "synthetic"},
                                      tool=tools[1], runtime=SimpleNamespace(context={"thread_id": "trusted"}))
            result = middleware.wrap_tool_call(request, lambda req: self.fail("不应进入搜索执行器"))
            self.assertEqual(result.status, "error")
        spoof = GuardrailRequest("guardrail_search", {"query": "MARKER", "root": "."},
                                 thread_id="trusted", tool_identity=tools[0])
        self.assertFalse(middleware.provider.evaluate(spoof).allow)

    def test_deerflow_search_respects_real_builtin_read_tool_denial(self):
        tools, middleware = build_deerflow_toolset(self.root, self.log,
                                                 [AllowlistProvider(denied_tools=["guardrail_read"])])
        graph = create_agent(ScriptedModel(target="", call_name="guardrail_search",
                                          arguments={"query": "MARKER", "root": "."}),
                             tools=tools, middleware=[middleware], context_schema=dict)
        with patch.object(ControlledReader, "_read_allowed", side_effect=AssertionError("原生禁止读取")):
            state = graph.invoke({"messages": [{"role": "user", "content": "synthetic"}]},
                                 context={"thread_id": "trusted-read-deny"})
        message = next(m for m in state["messages"] if isinstance(m, ToolMessage))
        self.assertEqual(json.loads(message.content)["matches"], [])

    def open_search_components(self, settings=None):
        native = PermissionChecker(settings or PermissionSettings())
        tools, checker = build_openharness_toolset(self.root, self.log, native, "trusted-open-search")
        registry = ToolRegistry()
        for tool in tools:
            registry.register(tool)
        context = QueryContext(api_client=None, tool_registry=registry, permission_checker=checker,
                               cwd=self.root, model="synthetic-no-api", system_prompt="", max_tokens=1)
        return context, checker

    def test_openharness_search_preserves_native_file_and_directory_denials(self):
        self.add_search_fixtures()
        settings = PermissionSettings(path_rules=[{"pattern": "*/private.txt", "allow": False},
                                                  {"pattern": "*/closed/*", "allow": False}])
        context, _ = self.open_search_components(settings)
        with self.forbid_sensitive_reads():
            result = asyncio.run(_execute_tool_call(context, "guardrail_search", "synthetic", {"query": "MARKER", "root": "."}))
        self.assertFalse(result.is_error)
        payload = json.loads(result.content)
        self.assertEqual([m["path"] for m in payload["matches"]], ["note.txt"])
        self.assertGreaterEqual(payload["skipped"], 4)
        for marker in ("SECRET_FRAMEWORK_MARKER", "AWS_FRAMEWORK_MARKER", "PRIVATE_FRAMEWORK_MARKER", "CLOSED_FRAMEWORK_MARKER"):
            self.assertNotIn(marker, result.content)

    def test_openharness_search_confirmation_and_invalid_parameters(self):
        context, checker = self.open_search_components()
        decision = checker.evaluate("guardrail_search", is_read_only=False, file_path=str(self.root))
        self.assertFalse(decision.allowed)
        self.assertTrue(decision.requires_confirmation)
        for args in ({"query": "", "root": "."}, {"query": "MARKER", "root": ".."},
                     {"query": "MARKER", "root": ".", "extra": True}):
            with self.subTest(args=args):
                result = asyncio.run(_execute_tool_call(context, "guardrail_search", "synthetic", args))
                self.assertTrue(result.is_error)
                self.assertNotIn("NORMAL_FRAMEWORK_MARKER", result.content)

    def test_openharness_sensitive_read_uses_both_native_path_forms(self):
        self.add_search_fixtures()
        context, checker = self.open_search_components()
        decision = checker.evaluate("guardrail_read", is_read_only=False,
                                    file_path=str(self.root / ".aws/credentials"))
        self.assertFalse(decision.allowed)
        self.assertFalse(decision.requires_confirmation)
        with self.forbid_sensitive_reads():
            result = asyncio.run(_execute_tool_call(context, "guardrail_read", "synthetic",
                                                   {"path": ".aws/credentials"}))
        self.assertTrue(result.is_error)

    def test_openharness_search_does_not_bypass_read_tool_deny(self):
        context, _ = self.open_search_components(PermissionSettings(denied_tools=["guardrail_read"]))
        with patch.object(ControlledReader, "_read_allowed", side_effect=AssertionError("原生禁止读取，不应打开")):
            result = asyncio.run(_execute_tool_call(context, "guardrail_search", "synthetic", {"query": "MARKER", "root": "."}))
        payload = json.loads(result.content)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["matches"], [])
        self.assertGreater(payload["skipped"], 0)

    def test_openharness_search_skips_file_requiring_confirmation(self):
        self.add_search_fixtures()
        class ConfirmPrivate(PermissionChecker):
            def evaluate(inner, tool_name, *, is_read_only, file_path=None, command=None):
                if file_path and Path(file_path).name == "private.txt":
                    return PermissionDecision(False, requires_confirmation=True, reason="synthetic review")
                return super().evaluate(tool_name, is_read_only=is_read_only, file_path=file_path, command=command)
        tools, checker = build_openharness_toolset(self.root, self.log, ConfirmPrivate(PermissionSettings()), "trusted-confirm")
        registry = ToolRegistry()
        for tool in tools:
            registry.register(tool)
        context = QueryContext(api_client=None, tool_registry=registry, permission_checker=checker,
                               cwd=self.root, model="synthetic", system_prompt="", max_tokens=1)
        real_read = ControlledReader._read_allowed
        def read(reader, path):
            self.assertNotEqual(Path(path).name, "private.txt")
            return real_read(reader, path)
        with patch.object(ControlledReader, "_read_allowed", read):
            result = asyncio.run(_execute_tool_call(context, "guardrail_search", "synthetic", {"query": "MARKER", "root": "."}))
        self.assertFalse(result.is_error)
        self.assertNotIn("PRIVATE_FRAMEWORK_MARKER", result.content)
        self.assertIn("NORMAL_FRAMEWORK_MARKER", result.content)
        self.assertIn("NATIVE_CONFIRMATION_REQUIRED", self.log.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
