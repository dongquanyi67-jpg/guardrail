"""Prepare pinned native Gateway in a NEW isolated Windows Python3.12.4 environment."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evidence import git_executable


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=ROOT / ".local/gateway-env")
    parser.add_argument("--proxy")
    args = parser.parse_args()
    if platform.system() != "Windows" or platform.python_version() != "3.12.4":
        raise SystemExit("This verified profile requires Windows CPython3.12.4; do not reuse it as a Linux lock")
    target = args.env_dir.resolve()
    if not target.is_relative_to(ROOT) or target.exists():
        raise SystemExit("Environment must be a NEW directory inside this repository; existing environments are not modified")
    upstream = ROOT / ".upstream/deer-flow"
    versions = json.loads((ROOT / "framework_versions.json").read_text(encoding="utf-8"))["deerflow"]
    git = [git_executable()]
    if args.proxy:
        git += ["-c", "http.proxy=" + args.proxy, "-c", "http.version=HTTP/1.1"]
    def run(command, **kwargs):
        subprocess.run(command, check=True, **kwargs)
    if not upstream.exists():
        upstream.parent.mkdir(parents=True, exist_ok=True)
        run(git + ["init", str(upstream)])
        run(git + ["-C", str(upstream), "remote", "add", "origin", versions["repository"]])
        run(git + ["-C", str(upstream), "fetch", "--filter=blob:none", "origin", versions["commit"]])
        run(git + ["-C", str(upstream), "sparse-checkout", "init", "--cone"])
        run(git + ["-C", str(upstream), "checkout", "--detach", versions["commit"]])
    commit = subprocess.check_output(git + ["-C", str(upstream), "rev-parse", "HEAD"], text=True).strip()
    dirty = subprocess.check_output(git + ["-C", str(upstream), "status", "--porcelain"], text=True).strip()
    if commit != versions["commit"] or dirty:
        raise SystemExit("Existing upstream checkout must be clean and at the pinned commit")
    run(git + ["-C", str(upstream), "sparse-checkout", "add", "backend/app", "backend/scripts",
               "backend/packages/harness", "backend/packages/extension-api"])
    venv.EnvBuilder(with_pip=True).create(target)
    python = target / "Scripts/python.exe"
    pip = [str(python), "-m", "pip", "install", "--disable-pip-version-check"]
    if args.proxy:
        pip += ["--proxy", args.proxy]
    run(pip + ["uv==0.13.7"])
    env = dict(os.environ)
    if args.proxy:
        env.update(HTTPS_PROXY=args.proxy, HTTP_PROXY=args.proxy)
    # Sync the complete installed-set lock, retaining upstream's documented websockets override.
    run([str(target / "Scripts/uv.exe"), "--cache-dir", str(ROOT / ".local/uv-cache"), "pip", "sync",
         "--python", str(python), str(ROOT / "requirements-gateway.lock.txt")], env=env)
    run([str(python), "-X", "utf8", str(ROOT / "scripts/check_environment.py"), "--profile", "gateway"])
    print("Gateway environment ready:", target.relative_to(ROOT))


if __name__ == "__main__":
    main()
