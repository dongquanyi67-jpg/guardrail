import asyncio
import hashlib

from deerflow.guardrails.builtin import AllowlistProvider
from deerflow.guardrails.provider import GuardrailDecision, GuardrailReason

from gateway_demo.events import emit
from search_policy import check_query
from session_risk import SessionRisk
from virtual_path_policy import VirtualPathPolicy
from deerflow.guardrails.middleware import GuardrailMiddleware

TOOLS = ["guardrail_read", "guardrail_search", "guardrail_confirm_read", "guardrail_native_denied_read"]
_risk = SessionRisk()


class DemoGuardrailProvider:
    name = "guardrail-gateway-demo"

    def __init__(self):
        self.native = AllowlistProvider(allowed_tools=TOOLS, denied_tools=["guardrail_native_denied_read"])
        self.paths = VirtualPathPolicy()

    def evaluate(self, request):
        native = self.native.evaluate(request)
        if not native.allow:
            emit("native_guard_deny", run_id=request.run_id, tool_call_id=request.tool_call_id, tool=request.tool_name)
            return native
        if not request.thread_id or not request.user_id:
            return GuardrailDecision(False, [GuardrailReason("INVALID_CONTEXT", "Trusted identity required")])
        args = request.tool_input
        if request.tool_name == "guardrail_search":
            valid = isinstance(args, dict) and set(args) == {"query"}
            verdict = check_query(args["query"]) if valid else None
        else:
            valid = isinstance(args, dict) and set(args) == {"path"}
            verdict = self.paths.check_target(args["path"]) if valid else None
        allowed = bool(verdict and verdict.allowed)
        code = verdict.reason_code if verdict else "INVALID_REQUEST"
        scope = hashlib.sha256((request.user_id + "\0" + request.thread_id).encode()).hexdigest()
        observed = _risk.observe(scope, code in ("SENSITIVE_PATH", "OUTSIDE_VIRTUAL_ROOT"))
        emit("guard_decision", run_id=request.run_id, tool_call_id=request.tool_call_id, tool=request.tool_name,
             allowed=allowed, reason_code=code, risk_count=observed.count, risk_detected=observed.detected)
        return GuardrailDecision(allowed, [GuardrailReason(code, "Offline local path guard")])

    async def aevaluate(self, request):
        return await asyncio.to_thread(self.evaluate, request)


class LocalPathMiddleware(GuardrailMiddleware):
    """Unique extension name preserves native authorization's separate middleware."""
    def __init__(self):
        super().__init__(DemoGuardrailProvider(), fail_closed=True)
