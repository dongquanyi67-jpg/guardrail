from dataclasses import asdict
import json
from pathlib import Path
import tempfile

from audit import JsonlAudit
from controlled_read import ControlledReader
from controlled_search import ControlledSearcher


def main():
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        root = base / "work"
        root.mkdir()
        (root / "notes.txt").write_text("marker NORMAL_SYNTHETIC", encoding="utf-8")
        (root / ".env").write_text("marker SECRET_SYNTHETIC", encoding="utf-8")
        reader = ControlledReader(root, audit=JsonlAudit(base / "audit.jsonl"))
        print("直接读取敏感文件：", reader.read_text(".env").reason_code)
        result = ControlledSearcher(reader).search("marker")
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
