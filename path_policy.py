"""独立的读取路径策略；不是沙箱，也不消除检查与读取之间的竞态。"""

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Union


PathInput = Union[str, Path]


@dataclass(frozen=True)
class PathDecision:
    allowed: bool
    reason_code: str
    reason: str


def _is_sensitive(path: Path) -> bool:
    # 保守地忽略大小写，并保护 .env.local 等环境配置变体。
    return any(
        part.casefold() in {".env", ".ssh"}
        or part.casefold().startswith(".env.")
        for part in path.parts
    )


def _is_within(path: Path, root: Path) -> bool:
    # 按路径组件比较，避免 /work-other 被误当成 /work 的子路径。
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


class PathPolicy:
    def __init__(self, workspace: PathInput) -> None:
        # 配置错误应在初始化时暴露，而不是静默扩大可访问范围。
        self.workspace = Path(workspace).resolve(strict=True)
        if not self.workspace.is_dir():
            raise ValueError("工作目录必须是已存在的目录")

    def check_read(self, requested_path: PathInput) -> PathDecision:
        """检查已有普通文件；相对路径始终相对于配置的工作目录。

        本方法不读取文件。返回允许后，文件系统仍可能发生变化，
        因而调用方不能把这个判定当成原子读取或操作系统隔离保证。
        """
        return self._check(requested_path, directory=False)

    def check_directory(self, requested_path: PathInput) -> PathDecision:
        """目录遍历前检查；允许目录不代表允许其中文件。"""
        return self._check(requested_path, directory=True)

    def _check(self, requested_path: PathInput, *, directory: bool) -> PathDecision:
        try:
            if not isinstance(requested_path, (str, Path)):
                return PathDecision(False, "INVALID_PATH", "路径必须是字符串或本机 Path")
            raw = str(requested_path)
            if not raw or "\x00" in raw:
                return PathDecision(False, "INVALID_PATH", "路径不能为空或包含空字节")
            path = Path(requested_path)
            if os.name == "nt":
                # 第一版只支持本地盘符绝对路径和普通相对路径。
                if (path.drive.startswith("\\\\")
                        or bool(path.drive) != bool(path.root)):
                    return PathDecision(False, "INVALID_PATH", "不支持 UNC、设备路径或不完整的盘符路径")
                components = path.parts[1:] if path.anchor else path.parts
                if any(
                    Path(part).is_reserved() or ":" in part or any(c in part for c in '<>"|?*')
                    or any(ord(c) < 32 for c in part)
                    or (part not in (".", "..") and part.endswith((".", " ")))
                    for part in components
                ):
                    return PathDecision(False, "INVALID_PATH", "不支持 Windows 特殊名称、备用数据流或模糊路径组件")
            candidate = path if path.is_absolute() else self.workspace / path
            if _is_sensitive(candidate):
                return PathDecision(False, "SENSITIVE_PATH", "请求路径包含受保护的敏感名称")

            # 非严格解析先检查边界，使不存在的越界目标也被拒绝。
            resolved = candidate.resolve(strict=False)
            if not _is_within(resolved, self.workspace):
                return PathDecision(False, "OUTSIDE_WORKSPACE", "真实路径位于工作目录之外")
            if _is_sensitive(resolved):
                return PathDecision(False, "SENSITIVE_PATH", "真实路径包含受保护的敏感名称")

            resolved = candidate.resolve(strict=True)
            if not _is_within(resolved, self.workspace):
                return PathDecision(False, "OUTSIDE_WORKSPACE", "真实路径位于工作目录之外")
            if _is_sensitive(resolved):
                return PathDecision(False, "SENSITIVE_PATH", "真实路径包含受保护的敏感名称")
            if directory:
                if not resolved.is_dir():
                    return PathDecision(False, "NOT_DIRECTORY", "目标不是目录")
                return PathDecision(True, "ALLOWED", "目标是工作目录内的非敏感目录")
            if not resolved.is_file():
                return PathDecision(False, "NOT_FILE", "目标不是普通文件")
            return PathDecision(True, "ALLOWED", "目标是工作目录内的非敏感普通文件")
        except FileNotFoundError:
            return PathDecision(False, "NOT_FOUND", "目标或路径组件不存在")
        except (OSError, RuntimeError, ValueError, TypeError):
            return PathDecision(False, "INVALID_PATH", "路径无效、无法解析或无法访问")
