"""The whole system in a throwaway compose project, for the stack tests."""

import json
import os
import socket
import subprocess
import urllib.request
from contextlib import contextmanager
from http.cookiejar import CookieJar
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PROJECT = "songthrush-spex-test"


class Stack:
    def __init__(self, port, outbox, backups):
        self.url = f"http://127.0.0.1:{port}"
        self.outbox = outbox
        self.backups = backups
        self.env = {
            **os.environ,
            "COMPOSE_PROJECT_NAME": PROJECT,
            "SONGTHRUSH_PORT": str(port),
            "OUTBOX_DIR": str(outbox),
            "BACKUP_DIR": str(backups),
        }
        self.env.pop("PUBLIC_URL", None)

    def run(self, command, stdin="", timeout=480):
        return subprocess.run(
            command,
            cwd=ROOT,
            env=self.env,
            input=stdin,
            capture_output=True,
            text=True,
            timeout=timeout,
        )

    def compose(self, *args, stdin=""):
        result = self.run(["docker", "compose", "-p", PROJECT, *args], stdin)
        assert result.returncode == 0, result.stderr[-4000:]
        return result.stdout

    def client(self):
        """A browser of its own: it keeps its sign-in."""
        return Client(self.url)

    def get(self, path):
        with urllib.request.urlopen(self.url + path, timeout=10) as response:
            return response.status, response.read().decode()

    def post(self, path, body):
        return self.client().send("POST", path, body)[0]


class Client:
    def __init__(self, url):
        self.url = url
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))

    def send(self, method, path, body=None):
        request = urllib.request.Request(
            self.url + path,
            method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with self.opener.open(request, timeout=15) as response:
                content = response.read()
                status = response.status
        except urllib.error.HTTPError as error:
            content, status = error.read(), error.code
        try:
            return status, json.loads(content) if content else None
        except ValueError:
            return status, content

    def ok(self, method, path, body=None):
        status, answer = self.send(method, path, body)
        assert 200 <= status < 300, f"{method} {path}: {status} {answer}"
        return answer


@contextmanager
def running_stack(tmp_path_factory):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    folders = [tmp_path_factory.mktemp(name) for name in ("outbox", "backups")]
    for folder in folders:
        folder.chmod(0o777)
    stack = Stack(port, *folders)
    # What an earlier run that was cut off may have left. Only this project.
    stack.compose("down", "--volumes", "--remove-orphans")
    try:
        # No .env file and no settings: what a clean checkout does.
        stack.compose("up", "--detach", "--build", "--wait", "--wait-timeout", "240")
        yield stack
    finally:
        stack.compose("down", "--volumes", "--remove-orphans", "--rmi", "local")
