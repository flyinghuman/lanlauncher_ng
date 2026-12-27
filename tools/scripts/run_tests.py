"""Run the test files on all processor cores, one process per file (LLNG-645).

    python tools/scripts/run_tests.py [-j N] [--root DIR]

The number of processes can also be set with LLNG_TEST_JOBS. Exit code 0 means all passed.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODULE_TIMEOUT_SECONDS = 900


def modules(root: Path) -> list[str]:
    """Dotted names of the test files, the biggest first: a long one must not start last."""
    files = sorted((root / "tests").rglob("test_*.py"), key=lambda path: -path.stat().st_size)
    return [".".join(path.relative_to(root).with_suffix("").parts) for path in files]


def run_module(root: Path, name: str) -> dict:
    started = time.monotonic()
    try:
        done = subprocess.run(
            [sys.executable, "-m", "unittest", name], cwd=root, capture_output=True,
            text=True, errors="replace", timeout=MODULE_TIMEOUT_SECONDS,
        )
        code, output = done.returncode, done.stdout + done.stderr
    except subprocess.TimeoutExpired:
        code, output = 1, f"{name}: no end after {MODULE_TIMEOUT_SECONDS} seconds"
    ran = re.findall(r"^Ran (\d+) tests? in", output, re.MULTILINE)
    skipped = re.findall(r"^(?:OK|FAILED) \(.*?skipped=(\d+)", output, re.MULTILINE)
    # A file whose tests are all skipped ends with code 5 from Python 3.12 on.
    failed = code != 0 and not (code == 5 and skipped)
    return {
        "name": name, "failed": failed, "output": output,
        "ran": int(ran[-1]) if ran else 0, "skipped": int(skipped[-1]) if skipped else 0,
        "seconds": time.monotonic() - started,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("-j", "--jobs", type=int,
                        default=int(os.environ.get("LLNG_TEST_JOBS") or os.cpu_count() or 1))
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    names = modules(root)
    if not names:
        print("no test files found")
        return 1
    started = time.monotonic()
    results = []
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        for future in as_completed([pool.submit(run_module, root, name) for name in names]):
            results.append(future.result())
            if results[-1]["failed"]:
                print(results[-1]["output"], flush=True)
    ran = sum(r["ran"] for r in results)
    skipped = sum(r["skipped"] for r in results)
    failed = sorted(r["name"] for r in results if r["failed"])
    slowest = sorted(results, key=lambda r: -r["seconds"])[:5]
    print("slowest: " + ", ".join(f"{r['name'].rsplit('.', 1)[-1]} {r['seconds']:.0f}s" for r in slowest))
    print(f"Ran {ran} tests in {time.monotonic() - started:.3f}s ({len(names)} files, {args.jobs} processes)")
    if failed:
        print("FAILED files: " + ", ".join(failed))
        return 1
    print(f"OK (skipped={skipped})" if skipped else "OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
