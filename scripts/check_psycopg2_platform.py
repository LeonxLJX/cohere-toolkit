#!/usr/bin/env python3
"""Resolve the psycopg2 / psycopg2-binary split for local development (#883).

On Apple Silicon, a plain ``psycopg2`` dependency triggers a source build that
needs libpq headers and a working pg_config. ``psycopg2-binary`` ships wheels
for arm64 macOS and is the right choice for local/dev installs, while prod
pinning is left to the deployment layer.

Usage:
    python scripts/check_psycopg2_platform.py            # report only
    python scripts/check_psycopg2_platform.py --fix     # rewrite requirements
"""
from __future__ import annotations

import argparse
import platform
import sys
from pathlib import Path

SOURCE_PIN = "psycopg2"
BINARY_PIN = "psycopg2-binary"
REQUIREMENTS = Path("requirements.txt")


def needs_binary_pin() -> bool:
    """True when the interpreter is running on Apple Silicon macOS."""
    return sys.platform == "darwin" and platform.machine() in ("arm64", "aarch64")


def rewrite_requirements(path: Path) -> bool:
    """Idempotently swap the source pin for the binary pin. Returns changed."""
    if not path.exists():
        print(f"[skip] {path} not found", file=sys.stderr)
        return False
    original = path.read_text(encoding="utf-8")
    lines = original.splitlines(keepends=True)
    out, changed = [], False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("#") or stripped.startswith(BINARY_PIN):
            out.append(line)
            continue
        # Match exact pin, with or without a version specifier, but never
        # ``psycopg2-binary`` (handled above) or unrelated packages.
        head = stripped.split("==")[0].split(">=")[0].split("~=")[0].split("[")[0]
        if head == SOURCE_PIN:
            suffix = stripped[len(SOURCE_PIN):]
            newline = "\n" if line.endswith("\n") else ""
            out.append(f"{BINARY_PIN}{suffix}{newline}")
            changed = True
        else:
            out.append(line)
    if changed:
        path.write_text("".join(out), encoding="utf-8")
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fix", action="store_true", help="rewrite requirements.txt")
    parser.add_argument("--requirements", default=str(REQUIREMENTS))
    args = parser.parse_args()
    path = Path(args.requirements)

    if not needs_binary_pin():
        print("[ok] not Apple Silicon macOS; no dependency switch required")
        return 0

    print("[info] Apple Silicon macOS detected: psycopg2 source build needs pg_config")
    if args.fix:
        if rewrite_requirements(path):
            print(f"[fixed] {path}: {SOURCE_PIN} -> {BINARY_PIN}")
        else:
            print(f"[ok] {path} already uses {BINARY_PIN} or no pin present")
        return 0

    if path.exists() and SOURCE_PIN in path.read_text(encoding="utf-8"):
        print(f"[warn] {path} still pins {SOURCE_PIN}; run with --fix")
        return 1
    print("[ok] local dependency is already dev-friendly")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
