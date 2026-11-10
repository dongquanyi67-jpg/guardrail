"""Synthetic HTTP test host. Starts the native app, never replaces routes or run assembly."""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
from uuid import uuid4

import httpx


class GatewayHost:
    def __init__(self, root, home):
        self.root, self.home = Path(root), Path(home)
        self.home.mkdir(parents=True, exist_ok=False)
        (self.home / "skills").mkdir()
        # Inherit only OS launch essentials, never personal model, auth, tracing or proxy configuration.
        essentials = {"SYSTEMROOT", "WINDIR", "PATH", "PATHEXT", "COMSPEC", "PROGRAMDATA"}
        env = {key: value for key, value in os.environ.items() if key.upper() in essentials}
        (self.home / "tmp").mkdir()
        paths = [self.root, self.root / ".upstream/deer-flow/backend", self.root / ".upstream/deer-flow/backend/packages/harness",
                 self.root / ".upstream/deer-flow/backend/packages/extension-api"]
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        env.update(PYTHONPATH=os.pathsep.join(map(str, paths)), PYTHON_DOTENV_DISABLED="1",
                   DEER_FLOW_HOME=str(self.home / "runtime"), GUARDRAIL_GATEWAY_HOME=str(self.home),
                   DEER_FLOW_CONFIG_PATH=str(self.root / "examples/gateway.demo.json"),
                   DEER_FLOW_EXTENSIONS_CONFIG_PATH=str(self.root / "examples/gateway.extensions.json"),
                   GATEWAY_DEMO_DATABASE=str(self.home / "database"), GATEWAY_DEMO_SKILLS=str(self.home / "skills"),
                   AUTH_JWT_SECRET=secrets.token_urlsafe(40), GATEWAY_HOST="127.0.0.1", GATEWAY_PORT=str(self.port))
        env.update(TEMP=str(self.home / "tmp"), TMP=str(self.home / "tmp"))
        self.env = env
        self.base_url = "http://127.0.0.1:" + str(self.port)
        self.process = None
        self.http_records = []
        self.stop_records = []
        self.generation = 0

    def start(self):
        stop = self.home / "stop"
        if stop.exists():
            stop.unlink()
        self.generation += 1
        self.log = (self.home / ("server-{}.log".format(self.generation))).open("w", encoding="utf-8")
        self.process = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "gateway_demo.serve"],
            cwd=self.root, env=self.env, stdout=self.log, stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError("Native Gateway exited during startup; inspect private server log")
            try:
                with httpx.Client(base_url=self.base_url, trust_env=False, timeout=1) as client:
                    if client.get("/health/ready").status_code == 200:
                        return
            except httpx.HTTPError:
                pass
            time.sleep(.2)
        raise RuntimeError("Native Gateway readiness timeout; inspect private server log")

    def stop(self):
        if self.process is None:
            return
        (self.home / "stop").touch()
        forced = False
        try:
            code = self.process.wait(timeout=25)
        except subprocess.TimeoutExpired:
            forced = True
            self.process.kill()
            code = self.process.wait(timeout=10)
        self.stop_records.append(dict(exit_code=code, forced=forced))
        self.log.close()
        self.process = None
        if forced or code != 0:
            raise RuntimeError("Gateway did not complete graceful teardown")

    def client(self):
        return httpx.Client(base_url=self.base_url, trust_env=False, timeout=35)

    def request(self, client, method, path, **kwargs):
        trace = uuid4().hex
        headers = {"X-Trace-Id": trace}
        csrf = client.cookies.get("csrf_token")
        if csrf:
            headers["X-CSRF-Token"] = csrf
        response = client.request(method, path, headers=headers, **kwargs)
        self.http_records.append(dict(method=method, trace_id=trace, status=response.status_code,
                                      response_trace_id=response.headers.get("X-Trace-Id")))
        return response

    def events(self):
        path = self.home / "events.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def downloads(self):
        return sum(event["event"] == "provider_download" for event in self.events())

    def fixture(self, user_id, thread_id, marker):
        from deerflow.config.paths import Paths
        path = Paths(self.home / "runtime").sandbox_work_dir(thread_id, user_id=user_id)
        path.mkdir(parents=True, exist_ok=True)
        (path / "note.txt").write_text("marker " + marker, encoding="utf-8")
        (path / ".env").write_text("marker SECRET_ENV_SYNTHETIC", encoding="utf-8")
        (path / ".env.example").write_text("marker SECRET_EXAMPLE_SYNTHETIC", encoding="utf-8")
        (path / ".ssh").mkdir(exist_ok=True)
        (path / ".ssh/key").write_text("marker SECRET_SSH_SYNTHETIC", encoding="utf-8")
