"""检查固定解释器及完整已安装依赖集合，不安装包、不读取凭据。"""

import argparse
from importlib import metadata
import json
from pathlib import Path
import platform
import re
import struct

ROOT = Path(__file__).resolve().parents[1]


def normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def locked_packages(path):
    expected = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if not re.fullmatch(r"[A-Za-z0-9_.-]+==[A-Za-z0-9_.+!-]+", line):
            raise ValueError("Only exact package==version pins are supported")
        name, version = line.split("==")
        name = normalize(name)
        if name in expected:
            raise ValueError("Duplicate dependency: " + name)
        expected[name] = version
    return expected


def compare(spec, runtime, expected, installed):
    errors = [key + ": expected " + str(spec[key]) + ", got " + str(runtime[key])
              for key in ("python_version", "implementation", "architecture_bits", "system")
              if spec[key] != runtime[key]]
    for name, version in expected.items():
        if installed.get(name) != version:
            errors.append(name + ": expected " + version + ", got " + str(installed.get(name)))
    errors.extend("Unpinned dependency: " + name for name in sorted(set(installed) - set(expected)))
    return errors


def check(profile):
    specs = json.loads((ROOT / "runtime_versions.json").read_text(encoding="utf-8"))
    if profile not in specs:
        raise ValueError("Environment profile is not configured/verified: " + profile)
    spec = specs[profile]
    installed = {normalize(d.metadata["Name"]): d.version for d in metadata.distributions() if d.metadata["Name"]}
    runtime = {"python_version": platform.python_version(), "implementation": platform.python_implementation(),
               "architecture_bits": struct.calcsize("P") * 8, "system": platform.system()}
    expected = locked_packages(ROOT / spec["requirements"])
    errors = compare(spec, runtime, expected, installed)
    return {"profile": profile, "runtime": runtime, "installed_packages": dict(sorted(installed.items())),
            "successful": not errors, "errors": errors}


def require(profile):
    result = check(profile)
    if not result["successful"]:
        raise SystemExit("Pinned environment mismatch:\n" + "\n".join(result["errors"]))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", choices=("base", "integration", "posix_base", "gateway"), required=True)
    args = parser.parse_args()
    try:
        result = check(args.profile)
    except ValueError as exc:
        print(str(exc))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["successful"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
