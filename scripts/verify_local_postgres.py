#!/usr/bin/env python3
"""Preflight check for local PostgreSQL (#882).

Contributors hit obscure connection errors during setup because the backend
assumes a reachable Postgres. This script fails early with an actionable
message, using only the standard library so it runs before pip install.

Usage:
    python scripts/verify_local_postgres.py
    DATABASE_URL=postgres://user:pass@localhost:5432/db python scripts/verify_local_postgres.py
"""
from __future__ import annotations

import os
import socket
import sys
from urllib.parse import urlparse, unquote

DEFAULT_URL = "postgres://postgres:postgres@localhost:5432/toolkit"
DOCKER_HINT = "docker compose up -d postgres"


def parse_url(raw: str) -> tuple[str, int, str, str]:
    p = urlparse(raw)
    if p.scheme not in ("postgres", "postgresql"):
        raise ValueError(f"unsupported scheme {p.scheme!r}; expected postgres://")
    return p.hostname or "localhost", p.port or 5432, unquote(p.username or ""), (p.path or "/").lstrip("/")


def port_open(host: str, port: int, timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def main() -> int:
    raw = os.environ.get("DATABASE_URL", DEFAULT_URL)
    try:
        host, port, user, db = parse_url(raw)
    except ValueError as exc:
        print(f"[fail] DATABASE_URL: {exc}", file=sys.stderr)
        return 2

    print(f"[info] target {host}:{port}, database={db!r}, user={user!r}")
    if not port_open(host, port):
        print(f"[fail] nothing is listening on {host}:{port}", file=sys.stderr)
        print(f"[hint] start the local service: {DOCKER_HINT}", file=sys.stderr)
        print("[hint] or point DATABASE_URL at an existing instance", file=sys.stderr)
        return 1
    print("[ok] PostgreSQL port reachable; TCP-level preflight passed")
    print("[hint] if the backend still fails, verify credentials and that the database exists")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
