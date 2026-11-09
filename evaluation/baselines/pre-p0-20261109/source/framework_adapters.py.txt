"""固定版本的可选集成；框架导入仅发生在构造/执行时，基础引擎仍兼容3.9。"""

import asyncio
from dataclasses import asdict
import json
from pathlib import Path
from types import SimpleNamespace

from audit import JsonlAudit, POLICY_VERSION
from controlled_read import ControlledReader
from controlled_search import ControlledSearcher, SearchResult
from path_policy import PathDecision
from policy_engine import PolicyEngine, ToolRequest
from session_risk import SessionRisk


def _native_permission(checker, tool_name, *, is_read_only, file_path=None, command=None):
    """原生路径与同一路径的斜杠形式都检查，任一硬拒绝优先于确认和允许。"""
    forms = [file_path]
    if isinstance(file_path, str):
        portable = Path(file_path).as_posix()
        if portable != file_path:
            forms.append(portable)
    decisions = []
    for form in forms:
        decision = checker.evaluate(tool_name, is_read_only=is_read_only, file_path=form, command=command)
        if not decision.allowed and not decision.requires_confirmation:
            return decision
        decisions.append(decision)
    return next((d for d in decisions if d.requires_confirmation), decisions[0])


class DeerFlowProvider:
    name = "guardrail-local"
    policy_id = "guardrail.local.v1"
    policy_version = POLICY_VERSION

    def __init__(self, engine, bound_read_tool, native_providers=(), bound_search_tool=None):
        self.engine = engine
        self.bound_read_tool = bound_read_tool
        self.native_providers = tuple(native_providers)
        self.bound_search_tool = bound_search_tool

    def evaluate(self, request):
        from deerflow.guardrails.provider import GuardrailDecision, GuardrailReason

        # 在现有 provider 的约束上叠加，不替换其原有拒绝。
        for provider in self.native_providers:
            native = provider.evaluate(request)
            if not native.allow:
                return native
        if request.tool_name == "guardrail_read" and request.tool_identity is self.bound_read_tool:
            tool = "read_text"
        elif (self.bound_search_tool is not None and request.tool_name == "guardrail_search"
              and request.tool_identity is self.bound_search_tool):
            tool = "search_text"
        else:
            return GuardrailDecision(False, [GuardrailReason("UNSUPPORTED_TOOL", "仅支持绑定的受控文件工具")])
        result = self.engine.evaluate(ToolRequest(tool, request.tool_input,
                                                 request.thread_id, request.user_id))
        return GuardrailDecision(result.allowed, [GuardrailReason(result.reason_code, result.reason)],
                                 policy_id=self.policy_id,
                                 metadata={"request_id": result.request_id,
                                           "risk_detected": result.risk_detected})

    async def aevaluate(self, request):
        # 本地审计是阻塞 I/O；异步框架入口放入工作线程。
        return await asyncio.to_thread(self.evaluate, request)


def build_deerflow_components(workspace, audit_path, native_providers=()):
    """保留旧的读取专用返回形式；新调用方使用 build_deerflow_toolset。"""
    tools, middleware = build_deerflow_toolset(workspace, audit_path, native_providers)
    return tools[0], middleware


def build_deerflow_toolset(workspace, audit_path, native_providers=()):
    from langchain.tools import ToolRuntime
    from langchain_core.tools import StructuredTool
    from deerflow.guardrails.middleware import GuardrailMiddleware

    reader = ControlledReader(workspace, audit=JsonlAudit(audit_path))
    engine = PolicyEngine(reader.policy, reader.audit, SessionRisk())

    def read(path: str) -> str:
        """Read bounded UTF-8 text through the local path policy and audit."""
        return json.dumps(asdict(reader.read_text(path)), ensure_ascii=False)

    bound = StructuredTool.from_function(read, name="guardrail_read")

    def search(query: str, root: str, runtime: ToolRuntime[dict, dict]) -> str:
        """Search bounded text under the configured workspace; root must identify that workspace."""
        context = runtime.context if isinstance(runtime.context, dict) else {}
        verdict = engine.evaluate(ToolRequest("search_text", {"query": query, "root": root},
                                             context.get("thread_id"), context.get("user_id")))
        if not verdict.allowed:
            return json.dumps(asdict(SearchResult(False, verdict.reason_code, verdict.reason, verdict.request_id)), ensure_ascii=False)

        def native_guard(path, directory):
            # 子目录按搜索权限、实际文件按受控读取权限检查；身份来自注入的运行上下文。
            tool = bound_search if directory else bound
            args = {"query": query, "root": str(path)} if directory else {"path": str(path)}
            derived = SimpleNamespace(tool_call={"name": tool.name, "args": args, "id": runtime.tool_call_id},
                                      tool=tool, runtime=runtime)
            native_request = middleware._build_request(derived, middleware._resolve_context(derived))
            for native_provider in provider.native_providers:
                native = native_provider.evaluate(native_request)
                if not native.allow:
                    return PathDecision(False, "NATIVE_DENIED", "原生权限拒绝此搜索目标")
            return PathDecision(True, "ALLOWED", "原生权限允许此搜索目标")

        result = ControlledSearcher(reader, access_guard=native_guard).search(query)
        return json.dumps(asdict(result), ensure_ascii=False)

    bound_search = StructuredTool.from_function(search, name="guardrail_search")
    provider = DeerFlowProvider(engine, bound, native_providers)
    provider.bound_search_tool = bound_search
    middleware = GuardrailMiddleware(provider, fail_closed=True)
    return [bound, bound_search], middleware


