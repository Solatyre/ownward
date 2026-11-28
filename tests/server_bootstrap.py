"""Isolated uvicorn launcher for the regression suite.

Differences from run.ps1 (on purpose, test-only):
  * .env is NOT loaded (api.llm.load_env_file is marked as already run before api.main imports).
  * Inherited provider keys (OPENAI/GEMINI/ANTHROPIC) are removed from this process.
  * VIVAPREP_DB_PATH must be supplied by the harness, so the live DB is never touched.
No cloud provider is ever contacted by this launcher.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PROVIDER_KEYS = ("OPENAI_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY")
for _key in PROVIDER_KEYS:
    os.environ.pop(_key, None)

if not os.environ.get("VIVAPREP_DB_PATH", "").strip():
    raise SystemExit("server_bootstrap: VIVAPREP_DB_PATH must point at a test database under tests/artifacts")

# Network guard: the test server may only talk to loopback. Any cloud provider call (even with a fake
# key configured through /api/llm/configure) fails locally instead of reaching the internet.
import socket as _socket  # noqa: E402

_LOOPBACK_HOSTS = ("127.0.0.1", "::1", "localhost")
_REAL_CONNECT = _socket.socket.connect
_REAL_CONNECT_EX = _socket.socket.connect_ex
_REAL_GETADDRINFO = _socket.getaddrinfo


def _guard_address(address) -> None:
    host = address[0] if isinstance(address, tuple) else address
    if str(host) not in _LOOPBACK_HOSTS:
        raise OSError(f"test network guard: outbound connection to '{host}' blocked")


def _guarded_connect(self, address):
    _guard_address(address)
    return _REAL_CONNECT(self, address)


def _guarded_connect_ex(self, address):
    _guard_address(address)
    return _REAL_CONNECT_EX(self, address)


def _guarded_getaddrinfo(host, *args, **kwargs):
    if host is not None and str(host) not in _LOOPBACK_HOSTS:
        raise _socket.gaierror(f"test network guard: DNS lookup for '{host}' blocked")
    return _REAL_GETADDRINFO(host, *args, **kwargs)


if os.environ.get("VIVAPREP_TEST_NETWORK_GUARD") == "1":
    _socket.socket.connect = _guarded_connect
    _socket.socket.connect_ex = _guarded_connect_ex
    _socket.getaddrinfo = _guarded_getaddrinfo

import api.llm as _llm  # noqa: E402

_llm._ENV_LOADED = True  # suppress .env loading; api.main calls load_env_file() on import

import uvicorn  # noqa: E402
from api.main import app  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning", access_log=False)


if __name__ == "__main__":
    main()
