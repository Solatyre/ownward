"""One-command regression for VivaPrep AI (static gates, API contracts, stdio MCP, Playwright demo walk).

Run:  python tests/run_regression.py
Output: tests/artifacts/regression/*.log and tests/artifacts/regression/summary.json
Each suite starts and stops its own isolated server (tests/artifacts/<run>/vivaprep-test.sqlite3).
Exit code 0 only when every suite passes.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from harness import temp_env_for  # noqa: E402

OUT = ROOT / "tests" / "artifacts" / "regression"

SUITES = [
    ("static+stdio-mcp", [sys.executable, "-m", "unittest", "tests.test_mcp_and_static", "-v"]),
    ("api-contracts", [sys.executable, "-m", "unittest", "tests.test_api_contracts", "-v"]),
    ("cloud-provider-mocks", [sys.executable, "-m", "unittest", "tests.test_cloud_provider_mocks", "-v"]),
    ("e2e-demo", [sys.executable, str(ROOT / "tests" / "e2e" / "demo_e2e.py")]),
]
TIMEOUT_S = 900
UNITTEST_RE = re.compile(r"Ran (\d+) tests?.*?\n\n(OK|FAILED)(?: \(([^)]*)\))?", re.S)


def run_suite(name: str, cmd: list[str]) -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    started = time.time()
    env = {**os.environ, **temp_env_for("regression"), "PYTHONUTF8": "1"}  # temp files stay in tests/artifacts
    try:
        proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, env=env,
                              encoding="utf-8", errors="replace", timeout=TIMEOUT_S)
        output, code = (proc.stdout or "") + (proc.stderr or ""), proc.returncode
    except subprocess.TimeoutExpired as exc:
        partial = lambda v: v.decode("utf-8", "replace") if isinstance(v, bytes) else (v or "")  # noqa: E731
        output, code = partial(exc.stdout) + partial(exc.stderr) + f"\nTIMEOUT after {TIMEOUT_S}s", 124
    (OUT / f"{name}.log").write_text(output, encoding="utf-8")
    summary = {"suite": name, "exit_code": code, "seconds": round(time.time() - started, 1),
               "log": f"tests/artifacts/regression/{name}.log"}
    m = UNITTEST_RE.search(output)
    if m:
        summary.update(tests=int(m.group(1)), result=m.group(2), detail=m.group(3) or "")
    failures = [ln.strip() for ln in output.splitlines() if re.match(r"^(FAIL|ERROR):", ln.strip())]
    if failures:
        summary["failures"] = failures[:40]
    return summary


def main() -> int:
    results = [run_suite(name, cmd) for name, cmd in SUITES]
    (OUT / "summary.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    for r in results:
        status = "PASS" if r["exit_code"] == 0 else "FAIL"
        print(f"[{status}] {r['suite']} exit={r['exit_code']} {r.get('tests', '')} tests {r.get('detail', '')}")
        for f in r.get("failures", []):
            print("    " + f)
    return 0 if all(r["exit_code"] == 0 for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
