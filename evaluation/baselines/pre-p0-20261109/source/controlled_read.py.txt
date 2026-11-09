"""带审计的受控文本读取；不能替代沙箱或消除 TOCTOU。"""

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Optional
from time import perf_counter
from uuid import uuid4

from audit import JsonlAudit

from path_policy import PathInput, PathPolicy


@dataclass(frozen=True)
class ReadResult:
    # ok 表示整个读取成功，与“路径策略允许”不是同一件事。
    ok: bool
    reason_code: str
    reason: str
    content: Optional[str] = None
    request_id: str = ""


class ControlledReader:
    def __init__(self, workspace: PathInput, max_bytes: int = 64 * 1024,
                 *, audit: JsonlAudit) -> None:
        if type(max_bytes) is not int or max_bytes <= 0:
            raise ValueError("max_bytes 必须是正整数")
        self.policy = PathPolicy(workspace)
        self.max_bytes = max_bytes
        try:
            audit.path.relative_to(self.policy.workspace)
        except ValueError:
            pass
        else:
            raise ValueError("审计日志必须放在可读取工作目录之外")
        self.audit = audit

    def read_text(self, requested_path: PathInput) -> ReadResult:
        started = perf_counter()
        request_id = uuid4().hex
        decision = self.policy.check_read(requested_path)
        def record(event, allowed, code):
            self.audit.record(request_id=request_id, event=event, allowed=allowed,
                              reason_code=code, elapsed_ms=(perf_counter() - started) * 1000)

        try:
            record("decision", decision.allowed, decision.reason_code)
        except OSError:
            return ReadResult(False, "AUDIT_ERROR", "读取前审计失败，未读取目标文件",
                              request_id=request_id)
        if not decision.allowed:
            return ReadResult(False, decision.reason_code, decision.reason, request_id=request_id)

        result = self._read_allowed(requested_path)
        try:
            record("result", result.ok, result.reason_code)
        except OSError:
            return ReadResult(False, "AUDIT_ERROR", "读取结果审计失败，不返回文件内容",
                              request_id=request_id)
        return replace(result, request_id=request_id)

    def _read_allowed(self, requested_path: PathInput) -> ReadResult:

        path = Path(requested_path)
        # 使用与策略相同的本机 Path 语义与固定工作目录，不依赖当前运行目录。
        candidate = path if path.is_absolute() else self.policy.workspace / path
        try:
            with candidate.open("rb") as stream:
                # 多读一个字节判断超限，不使用无限制 read()，也不只依赖 stat 大小。
                data = stream.read(self.max_bytes + 1)
        except OSError:
            # 不在返回值中泄漏底层异常里的完整路径等细节。
            return ReadResult(False, "READ_ERROR", "路径允许，但打开或读取文件失败")

        if len(data) > self.max_bytes:
            return ReadResult(False, "TOO_LARGE", "文件超过读取字节上限，不返回部分内容")
        if b"\x00" in data:
            return ReadResult(False, "UNSUPPORTED_CONTENT", "不支持含空字节的内容")
        try:
            text = data.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            return ReadResult(False, "INVALID_ENCODING", "仅支持严格 UTF-8 文本")
        return ReadResult(True, "READ_OK", "文本读取成功", text)
