#!/usr/bin/env python3
"""Run every delivered command and write its real output to docs/evidence/.

Each log holds the exact command line, the untouched stdout/stderr and the
process exit code, all captured by this runner (no numbers typed by hand).
"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / "docs" / "evidence"

COMMANDS = [
    ("selfcheck-run.log", [sys.executable, "scripts/selfcheck.py"]),
    ("selfcheck-check.log", [sys.executable, "scripts/selfcheck.py", "--check"]),
    ("negative-control.log", [sys.executable, "scripts/check_negatives.py"]),
    ("ac-criteria.log", [sys.executable, "scripts/ac_report.py"]),
    ("xlsx-structure.log", [sys.executable, "scripts/check_xlsx.py"]),
    ("pytest.log", [sys.executable, "-m", "pytest", "-v", "--no-header"]),
]


def main() -> int:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    failures = 0
    for name, argv in COMMANDS:
        run_env = dict(env, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1") if name == "pytest.log" else env
        proc = subprocess.run(
            argv, cwd=str(ROOT), env=run_env,
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        shown = "python " + " ".join(argv[1:]) if argv[0] == sys.executable else " ".join(argv)
        body = "$ " + shown + "\n" + proc.stdout
        if proc.stderr:
            body += proc.stderr
        body += "exit_code=%d\n" % proc.returncode
        (EVIDENCE / name).write_text(body, encoding="utf-8", newline="\n")
        status = "ok" if proc.returncode == 0 else "check"
        failures += 0 if proc.returncode == 0 else 1
        print("%-24s exit=%d %s" % (name, proc.returncode, status))
    print("logs=%d non_zero=%d" % (len(COMMANDS), failures))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
