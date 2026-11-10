"""虚拟POSIX路径的纯词法判定；不解析真实文件、挂载或符号链接。"""

from typing import Optional, Tuple

from path_policy import PathDecision


def _parts(raw: str, max_bytes: int) -> Optional[Tuple[str, ...]]:
    if not isinstance(raw, str) or not raw.startswith("/"):
        return None
    if any(ord(char) < 32 or ord(char) == 127 for char in raw) or "\\" in raw or ":" in raw:
        return None
    try:
        if len(raw.encode("utf-8")) > max_bytes:
            return None
    except UnicodeEncodeError:
        return None
    parts = tuple(raw.split("/")[1:])
    # 检查原始组件，不折叠空组件、点或上级组件，以免丢失原始敏感目标。
    if any(part in ("", ".", "..") for part in parts):
        return None
    return parts


def _sensitive(parts: Tuple[str, ...]) -> bool:
    return any(part.casefold() in (".env", ".ssh") or part.casefold().startswith(".env.")
               for part in parts)


class VirtualPathPolicy:
    def __init__(self, root: str = "/mnt/user-data/workspace", *, max_bytes: int = 4096) -> None:
        if type(max_bytes) is not int or max_bytes < 1:
            raise ValueError("虚拟路径字节上限必须是正整数")
        parts = _parts(root, max_bytes)
        if parts is None or _sensitive(parts):
            raise ValueError("虚拟根必须是非敏感、规范绝对路径，不能是全局根")
        self.root = root
        self.max_bytes = max_bytes
        self._root_parts = parts

    def check_target(self, requested_path: str) -> PathDecision:
        """仅判定原始虚拟目标；允许不代表存在、普通文件或真实路径安全。"""
        parts = _parts(requested_path, self.max_bytes)
        if parts is None:
            return PathDecision(False, "INVALID_VIRTUAL_PATH", "需要规范绝对POSIX路径；拒绝模糊组件、控制字符和超长输入")
        if parts[:len(self._root_parts)] != self._root_parts:
            return PathDecision(False, "OUTSIDE_VIRTUAL_ROOT", "虚拟目标不在配置的允许根内")
        if _sensitive(parts):
            return PathDecision(False, "SENSITIVE_PATH", "虚拟路径包含受保护的敏感名称")
        return PathDecision(True, "ALLOWED", "虚拟路径词法检查通过；仍需真实目标、权限与映射检查")
