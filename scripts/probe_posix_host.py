"""只读本机Linux环境探测；不安装WSL、不启动容器或连接远程主机。"""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evidence import command_line, snapshot


def main():
    inventory = {"native_linux": os.name == "posix" and platform.system() == "Linux",
                 "wsl_present": bool(shutil.which("wsl.exe")),
                 "docker_present": bool(shutil.which("docker")),
                 "podman_present": bool(shutil.which("podman"))}
    if os.name == "nt" and inventory["wsl_present"]:
        try:
            process = subprocess.run([shutil.which("wsl.exe"), "--list", "--verbose"], input=b"",
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=15)
            encoding = "utf-16-le" if b"\x00" in process.stdout else "utf-8"
            inventory["wsl_inventory"] = {"returncode": process.returncode,
                                          "output": process.stdout.decode(encoding, errors="replace").strip()}
        except (OSError, subprocess.TimeoutExpired) as exc:
            inventory["wsl_inventory"] = {"probe_error": type(exc).__name__}
    output = {"timestamp_utc": datetime.now(timezone.utc).isoformat(), "command": command_line(),
              "evidence": snapshot(), "inventory": inventory, "posix_tests_executed": False,
              "status": "native_environment_needs_version_lock" if inventory["native_linux"] else "pending_linux_environment",
              "user_scope": "prepare tests and instructions only; native execution deferred",
              "changes_to_system": False}
    destination = ROOT / "evaluation/results/posix_preflight.json"
    destination.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
