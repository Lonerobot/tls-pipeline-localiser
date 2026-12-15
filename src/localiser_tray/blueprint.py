"""Locate the host blueprints shipped with the tray application."""
from pathlib import Path

from localiser.errors import PublishError
from localiser.hosts import HOSTS


def blueprint_sources(host: str) -> tuple[Path, list[Path]]:
    if host not in HOSTS:
        raise PublishError(f"no pipeline blueprint for host {host!r}")
    root = Path(__file__).resolve().parent / "blueprints"
    source = root / host
    shared = root / "_shared"
    if not source.is_dir() or not (shared / "tls_common" / "__init__.py").is_file():
        raise PublishError(f"pipeline blueprint for {host} is missing; reinstall the application")
    return source, [shared]
