"""结构化命令纯判定；不执行进程，不解析任何 shell 语言。"""

from path_policy import PathDecision


class CommandPolicy:
    # 只是示例操作集合；即使允许，也不意味着已提供安全的命令执行器。
    ALLOWED_ARGV = frozenset({("git", "status", "--short"),
                              ("git", "diff", "--stat"),
                              ("python", "--version")})

    def check(self, argv) -> PathDecision:
        if (not isinstance(argv, (list, tuple)) or not argv or len(argv) > 16
                or any(not isinstance(arg, str) or not arg or len(arg) > 256
                       or any(ord(c) < 32 for c in arg) for arg in argv)):
            return PathDecision(False, "INVALID_COMMAND", "仅接受有限长度的非空字符串参数列表")
        if tuple(argv) not in self.ALLOWED_ARGV:
            return PathDecision(False, "COMMAND_NOT_ALLOWED", "参数组合不在明确允许集合中")
        return PathDecision(True, "ALLOWED", "参数组合符合示例允许集合；未执行命令")

    def check_shell(self, command, shell="unspecified") -> PathDecision:
        return PathDecision(False, "UNSUPPORTED_SHELL", "不支持原始 shell 字符串；请使用结构化参数接口")
