"""搜索参数纯判定：固定工作目录、有限的字面查询。"""

from pathlib import Path

from path_policy import PathDecision, PathPolicy


def check_query(query) -> PathDecision:
    valid = isinstance(query, str) and bool(query) and "\x00" not in query
    try:
        valid = valid and len(query.encode("utf-8")) <= 1024
    except UnicodeEncodeError:
        valid = False
    if not valid:
        return PathDecision(False, "INVALID_QUERY", "查询须为不含空字节的非空文本，至多1024 UTF-8字节")
    return PathDecision(True, "ALLOWED", "查询符合字面文本搜索约束")


class SearchPolicy:
    def __init__(self, paths: PathPolicy) -> None:
        self.paths = paths

    def check_root(self, root) -> PathDecision:
        decision = self.paths.check_directory(root)
        if not decision.allowed:
            return decision
        path = Path(root)
        candidate = path if path.is_absolute() else self.paths.workspace / path
        try:
            if candidate.resolve(strict=True) != self.paths.workspace:
                return PathDecision(False, "UNSUPPORTED_SEARCH_ROOT", "当前搜索只支持配置的整个工作目录")
        except (OSError, RuntimeError, ValueError):
            return PathDecision(False, "INVALID_PATH", "搜索根目录无法解析")
        return PathDecision(True, "ALLOWED", "搜索范围限定为配置的工作目录")

    def check(self, query, root) -> PathDecision:
        decision = check_query(query)
        return self.check_root(root) if decision.allowed else decision
