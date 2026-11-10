"""可信宿主上下文与虚拟目标的声明绑定；不认证、不解析实际挂载、不执行I/O。"""

from dataclasses import dataclass
from typing import Optional

from virtual_path_policy import VirtualPathPolicy


def _identifier(value: str) -> None:
    if (not isinstance(value, str) or not value.strip() or len(value) > 128
            or any(ord(char) < 32 or ord(char) == 127 for char in value)):
        raise ValueError("上下文标识须为非空文本，最多128字符且不含控制字符")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError("上下文标识须为有效UTF-8文本") from exc


@dataclass(frozen=True)
class SandboxContext:
    principal_id: str
    session_id: str
    sandbox_id: str
    mapping_version: str

    def __post_init__(self) -> None:
        for value in (self.principal_id, self.session_id, self.sandbox_id, self.mapping_version):
            _identifier(value)


@dataclass(frozen=True)
class MountDeclaration:
    context: SandboxContext
    mount_id: str
    virtual_root: str

    def __post_init__(self) -> None:
        if not isinstance(self.context, SandboxContext):
            raise ValueError("挂载声明需要可信SandboxContext")
        _identifier(self.mount_id)
        VirtualPathPolicy(self.virtual_root)


@dataclass(frozen=True)
class BoundVirtualTarget:
    mount: MountDeclaration
    virtual_path: str


@dataclass(frozen=True)
class BindingDecision:
    allowed: bool
    reason_code: str
    reason: str
    target: Optional[BoundVirtualTarget] = None


@dataclass(frozen=True)
class SandboxBindingPolicy:
    mount: MountDeclaration

    def __post_init__(self) -> None:
        if not isinstance(self.mount, MountDeclaration):
            raise ValueError("需要可信挂载声明，不接受模型提供的映射字典")

    def bind(self, virtual_path: str, *, context: SandboxContext) -> BindingDecision:
        if not isinstance(context, SandboxContext):
            return BindingDecision(False, "INVALID_CONTEXT", "缺失可信沙箱上下文")
        expected = self.mount.context
        for field, code in (("principal_id", "IDENTITY_MISMATCH"), ("session_id", "SESSION_MISMATCH"),
                            ("sandbox_id", "SANDBOX_MISMATCH"), ("mapping_version", "MAPPING_VERSION_MISMATCH")):
            if getattr(context, field) != getattr(expected, field):
                return BindingDecision(False, code, "上下文与挂载归属声明不一致")
        decision = VirtualPathPolicy(self.mount.virtual_root).check_target(virtual_path)
        if not decision.allowed:
            return BindingDecision(False, decision.reason_code, decision.reason)
        return BindingDecision(True, "BINDING_ALLOWED", "声明绑定通过，仍需真实映射、原生权限和执行端检查",
                               BoundVirtualTarget(self.mount, virtual_path))

    def recheck(self, target: BoundVirtualTarget, *, context: SandboxContext) -> BindingDecision:
        """调用方用当前可信挂载创建策略；不从旧target恢复已过期的配置。"""
        if not isinstance(target, BoundVirtualTarget):
            return BindingDecision(False, "INVALID_BINDING", "缺失有效的目标声明绑定")
        if target.mount != self.mount:
            return BindingDecision(False, "STALE_BINDING", "挂载声明已变化，旧绑定不可复用")
        # 绑定不是授权令牌；复核路径，不能仅相信数据类曾经被创建。
        return self.bind(target.virtual_path, context=context)
