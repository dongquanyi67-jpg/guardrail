"""仅验证防伪运行入口；mock平台不是POSIX文件系统验证。"""

from contextlib import redirect_stderr
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent / "scripts"))
import run_posix_tests


class PlatformEntrypointTests(unittest.TestCase):
    def test_non_linux_cannot_write_posix_validation_result(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(run_posix_tests, "ROOT", root), \
                    patch.object(run_posix_tests.platform, "system", return_value="Windows"), \
                    patch.object(run_posix_tests, "require") as check, redirect_stderr(io.StringIO()):
                self.assertEqual(run_posix_tests.main(), 2)
            check.assert_not_called()
            self.assertFalse((root / "evaluation/results/posix_validation.json").exists())

    def test_missing_linux_lock_cannot_be_counted_as_success(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "runtime_versions.json").write_text(json.dumps({"base": {}}), encoding="utf-8")
            with patch.object(run_posix_tests, "ROOT", root), \
                    patch.object(run_posix_tests, "os", SimpleNamespace(name="posix")), \
                    patch.object(run_posix_tests.platform, "system", return_value="Linux"), \
                    patch.object(run_posix_tests, "require") as check, redirect_stderr(io.StringIO()):
                self.assertEqual(run_posix_tests.main(), 2)
            check.assert_not_called()
            self.assertFalse((root / "evaluation/results/posix_validation.json").exists())
