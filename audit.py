"""单进程 JSONL 审计：只接受固定字段，不记录请求参数或文件内容。"""

from datetime import datetime, timezone
import json
from pathlib import Path
from threading import Lock

from path_policy import PathInput


POLICY_VERSION = "guardrail-search-adapters-v4"


class JsonlAudit:
    def __init__(self, path: PathInput) -> None:
        self.path = Path(path).resolve()
        self._lock = Lock()

    def record(self, *, request_id: str, event: str, allowed: bool,
               reason_code: str, elapsed_ms: float, tool: str = "read_text") -> None:
        entry = {
            "schema_version": 1,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "request_id": request_id,
            "tool": tool,
            "event": event,
            "allowed": allowed,
            "reason_code": reason_code,
            "policy_version": POLICY_VERSION,
            "elapsed_ms": elapsed_ms,
        }
        line = json.dumps(entry, ensure_ascii=False, allow_nan=False) + "\n"
        # 父目录由部署者创建；错误向调用方传播，不静默忽略。
        # 只保证同一个实例的线程内串行写入，不提供多进程锁或防篡改保证。
        with self._lock:
            with open(self.path, "a", encoding="utf-8", newline="\n") as stream:
                if stream.write(line) != len(line):
                    raise OSError("审计日志写入不完整")
                stream.flush()
