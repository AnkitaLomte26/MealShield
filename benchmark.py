"""Offline benchmark and historical-report discovery. No Azure configuration needed."""
import argparse
import asyncio
import os
from pathlib import Path

from validate import diagnose_foundry, evaluate

REPORT_NAME = "validation_foundry_all_excerpts.json"
PROJECT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--search-root", type=Path, action="append",
                        help="Search this project tree for earlier Foundry reports. Repeat to add another.")
    args = parser.parse_args()
    roots = args.search_root or [PROJECT, Path.home() / "Downloads" / "MealShield"]
    for mode in ("baseline", "reference"):
        result = asyncio.run(evaluate(mode, "all"))
        rows = result["cases"]
        print(f"{mode}: {sum(row['correct'] for row in rows)}/{len(rows)} agree")
        print("Uncertain cases incorrectly excluded:",
              result["summary"]["uncertain_records_incorrectly_returned_no_match"])
        if mode == "reference" and any(not row["correct"] for row in rows):
            return 1

    paths = set()
    for root in roots:
        if not root.is_dir():
            print(f"Project folder unavailable: {root}")
            continue
        for directory, folders, names in os.walk(root, onerror=lambda error: print(f"Search warning: {error}")):
            folders[:] = [name for name in folders if name not in {".venv", ".git", "__pycache__", "node_modules"}]
            paths.update((Path(directory) / name).resolve() for name in names
                         if name.casefold() == REPORT_NAME)
    if not paths:
        print("Historical Foundry report unavailable. Original disagreements remain unknown.")
        return 0
    failed = False
    for path in sorted(paths):
        print(f"\nSaved report: {path}")
        try:
            diagnose_foundry(path, None)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            print(f"Report could not be verified: {error}")
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
