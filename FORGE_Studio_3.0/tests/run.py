"""Runs all feature-catalog test suites and writes JUnit reports to reports/.

  python3 tests/run.py            # integration + unit + catalog tool

Needs only Python 3.9+ and Node.js 20+. Tests that need Python 3.11 and the
package cryptography are reported as skipped (never as passed).
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
INTEGRATION = ["tests.integration.test_sync", "tests.integration.test_nodered", "tests.integration.test_security",
               "tests.integration.test_operations", "tests.integration.test_ai_agents", "tests.integration.test_validation"]
TOOL = ["tools.feature_catalog.tests.test_feature_catalog"]


def main():
    if REPORTS.exists():
        shutil.rmtree(REPORTS)  # stale reports would hide tests that no longer run
    REPORTS.mkdir()
    junit = [sys.executable, str(ROOT / "tests" / "support" / "junit.py")]
    results = [
        subprocess.run(junit + [str(REPORTS / "integration-junit.xml"), *INTEGRATION], cwd=ROOT).returncode,
        subprocess.run(junit + [str(REPORTS / "catalog-unit-junit.xml"), *TOOL], cwd=ROOT).returncode,
    ]
    node = shutil.which("node")
    if node:
        unit = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "tests" / "unit").glob("*.test.js"))
        results.append(subprocess.run([node, "--test", "--test-reporter=junit", f"--test-reporter-destination={REPORTS / 'unit-junit.xml'}",
                                       "--test-reporter=spec", "--test-reporter-destination=stdout", *unit], cwd=ROOT,
                                      env=dict(os.environ, NODE_NO_WARNINGS="1")).returncode)
        browser_dir = ROOT / "tests" / "browser"
        if (browser_dir / "node_modules" / "playwright").exists():
            files = sorted(str(p.relative_to(ROOT)) for p in browser_dir.glob("*.test.js"))
            results.append(subprocess.run([node, "--test", "--test-concurrency=1", "--test-reporter=junit",
                                           f"--test-reporter-destination={REPORTS / 'browser-junit.xml'}",
                                           "--test-reporter=spec", "--test-reporter-destination=stdout", *files], cwd=ROOT,
                                          env=dict(os.environ, NODE_NO_WARNINGS="1")).returncode)
        else:
            print("Playwright fehlt (cd tests/browser && npm ci && npx playwright install chromium): "
                  "Browser-Tests nicht ausgeführt, ihre Nachweise gelten als nicht gelaufen.", file=sys.stderr)
    else:
        print("Node.js fehlt: JS-Unit- und Browser-Tests nicht ausgeführt.", file=sys.stderr)
        results.append(1)
    return 1 if any(results) else 0


if __name__ == "__main__":
    sys.exit(main())