class OpenHarnessChecker:
    """每个可信会话构造一个包装器；保留真正原生 checker 的确认/拒绝语义。"""

    def __init__(self, native_checker, engine, session_id, principal_id=None):
        self.native = native_checker
        self.engine = engine
        self.session_id, self.principal_id = session_id, principal_id

    def evaluate(self, tool_name, *, is_read_only, file_path=None, command=None):
        from openharness.permissions.checker import PermissionDecision

        native = _native_permission(self.native, tool_name, is_read_only=is_read_only,
                                    file_path=file_path, command=command)
        # 原生硬拒绝直接保留；需要确认仍须先通过本地策略，防止“确认”绕过本地拒绝。
        if not native.allowed and not native.requires_confirmation:
            return native
        if tool_name not in ("guardrail_read", "guardrail_search") or command is not None:
            return PermissionDecision(False, reason="UNSUPPORTED_TOOL: 仅支持受控文件工具")
        tool = "read_text" if tool_name == "guardrail_read" else "search_scope"
        args = {"path": file_path} if tool_name == "guardrail_read" else {"root": file_path}
        result = self.engine.evaluate(ToolRequest(tool, args,
                                                 self.session_id, self.principal_id))
        if not result.allowed:
            return PermissionDecision(False, reason=result.reason_code + ": " + result.reason)
        return native  # 原生 requires_confirmation 原样保留，不能转成自动允许。


def build_openharness_components(workspace, audit_path, native_checker, session_id, principal_id=None):
    """保留旧的读取专用返回形式。"""
    tools, checker = build_openharness_toolset(workspace, audit_path, native_checker, session_id, principal_id)
    return tools[0], checker


def build_openharness_toolset(workspace, audit_path, native_checker, session_id, principal_id=None):
    from pydantic import BaseModel, ConfigDict
    from openharness.tools.base import BaseTool, ToolResult

    reader = ControlledReader(workspace, audit=JsonlAudit(audit_path))
    engine = PolicyEngine(reader.policy, reader.audit, SessionRisk())

    class ReadInput(BaseModel):
        model_config = ConfigDict(extra="forbid")
        path: str

    class SearchInput(BaseModel):
        model_config = ConfigDict(extra="forbid")
        query: str
        root: str

    class ReadTool(BaseTool):
        name = "guardrail_read"
        description = "Read bounded UTF-8 text through local policy and audit"
        input_model = ReadInput

        def is_read_only(self, arguments):
            return True

        async def execute(self, arguments, context):
            result = await asyncio.to_thread(reader.read_text, arguments.path)
            return ToolResult(json.dumps(asdict(result), ensure_ascii=False), is_error=not result.ok)

    class SearchTool(BaseTool):
        name = "guardrail_search"
        description = "Bounded literal text search under the configured workspace"
        input_model = SearchInput

        def is_read_only(self, arguments):
            return True

        async def execute(self, arguments, context):
            # native checker只接收root；这里必须再次校验原始root和query，防止路径语义漂移。
            verdict = await asyncio.to_thread(engine.evaluate, ToolRequest("search_text",
                        {"query": arguments.query, "root": arguments.root}, session_id, principal_id))
            if not verdict.allowed:
                result = SearchResult(False, verdict.reason_code, verdict.reason, verdict.request_id)
            else:
                def native_guard(path, directory):
                    native = _native_permission(native_checker, "guardrail_search" if directory else "guardrail_read",
                                                is_read_only=True, file_path=str(path), command=None)
                    if native.requires_confirmation:
                        return PathDecision(False, "NATIVE_CONFIRMATION_REQUIRED", "目标需要人工确认，本次不访问")
                    if not native.allowed:
                        return PathDecision(False, "NATIVE_DENIED", "原生权限拒绝此搜索目标")
                    return PathDecision(True, "ALLOWED", "原生权限允许此搜索目标")
                result = await asyncio.to_thread(ControlledSearcher(reader, access_guard=native_guard).search,
                                                 arguments.query)
            return ToolResult(json.dumps(asdict(result), ensure_ascii=False), is_error=not result.ok)

    return [ReadTool(), SearchTool()], OpenHarnessChecker(native_checker, engine, session_id, principal_id)
