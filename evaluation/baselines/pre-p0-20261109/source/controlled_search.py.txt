"""有界的字面文本搜索：不跟随链接，不解析正则表达式。"""

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import stat
from time import perf_counter
from typing import Callable, List, Optional
from uuid import uuid4

from controlled_read import ControlledReader
from path_policy import PathDecision
from search_policy import check_query


@dataclass(frozen=True)
class SearchMatch:
    path: str
    line_number: int
    text: str


@dataclass
class SearchResult:
    ok: bool
    reason_code: str
    reason: str
    request_id: str
    matches: List[SearchMatch] = field(default_factory=list)
    files_checked: int = 0
    skipped: int = 0
    truncated: bool = False


def _is_link_or_reparse(path: Path) -> bool:
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


class ControlledSearcher:
    def __init__(self, reader: ControlledReader, *, max_depth: int = 3,
                 max_files: int = 100, max_entries: int = 500,
                 max_matches: int = 100, max_output_bytes: int = 16 * 1024,
                 access_guard: Optional[Callable[[Path, bool], PathDecision]] = None) -> None:
        for name, value in (("max_depth", max_depth), ("max_files", max_files),
                            ("max_entries", max_entries), ("max_matches", max_matches),
                            ("max_output_bytes", max_output_bytes)):
            if type(value) is not int or value < (0 if name == "max_depth" else 1):
                raise ValueError("搜索限制必须是有效整数: " + name)
        self.reader = reader
        self.max_depth = max_depth
        self.max_files = max_files
        self.max_entries = max_entries
        self.max_matches = max_matches
        self.max_output_bytes = max_output_bytes
        if access_guard is not None and not callable(access_guard):
            raise ValueError("access_guard 必须可调用")
        self.access_guard = access_guard

    def search(self, query: str) -> SearchResult:
        """只搜索配置的整个工作目录；区分大小写的非空字面子串。"""
        started = perf_counter()
        result = SearchResult(False, "INVALID_QUERY", "查询须为不含空字节的非空文本，至多1024 UTF-8字节", uuid4().hex)

        def log(event, allowed, code):
            self.reader.audit.record(request_id=result.request_id, tool="search_text",
                                     event=event, allowed=allowed, reason_code=code,
                                     elapsed_ms=(perf_counter() - started) * 1000)

        valid = check_query(query).allowed
        root = self.reader.policy.workspace
        decision = self.reader.policy.check_directory(root) if valid else None
        code = decision.reason_code if decision else "INVALID_QUERY"
        allowed = bool(decision and decision.allowed)
        try:
            log("decision", allowed, code)
        except OSError:
            result.reason_code, result.reason = "AUDIT_ERROR", "搜索前审计失败"
            return result
        if not allowed:
            if decision:
                result.reason_code, result.reason = decision.reason_code, decision.reason
            return result

        entries_seen = 0
        output_bytes = 0

        def check_access(path, directory):
            if self.access_guard is None:
                return True
            native = self.access_guard(path, directory)
            # 不写路径、查询或原生异常文本；所有逐项事件关联本次搜索请求号。
            log("access_decision", native.allowed, native.reason_code)
            return native.allowed

        def walk(directory, depth):
            nonlocal entries_seen, output_bytes
            # 每个目录在进入时重新检查；仍不能消除随后发生的替换竞态。
            if _is_link_or_reparse(directory):
                result.skipped += 1
                return False
            if not self.reader.policy.check_directory(directory).allowed:
                result.skipped += 1
                return False
            if not check_access(directory, True):
                result.skipped += 1
                return False
            with os.scandir(directory) as entries:
                for entry in entries:
                    if entries_seen >= self.max_entries:
                        result.truncated = True
                        return True
                    entries_seen += 1
                    path = Path(entry.path)
                    if _is_link_or_reparse(path):
                        result.skipped += 1
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        if depth >= self.max_depth:
                            result.truncated = True
                        elif walk(path, depth + 1):
                            return True
                        continue
                    if not entry.is_file(follow_symlinks=False):
                        result.skipped += 1
                        continue
                    if result.files_checked >= self.max_files:
                        result.truncated = True
                        return True
                    result.files_checked += 1
                    if not check_access(path, False):
                        result.skipped += 1
                        continue
                    read = self.reader.read_text(path)
                    if read.reason_code == "AUDIT_ERROR":
                        raise OSError("逐文件审计失败")
                    if not read.ok:
                        result.skipped += 1
                        continue
                    for number, line in enumerate(read.content.splitlines(), 1):
                        if query not in line:
                            continue
                        match = SearchMatch(path.relative_to(root).as_posix(), number, line)
                        # 限制匹配记录的 JSON 字节和；不包含外层响应和逗号等封装。
                        size = len(json.dumps(match.__dict__, ensure_ascii=False).encode("utf-8"))
                        if len(result.matches) >= self.max_matches or output_bytes + size > self.max_output_bytes:
                            result.truncated = True
                            return True
                        result.matches.append(match)
                        output_bytes += size
            return False

        try:
            walk(root, 0)
            result.ok = True
            result.reason_code = "SEARCH_PARTIAL" if result.truncated or result.skipped else "SEARCH_OK"
            result.reason = "搜索完成；部分目标跳过或达到限制" if result.reason_code == "SEARCH_PARTIAL" else "搜索完成"
        except OSError:
            result.reason_code, result.reason = "SEARCH_ERROR", "遍历或逐文件审计失败，不返回已有匹配"
            result.matches.clear()
        try:
            log("result", result.ok, result.reason_code)
        except OSError:
            result.ok = False
            result.reason_code, result.reason = "AUDIT_ERROR", "搜索结果审计失败，不返回匹配"
            result.matches.clear()
        return result
