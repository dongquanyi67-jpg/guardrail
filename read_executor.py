"""可信宿主读取执行接口；不是虚拟路径转换器或独立安全边界。"""

from pathlib import Path
from typing import Protocol


class ReadLimitExceeded(OSError):
    """可信执行器在读取端检测到预算溢出，未返回部分内容。"""


class ReadTargetInvalidated(OSError):
    """可信执行器发现已检查目标或实例绑定失效，调用方不得继续使用结果。"""


class ReadExecutor(Protocol):
    namespace: str

    def read_prefix(self, path: Path, *, limit: int) -> bytes:
        """读取至多limit字节；路径为已检查的本机绝对路径，I/O失败抛OSError。"""
        ...


class LocalReadExecutor:
    namespace = "host"

    def read_prefix(self, path: Path, *, limit: int) -> bytes:
        if not path.is_absolute():
            raise ValueError("执行器只接受本机绝对路径")
        if type(limit) is not int or limit < 1:
            raise ValueError("limit必须为正整数")
        with path.open("rb") as stream:
            return stream.read(limit)
