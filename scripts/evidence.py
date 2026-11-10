"""本仓库证据标识；只摘要指定源码目录，不读取秘密或环境变量。"""

import hashlib
import json
from pathlib import Path
import platform
import subprocess
import shutil
import sys


ROOT = Path(__file__).resolve().parents[1]


def content_digest(data):
    # Git/editor newline conversion must not change a text source identity.
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def git_executable():
    return shutil.which("git") or ("D:/Git/cmd/git.exe" if platform.system() == "Windows" else "git")


def command_line():
    def relative(path):
        try:
            return Path(path).resolve().relative_to(ROOT).as_posix()
        except ValueError:
            return Path(path).name
    flags = ["-X", "utf8"] if sys.flags.utf8_mode else []
    if sys._xoptions.get("faulthandler"):
        flags += ["-X", "faulthandler"]
    flags += ["-v"] * sys.flags.verbose
    return [relative(sys.executable)] + flags + [relative(sys.argv[0])] + sys.argv[1:]


def snapshot():
    files = list(ROOT.glob("*.py"))
    for directory in ("scripts", "integration", "gateway_demo", "gateway_tests"):
        files.extend((ROOT / directory).glob("*.py"))
    files.extend((ROOT / "scripts").glob("*.ps1"))
    files.extend(ROOT.glob("requirements-posix-*.lock.txt"))
    for name in ("framework_versions.json", "runtime_versions.json", "requirements-base.lock.txt",
                 "requirements-integration.lock.txt", "requirements-gateway.lock.txt", "gateway_versions.json",
                 "examples/gateway.demo.json", "examples/gateway.extensions.json",
                 ".gitattributes", "evaluation/p0_findings.json"):
        if (ROOT / name).exists():
            files.append(ROOT / name)
    hashes = {p.relative_to(ROOT).as_posix(): content_digest(p.read_bytes())
              for p in sorted(files)}
    aggregate = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    git = git_executable()
    try:
        head = subprocess.check_output([git, "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        dirty = bool(subprocess.check_output([git, "-C", str(ROOT), "status", "--porcelain"], text=True).strip())
    except (OSError, subprocess.CalledProcessError):
        head, dirty = None, None
    return {"fingerprint_format": "sha256-lf-v2", "python": platform.python_version(), "platform": platform.system(),
            "git_head": head, "dirty_worktree": dirty,
            "source_sha256": aggregate, "files_sha256": hashes}
