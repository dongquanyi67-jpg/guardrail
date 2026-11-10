"""最小统一入口：复用策略、读取与搜索；没有命令执行分支。"""

from dataclasses import dataclass
from time import perf_counter
from typing import Optional, Union

from controlled_read import ControlledReader, ReadResult
from controlled_search import ControlledSearcher, SearchResult
from policy_engine import PolicyEngine, ToolDecision, ToolRequest
from session_risk import SessionRisk


@dataclass(frozen=True)
class DispatchResult:
    ok: bool
    reason_code: str
    reason: str
    mode: str
    tool_invoked: bool
    decision: ToolDecision
    result: Optional[Union[ReadResult, SearchResult]] = None


class GuardedTools:
    def __init__(self, reader: ControlledReader, risk: Optional[SessionRisk] = None) -> None:
        self.reader = reader
        self.searcher = ControlledSearcher(reader)
        self.engine = PolicyEngine(reader.policy, reader.audit, risk if risk is not None else SessionRisk())

    def call(self, request: ToolRequest) -> DispatchResult:
        started = perf_counter()
        # search_scope是适配器内部的范围判定，不能作为执行入口对外暴露。
        supported = request.tool in ("read_text", "search_text", "command", "shell")
        evaluated = request if supported else ToolRequest("unsupported_dispatch", {}, request.session_id, request.principal_id)
        decision = self.engine.evaluate(evaluated)
        if not decision.allowed:
            return DispatchResult(False, decision.reason_code, decision.reason, "denied", False, decision)

        if request.tool == "read_text":
            result = self.reader.read_text(request.arguments["path"])
            mode, invoked = "controlled_read", True
        elif request.tool == "search_text":
            result = self.searcher.search(request.arguments["query"])
            mode, invoked = "controlled_search", True
        else:
            # 允许的command也只判定；这里没有subprocess、shell或任意函数调用。
            result = None
            mode, invoked = "policy_only", False

        ok = result.ok if result is not None else True
        code = result.reason_code if result is not None else "POLICY_ONLY"
        reason = result.reason if result is not None else "参数判定通过，未执行命令"
        try:
            self.reader.audit.record(request_id=decision.request_id, tool=request.tool,
                                     event="dispatch_result", allowed=ok, reason_code=code,
                                     elapsed_ms=(perf_counter() - started) * 1000)
        except OSError:
            return DispatchResult(False, "AUDIT_ERROR", "统一入口结果审计失败，不返回工具内容",
                                  mode, invoked, decision)
        return DispatchResult(ok, code, reason, mode, invoked, decision, result)
