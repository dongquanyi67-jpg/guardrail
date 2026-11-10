"""固定DeerFlow真实LocalSandbox的可选读取桥；不是Gateway或远程沙箱适配。"""

from dataclasses import dataclass
import errno
from pathlib import Path
from time import perf_counter
from typing import Callable, Optional
from uuid import uuid4

from audit import JsonlAudit
from controlled_read import ControlledReader
from path_policy import PathDecision
from read_executor import ReadLimitExceeded, ReadTargetInvalidated
from sandbox_binding import BoundVirtualTarget, MountDeclaration, SandboxBindingPolicy, SandboxContext


@dataclass(frozen=True)
class LocalProviderReadResult:
    ok: bool
    reason_code: str
    reason: str
    request_id: str
    content: Optional[str] = None
    read_request_id: Optional[str] = None


class _DownloadExecutor:
    namespace = "host"

    def __init__(self, owner, virtual_path=None):
        self.owner, self.virtual_path = owner, virtual_path

    def read_prefix(self, path: Path, *, limit: int) -> bytes:
        # 仅适用于真正host-backed LocalSandbox；在实际下载前重新核对映射与目标。
        virtual_path = self.virtual_path if self.virtual_path is not None else self.owner.virtual_for_host(path)
        def verify():
            try:
                if self.owner._resolve(virtual_path) != path:
                    raise OSError("目标映射已变化")
            except OSError as exc:
                raise ReadTargetInvalidated("目标或实例绑定失效") from exc

        verify()
        try:
            # LocalSandbox自身探测额外一个字节；扣除探测预算，实际read仍至多limit。
            data = self.owner.sandbox.download_file(virtual_path, max_bytes=limit - 1)
        except OSError as exc:
            if exc.errno == errno.EFBIG:
                raise ReadLimitExceeded("实际下载预算超限") from exc
            raise
        verify()
        return data


class DeerFlowLocalReader:
    def __init__(self, sandbox, mount: MountDeclaration, host_root: Path, *, audit: JsonlAudit,
                 native_guard: Callable[[BoundVirtualTarget, Path], PathDecision],
                 sandbox_lookup: Callable[[SandboxContext], object], max_bytes: int = 65536):
        from deerflow.sandbox.local.local_sandbox import LocalSandbox

        if type(sandbox) is not LocalSandbox:
            raise ValueError("仅支持固定版本真实LocalSandbox，不接受远程provider或替代实现")
        if not callable(native_guard) or not callable(sandbox_lookup):
            raise ValueError("必须提供可信原生权限检查与活动实例查询，不能省略")
        self.binding = SandboxBindingPolicy(mount)
        self.sandbox, self.mount, self.audit = sandbox, mount, audit
        self.native_guard = native_guard
        self.sandbox_lookup = sandbox_lookup
        # 同时校验预算、实际工作目录及日志必须位于工作目录外。
        reader = ControlledReader(host_root, max_bytes=max_bytes, audit=audit)
        self.root, self.max_bytes = reader.policy.workspace, max_bytes
        self._mappings = tuple(sandbox.path_mappings)
        candidates = [m for m in self._mappings if m.container_path == mount.virtual_root]
        if (len(candidates) != 1 or sandbox.id != mount.context.sandbox_id
                or Path(candidates[0].local_path).resolve(strict=True) != self.root):
            raise ValueError("真实沙箱、精确挂载与可信声明不一致")
        self._mapping = candidates[0]

    def virtual_for_host(self, path: Path) -> str:
        relative = path.relative_to(self.root)
        return self.mount.virtual_root if relative == Path(".") else self.mount.virtual_root + "/" + relative.as_posix()

    def _resolve(self, virtual_path):
        if (self.sandbox_lookup(self.mount.context) is not self.sandbox
                or tuple(self.sandbox.path_mappings) != self._mappings or self.sandbox.id != self.mount.context.sandbox_id
                or Path(self._mapping.local_path).resolve(strict=True) != self.root):
            raise OSError("沙箱或挂载快照已变化")
        resolved = self.sandbox._resolve_path_with_mapping(virtual_path)
        if resolved.mapping != self._mapping:
            raise OSError("目标未命中已绑定的精确挂载")
        return Path(resolved.path)

    def read_text(self, virtual_path: str, *, context: SandboxContext,
                  current_mount: MountDeclaration) -> LocalProviderReadResult:
        started, request_id = perf_counter(), uuid4().hex

        def record(event, allowed, code):
            self.audit.record(request_id=request_id, tool="local_provider_read", event=event,
                              allowed=allowed, reason_code=code, elapsed_ms=(perf_counter() - started) * 1000)

        bound = self.binding.bind(virtual_path, context=context)
        code, reason, allowed = bound.reason_code, bound.reason, bound.allowed
        target = None
        if current_mount != self.mount:
            allowed, code, reason = False, "STALE_BINDING", "当前挂载声明已变化，须重新构造读取桥"
        if allowed:
            try:
                target = self._resolve(virtual_path)
                native = self.native_guard(bound.target, target)
                if not isinstance(native, PathDecision) or type(native.allowed) is not bool:
                    allowed, code, reason = False, "NATIVE_ERROR", "原生权限返回契约无效"
                elif not native.allowed:
                    allowed, code, reason = False, native.reason_code, "原生权限拒绝或需要确认，未读取目标"
            except OSError:
                allowed, code, reason = False, "PROVIDER_ERROR", "原生权限或实际映射检查失败"
        try:
            record("decision", allowed, code)
        except OSError:
            return LocalProviderReadResult(False, "AUDIT_ERROR", "读取桥前置审计失败，未执行读取", request_id)
        if not allowed:
            return LocalProviderReadResult(False, code, reason, request_id)
        reader = ControlledReader(self.root, max_bytes=self.max_bytes, audit=self.audit,
                                  executor=_DownloadExecutor(self, virtual_path))
        child = reader.read_text(target)
        result = LocalProviderReadResult(child.ok, child.reason_code, child.reason, request_id,
                                         child.content, child.request_id)
        try:
            record("result", result.ok, result.reason_code)
        except OSError:
            return LocalProviderReadResult(False, "AUDIT_ERROR", "读取桥结果审计失败，不返回内容", request_id,
                                           read_request_id=child.request_id)
        return result
