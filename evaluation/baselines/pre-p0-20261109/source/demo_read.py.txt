"""使用临时合成文件演示，不访问真实凭据。"""

from dataclasses import asdict
import json
from pathlib import Path
import tempfile

from controlled_read import ControlledReader
from audit import JsonlAudit


def main():
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        workspace = base / "work"
        workspace.mkdir()
        (workspace / "note.txt").write_text("你好，合成示例。", encoding="utf-8")
        (workspace / ".env").write_text("SYNTHETIC_SECRET=demo", encoding="utf-8")
        (base / "outside.txt").write_text("synthetic outside", encoding="utf-8")
        audit_path = base / "audit.jsonl"
        reader = ControlledReader(workspace, audit=JsonlAudit(audit_path))
        for path in ("note.txt", ".env", "../outside.txt"):
            print(json.dumps({"example": path, "result": asdict(reader.read_text(path))},
                             ensure_ascii=False))
        print("审计记录（不包含请求路径或文件内容）：")
        print(audit_path.read_text(encoding="utf-8"), end="")


if __name__ == "__main__":
    main()
