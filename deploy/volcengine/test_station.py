"""Offline checks for release commands. Docker and the server host are never contacted."""
from __future__ import annotations

from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import station


class TestStation(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="station-ci-")))
        self.enterContext(mock.patch.dict(os.environ, {"PROXY_HOME": str(self.home)}, clear=True))
        self.stdout = self.enterContext(redirect_stdout(io.StringIO()))
        self.process = self.enterContext(mock.patch.object(subprocess, "run"))
        self.process.return_value = subprocess.CompletedProcess([], 0, stdout="")
        self.command("init", "--admin-ips", "192.0.2.11,2001:db8::/48", "--project", "station_demo")
        self.assertFalse(self.process.called)

    def command(self, *args):
        with mock.patch.object(sys, "argv", ["station.py", *args]):
            station.main()

    def calls(self):
        return [entry.args[0][6:] for entry in self.process.call_args_list]

    def test_secret_file_is_private_and_never_overwritten(self):
        config = self.home / "shared" / "backend.env"
        self.assertTrue(config.is_file())
        if os.name == "posix":
            self.assertEqual(config.stat().st_mode & 0o077, 0)
        self.assertNotIn("KEY=", self.stdout.getvalue())
        original = config.stat().st_mtime_ns
        with self.assertRaisesRegex(ValueError, "原配置"):
            self.command("init")
        self.assertEqual(original, config.stat().st_mtime_ns)
        (self.home / "data" / "avatar_proxy.db").touch()
        with self.assertRaisesRegex(ValueError, "已有数据"):
            self.command("init")
        with self.assertRaisesRegex(ValueError, "项目标识"):
            station.generate_environment(self.home / "other", "", "a\nb")
        with self.assertRaises(ValueError):
            station.generate_environment(self.home / "other", "192.0.2.11/24", "")
        self.assertFalse((self.home / "other").exists())

    def test_project_key_uses_interactive_api_only(self):
        with mock.patch.object(sys.stdin, "isatty", return_value=False):
            with self.assertRaisesRegex(ValueError, "交互终端"):
                self.command("project-key")
        with mock.patch.object(sys.stdin, "isatty", return_value=True), mock.patch.object(
            sys.stdout, "isatty", return_value=True
        ):
            self.command("project-key")
        self.assertEqual(self.calls()[-1], ["exec", "api", "python", "-m", "app.volcengine_cli"])

    def test_preflight_cannot_boot_or_change_services(self):
        self.command("config")
        self.assertEqual(self.calls(), [["config", "--quiet"]])
        self.command("check", "--require-workspace")
        self.assertEqual(self.calls()[-1], [
            "run", "--rm", "--no-deps", "-T", "api", "python", "-m", "scripts.platform_setup",
            "--production", "--require-workspace",
        ])
        for invocation in self.process.call_args_list:
            self.assertEqual(invocation.args[0][:5], ["docker", "compose", "-p", "avatar-proxy", "-f"])
            self.assertEqual(invocation.kwargs["env"]["COMPOSE_DISABLE_ENV_FILE"], "1")
            self.assertEqual(invocation.kwargs["env"]["PROXY_HOME"], str(self.home.resolve()))
        with mock.patch.dict(os.environ, {"PUBLIC_BASE_URL": "https://other.example"}):
            with self.assertRaisesRegex(ValueError, "证书"):
                self.command("build")
        with self.assertRaisesRegex(ValueError, "交互终端"):
            self.command("owner")

    def test_migration_excludes_running_service_and_wrong_volume(self):
        with self.assertRaisesRegex(ValueError, "未执行初始化"):
            self.command("prepare", "--existing")
        (self.home / "data" / "marker").touch()
        with self.assertRaisesRegex(ValueError, "目录非空"):
            self.command("prepare")
        (self.home / "data" / "avatar_proxy.db").touch()
        self.process.return_value.stdout = "running-api"
        with self.assertRaisesRegex(ValueError, "停止旧 API"):
            self.command("prepare", "--existing")
        self.assertFalse(any("run" in command for command in self.calls()))
        self.process.return_value.stdout = ""
        self.command("prepare", "--existing")
        self.assertIn("--prepare", self.calls()[-1])
        self.assertFalse(any("root" in command for command in self.calls()))

    def test_fresh_mount_and_start_have_distinct_steps(self):
        self.command("prepare")
        self.assertTrue(any("root" in command for command in self.calls()))
        self.assertIn("--prepare", self.calls()[-1])
        self.assertFalse(any("up" in command for command in self.calls()))
        self.process.reset_mock()
        real_is_file = Path.is_file
        for valid in (False, True):
            def certificate(path):
                if path.name in {"privkey.pem", "fullchain.pem"}:
                    return valid
                return real_is_file(path)

            with mock.patch.object(Path, "is_file", certificate):
                if valid:
                    self.command("start")
                else:
                    with self.assertRaisesRegex(ValueError, "证书"):
                        self.command("start")
                    self.assertFalse(any("up" in command for command in self.calls()))
        commands = self.calls()
        self.assertIn("--production", commands[-3])
        self.assertNotIn("--prepare", commands[-3])
        self.assertIn("--no-build", commands[-2])
        self.assertIn("--wait", commands[-2])
        self.assertEqual(commands[-1], ["exec", "-T", "api-gateway", "nginx", "-t"])


if __name__ == "__main__":
    unittest.main()
