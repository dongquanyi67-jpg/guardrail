"""真实host-backed LocalSandbox搜索：复用有界宿主遍历，不透传原生grep。"""

from dataclasses import dataclass
from time import perf_counter
from typing import Optional
from uuid import uuid4

from controlled_read import ControlledReader
from controlled_search import ControlledSearcher, SearchResult
from deerflow_local_read import DeerFlowLocalReader, _DownloadExecutor
from path_policy import PathDecision


@dataclass
class LocalProviderSearchResult(SearchResult):
    search_request_id: Optional[str] = None


class DeerFlowLocalSearcher:
    def __init__(self, reader: DeerFlowLocalReader, *, directory_guard,
                 max_depth=3, max_files=100, max_entries=500, max_matches=100, max_output_bytes=16384):
        if not isinstance(reader, DeerFlowLocalReader) or not callable(directory_guard):
            raise ValueError("需要真实本地读取桥和可信逐目录权限检查")
        self.reader, self.directory_guard = reader, directory_guard
        self._host_reader = ControlledReader(reader.root, max_bytes=reader.max_bytes, audit=reader.audit,
                                             executor=_DownloadExecutor(reader))
        self._limits = dict(max_depth=max_depth, max_files=max_files, max_entries=max_entries,
                            max_matches=max_matches, max_output_bytes=max_output_bytes)
        ControlledSearcher(self._host_reader, **self._limits)  # 配置错误在构造时暴露。

    def search(self, query, *, context, current_mount) -> LocalProviderSearchResult:
        started, request_id = perf_counter(), uuid4().hex

        def record(event, allowed, code):
            self.reader.audit.record(request_id=request_id, tool="local_provider_search", event=event,
                                     allowed=allowed, reason_code=code, elapsed_ms=(perf_counter() - started) * 1000)

        bound = self.reader.binding.bind(self.reader.mount.virtual_root, context=context)
        code, reason, allowed = bound.reason_code, bound.reason, bound.allowed
        if current_mount != self.reader.mount:
            allowed, code, reason = False, "STALE_BINDING", "当前挂载声明已变化，须重建搜索桥"
        try:
            record("decision", allowed, code)
        except OSError:
            return LocalProviderSearchResult(False, "AUDIT_ERROR", "搜索桥前置审计失败", request_id)
        if not allowed:
            return LocalProviderSearchResult(False, code, reason, request_id)

        def check_access(path, directory):
            virtual = self.reader.virtual_for_host(path)
            target = self.reader.binding.bind(virtual, context=context)
            if not target.allowed:
                return PathDecision(False, target.reason_code, target.reason)
            # 真实映射/实例失效是整次搜索错误，不能仅跳过后伪装正常完成。
            resolved = self.reader._resolve(virtual)
            if resolved != path:
                raise OSError("执行目标已变化")
            guard = self.directory_guard if directory else self.reader.native_guard
            native = guard(target.target, resolved)
            if not isinstance(native, PathDecision) or type(native.allowed) is not bool:
                raise OSError("原生权限返回契约无效")
            return native

        child = ControlledSearcher(self._host_reader, access_guard=check_access, **self._limits).search(query)
        result = LocalProviderSearchResult(child.ok, child.reason_code, child.reason, request_id,
                                           matches=child.matches, files_checked=child.files_checked,
                                           skipped=child.skipped, truncated=child.truncated,
                                           search_request_id=child.request_id)
        try:
            record("result", result.ok, result.reason_code)
        except OSError:
            result.ok = False
            result.reason_code, result.reason = "AUDIT_ERROR", "搜索桥结果审计失败，不返回匹配"
            result.matches.clear()
        return result
