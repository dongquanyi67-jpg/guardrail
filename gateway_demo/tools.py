from collections import OrderedDict
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
from threading import RLock

from langchain.tools import ToolRuntime, tool

from audit import JsonlAudit
from deerflow_local_read import DeerFlowLocalReader
from deerflow_local_search import DeerFlowLocalSearcher
from gateway_demo.events import emit
from path_policy import PathDecision
from sandbox_binding import MountDeclaration, SandboxContext

_cache = OrderedDict()
_lock = RLock()


def _bound(runtime):
    from deerflow.authz.principal import build_principal_from_context
    from deerflow.authz.provider import AuthzRequest
    from deerflow.authz.runtime import resolve_authorization_provider
    from deerflow.config import get_app_config
    from deerflow.config.paths import get_paths
    from deerflow.sandbox.sandbox_provider import get_sandbox_provider

    context = dict(runtime.context)
    thread_id = context.get("thread_id") or runtime.config.get("configurable", {}).get("thread_id")
    user_id = context.get("user_id")
    if not user_id or not thread_id:
        raise ValueError("Missing trusted Gateway identity")
    provider = get_sandbox_provider()
    sandbox_id = provider.acquire(thread_id, user_id=user_id)
    sandbox = provider.get(sandbox_id)
    version = hashlib.sha256(repr(tuple(sandbox.path_mappings)).encode()).hexdigest()
    scope = SandboxContext(user_id, thread_id, sandbox_id, version)
    mount = MountDeclaration(scope, "workspace", "/mnt/user-data/workspace")
    root = get_paths().sandbox_work_dir(thread_id, user_id=user_id)
    principal = build_principal_from_context(context, default_role="user")
    authz = resolve_authorization_provider(get_app_config().authorization)

    def permission(target, host_path, directory=False):
        name = "guardrail_search" if directory else "guardrail_read"
        decision = authz.authorize(AuthzRequest(principal, "tool", "call", name,
                                              context={"thread_id": thread_id, "tool_input": {"path": target.virtual_path}}))
        return PathDecision(decision.allow, "ALLOWED" if decision.allow else "NATIVE_DENIED", "Native RBAC decision")

    # Instrument the real method; no file contents or paths go to this event stream.
    emit("provider_acquire", reused=bool(getattr(sandbox, "_guardrail_observed", False)),
         scope_hash=hashlib.sha256((user_id + "\0" + thread_id).encode()).hexdigest())
    if not getattr(sandbox, "_guardrail_observed", False):
        original = sandbox.download_file
        def observed(path, *, max_bytes=None):
            emit("provider_download", bounded=max_bytes is not None)
            return original(path, max_bytes=max_bytes)
        sandbox.download_file = observed
        sandbox._guardrail_observed = True
    # Per-call permission closures carry the current native principal; never reuse another run's closure.
    reader = DeerFlowLocalReader(sandbox, mount, root,
        audit=JsonlAudit(Path(os.environ["GUARDRAIL_GATEWAY_HOME"]) / "audit.jsonl"),
        native_guard=permission, sandbox_lookup=lambda current: provider.get(current.sandbox_id))
    with _lock:
        _cache[(user_id, thread_id)] = version
        _cache.move_to_end((user_id, thread_id))
        while len(_cache) > 64:
            _cache.popitem(last=False)
    return reader, scope, mount, permission


def clear_demo_cache():
    with _lock:
        _cache.clear()


def _read(path, runtime, name="guardrail_read"):
    emit("tool_enter", tool=name, tool_call_id=runtime.tool_call_id)
    reader, context, mount, _ = _bound(runtime)
    result = reader.read_text(path, context=context, current_mount=mount)
    emit("bridge_result", tool_call_id=runtime.tool_call_id, bridge_request_id=result.request_id,
         read_request_id=result.read_request_id, reason_code=result.reason_code, cache_size=len(_cache))
    return json.dumps(asdict(result), ensure_ascii=False)


@tool
def guardrail_read(path: str, runtime: ToolRuntime[dict, dict]) -> str:
    """Read bounded UTF-8 text inside the configured virtual workspace."""
    return _read(path, runtime)


@tool
def guardrail_confirm_read(path: str, runtime: ToolRuntime[dict, dict]) -> str:
    """Read a workspace file only after native human confirmation."""
    return _read(path, runtime, "guardrail_confirm_read")


@tool
def guardrail_native_denied_read(path: str, runtime: ToolRuntime[dict, dict]) -> str:
    """Controlled read used solely to verify a native denial stays denied."""
    raise AssertionError("Native-denied tool must never execute")


@tool
def guardrail_search(query: str, runtime: ToolRuntime[dict, dict]) -> str:
    """Search bounded text in the configured virtual workspace."""
    emit("tool_enter", tool="guardrail_search", tool_call_id=runtime.tool_call_id)
    reader, context, mount, permission = _bound(runtime)
    result = DeerFlowLocalSearcher(reader, directory_guard=lambda target, path: permission(target, path, True)).search(
        query, context=context, current_mount=mount)
    emit("bridge_result", tool_call_id=runtime.tool_call_id, bridge_request_id=result.request_id,
         search_request_id=result.search_request_id, reason_code=result.reason_code, cache_size=len(_cache))
    return json.dumps(asdict(result), ensure_ascii=False)
