"""Shared helpers: isolated server lifecycle and a stdlib HTTP client (no extra deps).

Everything the harness writes (server DB, server log, temp files, browser profile temp) lives under
tests/artifacts. Cloud provider keys are stripped from the child environment and the server launcher
blocks non-loopback network connects, so no test can reach a paid provider.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "tests" / "artifacts"
PROVIDER_KEYS = ("OPENAI_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY")


def safe_run_dir(run_name: str) -> Path:
    """Resolve tests/artifacts/<run_name> and refuse anything that escapes tests/artifacts."""
    base = ARTIFACTS.resolve()
    target = (ARTIFACTS / run_name).resolve()
    if target == base or base not in target.parents:
        raise RuntimeError(f"refusing to use a run directory outside tests/artifacts: {target}")
    return target


def safe_rmtree(path: Path) -> None:
    """rmtree guarded so only directories inside tests/artifacts can ever be removed."""
    target = Path(path).resolve()
    base = ARTIFACTS.resolve()
    if target == base or base not in target.parents:
        raise RuntimeError(f"refusing to delete outside tests/artifacts: {target}")
    if target.exists():
        shutil.rmtree(target)


def temp_env_for(run_name: str) -> dict[str, str]:
    """TEMP/TMP/TMPDIR under tests/artifacts so child processes never write to the user's temp dir."""
    tmp = ARTIFACTS / "tmp" / run_name
    tmp.mkdir(parents=True, exist_ok=True)
    return {"TEMP": str(tmp), "TMP": str(tmp), "TMPDIR": str(tmp)}


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class IsolatedServer:
    """Runs api.main on a free loopback port against a throwaway SQLite file."""

    def __init__(self, run_name: str) -> None:
        self.run_name = run_name
        self.run_dir = safe_run_dir(run_name)
        safe_rmtree(self.run_dir)
        safe_rmtree(ARTIFACTS / "tmp" / run_name)
        self.run_dir.mkdir(parents=True)
        self.db_path = self.run_dir / "vivaprep-test.sqlite3"
        self.port = free_port()
        self.base = f"http://127.0.0.1:{self.port}"
        self.proc: subprocess.Popen | None = None
        self._log = None

    def __enter__(self) -> "IsolatedServer":
        return self.start()

    def __exit__(self, *exc_info: Any) -> None:
        self.stop()

    def start(self, timeout: float = 60.0) -> "IsolatedServer":
        env = {k: v for k, v in os.environ.items() if k not in PROVIDER_KEYS}
        env.update(temp_env_for(self.run_name))
        env["VIVAPREP_DB_PATH"] = str(self.db_path)
        env["VIVAPREP_TEST_NETWORK_GUARD"] = "1"
        env["PYTHONUTF8"] = "1"
        self._log = open(self.run_dir / "server.log", "w", encoding="utf-8")
        self.proc = subprocess.Popen(
            [sys.executable, str(ROOT / "tests" / "server_bootstrap.py"), "--host", "127.0.0.1", "--port", str(self.port)],
            cwd=str(ROOT), env=env, stdout=self._log, stderr=subprocess.STDOUT,
        )
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.proc.poll() is not None:
                self._close_log()
                raise RuntimeError(f"isolated server exited early (code {self.proc.returncode}); see {self.run_dir / 'server.log'}")
            try:
                status, _ = self.request("GET", "/api/health", timeout=5.0)
                if status == 200:
                    return self
            except OSError:
                pass
            time.sleep(0.3)
        self.stop()
        raise RuntimeError("isolated server did not become healthy in time")

    def _close_log(self) -> None:
        if self._log:
            self._log.close()
            self._log = None

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)
        self._close_log()

    def request(self, method: str, path: str, body: Any = None, headers: dict[str, str] | None = None,
                timeout: float = 60.0) -> tuple[int, Any]:
        data = None
        hdrs = {"Accept": "application/json"}
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        if headers:
            hdrs.update(headers)
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, _decode(resp.read(), resp.headers.get("Content-Type", ""))
        except urllib.error.HTTPError as exc:
            try:
                return exc.code, _decode(exc.read(), exc.headers.get("Content-Type", ""))
            finally:
                exc.close()

    def raw(self, method: str, path: str, headers: dict[str, str] | None = None, timeout: float = 60.0) -> tuple[int, str, str]:
        """Return (status, content_type, text) for non-JSON endpoints (HTML, SSE)."""
        req = urllib.request.Request(self.base + path, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, resp.headers.get("Content-Type", ""), resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            try:
                return exc.code, exc.headers.get("Content-Type", ""), exc.read().decode("utf-8", "replace")
            finally:
                exc.close()

    def leaked_paths(self, secret: str) -> list[str]:
        """Files under this run's artifacts (DB, server log, temp) that contain the secret bytes."""
        needle = secret.encode("utf-8")
        hits: list[str] = []
        roots = [self.run_dir, ARTIFACTS / "tmp" / self.run_name]
        for root in roots:
            if not root.exists():
                continue
            for path in root.rglob("*"):
                if path.is_file():
                    try:
                        if needle in path.read_bytes():
                            hits.append(str(path.relative_to(ROOT)))
                    except OSError:
                        continue
        return hits


def _decode(raw: bytes, content_type: str) -> Any:
    text = raw.decode("utf-8", "replace")
    if "json" in content_type:
        try:
            return json.loads(text)
        except ValueError:
            return text
    return text
