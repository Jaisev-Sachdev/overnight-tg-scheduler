"""Entry point for background daemon spawn."""
from __future__ import annotations

from .daemon import run_daemon

if __name__ == "__main__":
    run_daemon()
