"""CLI entry point for `python -m accord_api.scenarios`."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .loader import load_scenarios
from .runner import run_scenarios, write_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Accord evaluation scenario suite.")
    parser.add_argument(
        "--scenarios-dir",
        type=Path,
        default=None,
        help="Path to directory of YAML scenario files (defaults to apps/api/scenarios).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/scenarios"),
        help="Directory to write report.md and report.json.",
    )
    parser.add_argument(
        "--mode",
        choices=("fake", "live"),
        default=os.environ.get("GEMINI_MODE", "fake"),
        help="Voice provider mode (default: GEMINI_MODE env var or 'fake').",
    )
    args = parser.parse_args(argv)

    specs = load_scenarios(args.scenarios_dir)
    report = run_scenarios(specs, mode=args.mode)
    md_path, json_path = write_report(report, args.output)

    s = report.summary
    print(
        f"Scenarios: {s.passed}/{s.total} passed ({s.failed} failed) | "
        f"slots: {s.slot_matches}/{s.slot_total} | mode: {s.mode} | "
        f"report: {md_path} ({json_path})"
    )
    return 0 if s.failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
