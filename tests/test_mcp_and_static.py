"""Static gates (py_compile, node --check) and a clean stdio JSON-RPC 2.0 MCP check.

Run:  python -m unittest tests.test_mcp_and_static -v
"""
from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from harness import temp_env_for  # noqa: E402


class StaticGates(unittest.TestCase):
    def test_python_py_compile_api_and_mcp(self):
        files = sorted(glob.glob(str(ROOT / "api" / "*.py")) + glob.glob(str(ROOT / "mcp" / "*.py")))
        self.assertTrue(files)
        proc = subprocess.run([sys.executable, "-m", "py_compile", *files], cwd=str(ROOT),
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_node_check_web_js(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "node must be on PATH for frontend syntax checks")
        files = sorted(glob.glob(str(ROOT / "web" / "js" / "*.js")))
        self.assertTrue(files)
        for f in files:
            proc = subprocess.run([node, "--check", f], capture_output=True, text=True, timeout=60)
            self.assertEqual(proc.returncode, 0, f"{Path(f).name}: {proc.stderr}")


class StdioMcp(unittest.TestCase):
    def _rpc(self, messages: list[dict]) -> tuple[list[dict], str, int]:
        payload = "".join(json.dumps(m) + "\n" for m in messages)
        env = {**os.environ, **temp_env_for("static-mcp"), "PYTHONUTF8": "1"}  # temp files stay in tests/artifacts
        proc = subprocess.run([sys.executable, "-m", "mcp.blackboard_mcp"], cwd=str(ROOT), input=payload,
                              capture_output=True, text=True, timeout=60, encoding="utf-8", env=env)
        out = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
        return out, proc.stderr, proc.returncode

    def test_initialize_tools_list_and_clean_exit(self):
        msgs = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                        "clientInfo": {"name": "vivaprep-regression", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        ]
        responses, stderr, code = self._rpc(msgs)
        self.assertEqual(code, 0, stderr)
        by_id = {r.get("id"): r for r in responses}
        self.assertIn(1, by_id)
        self.assertNotIn("error", by_id[1])
        self.assertIn(2, by_id)
        tools = by_id[2]["result"]["tools"]
        self.assertEqual(len(tools), 4, [t.get("name") for t in tools])
        for t in tools:
            self.assertIn("inputSchema", t)

    def test_error_unknown_method_is_jsonrpc_error(self):
        responses, stderr, code = self._rpc([
            {"jsonrpc": "2.0", "id": 9, "method": "no/such/method", "params": {}},
        ])
        self.assertEqual(code, 0, stderr)
        self.assertIn("error", responses[0])
        self.assertEqual(responses[0]["id"], 9)


if __name__ == "__main__":
    unittest.main(verbosity=2)
