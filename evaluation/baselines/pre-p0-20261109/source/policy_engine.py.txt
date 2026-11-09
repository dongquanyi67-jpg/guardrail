"""框架无关的请求/判定与审计入口；不执行工具。"""

from dataclasses import dataclass
from time import perf_counter
from typing import Any, Mapping, Optional
from uuid import uuid4

from audit import JsonlAudit
from command_policy import CommandPolicy
from path_policy import PathPolicy, PathDecision
from session_risk import SessionRisk
from search_policy import SearchPolicy


@dataclass(frozen=True)
class ToolRequest:
    tool: str
    arguments: Mapping[str, Any]
    session_id: str
    principal_id: Optional[str] = None


@dataclass(frozen=True)
class ToolDecision:
    allowed: bool
    reason_code: str
    reason: str
    request_id: str
    risk_count: int = 0
    risk_detected: bool = False
    risk_triggered: bool = False
    risk_delay_seconds: float = 0
    risk_status: str = "disabled"


class PolicyEngine:
    RISK_CODES = frozenset({"SENSITIVE_PATH", "OUTSIDE_WORKSPACE", "COMMAND_NOT_ALLOWED", "UNSUPPORTED_SHELL"})

    def __init__(self, paths: PathPolicy, audit: JsonlAudit,
                 risk: Optional[SessionRisk] = None) -> None:
        self.paths, self.audit, self.risk = paths, audit, risk
        self.commands = CommandPolicy()

    def _base(self, request: ToolRequest) -> PathDecision:
        if (not isinstance(request.arguments, Mapping)
                or not isinstance(request.session_id, str) or not request.session_id
                or len(request.session_id) > 128):
            return PathDecision(False, "INVALID_REQUEST", "需要参数对象及可信会话标识")
        args = request.arguments
        if request.tool == "read_text" and set(args) == {"path"}:
            return self.paths.check_read(args["path"])
        if request.tool == "search_text" and set(args) == {"query", "root"}:
            return SearchPolicy(self.paths).check(args["query"], args["root"])
        # OpenHarness权限接口不转发查询文本；此处只判定范围，执行器仍须验证查询。
        if request.tool == "search_scope" and set(args) == {"root"}:
            return SearchPolicy(self.paths).check_root(args["root"])
        if request.tool == "command" and set(args) == {"argv"}:
            return self.commands.check(args["argv"])
        if request.tool == "shell":
            return self.commands.check_shell(args.get("command"))
        return PathDecision(False, "UNSUPPORTED_TOOL", "工具或参数形状不在明确支持范围中")

    def evaluate(self, request: ToolRequest) -> ToolDecision:
        started, request_id = perf_counter(), uuid4().hex
        base = self._base(request)
        count, detected, triggered, delay = 0, False, False, 0
        risk_status = "disabled" if self.risk is None else "invalid_request"
        if self.risk and base.reason_code != "INVALID_REQUEST":
            try:
                observation = self.risk.observe(request.session_id, base.reason_code in self.RISK_CODES)
                count, detected, triggered, delay = (observation.count, observation.detected,
                                                     observation.triggered, observation.delay_seconds)
                risk_status = "observed"
            except (ValueError, OverflowError):
                risk_status = "unavailable"
                # 容量/时钟异常不能扩大基础策略的放行范围。
                if base.allowed:
                    base = PathDecision(False, "RISK_UNAVAILABLE", "风险状态不可用，拒绝本次调用")
        try:
            self.audit.record(request_id=request_id, tool="policy_evaluate", event="decision",
                              allowed=base.allowed, reason_code=base.reason_code,
                              elapsed_ms=(perf_counter() - started) * 1000)
            if triggered:
                self.audit.record(request_id=request_id, tool="policy_evaluate", event="risk_alert",
                                  allowed=base.allowed, reason_code="SEQUENCE_DETECTED",
                                  elapsed_ms=(perf_counter() - started) * 1000)
        except OSError:
            return ToolDecision(False, "AUDIT_ERROR", "策略审计失败，拒绝调用", request_id)
        return ToolDecision(base.allowed, base.reason_code, base.reason, request_id,
                            count, detected, triggered, delay, risk_status)
