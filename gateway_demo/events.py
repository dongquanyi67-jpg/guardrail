import json
import os
from pathlib import Path
from threading import Lock
from uuid import uuid4

BOOT_ID = uuid4().hex
_lock = Lock()


def emit(event, **fields):
    from deerflow.trace_context import get_current_trace_id
    record = dict(event=event, boot_id=BOOT_ID, trace_id=get_current_trace_id(), **fields)
    path = Path(os.environ["GUARDRAIL_GATEWAY_HOME"]) / "events.jsonl"
    with _lock, path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(record, ensure_ascii=False) + "\n")
