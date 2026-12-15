"""Edit the studio config (`config.json` in the remote repository): which bundle each application version uses.

This is the one place that writes it. It is for the admin mode of the tray app and the `studio` command; it works
only when the repository is a folder. A write re-reads the file first, changes the one entry asked for, keeps
everything else (comments, other entries, their order) and is validated with the parser every reader uses before it
replaces the file atomically. Edits are rare, so there is no locking beyond that replace.
"""
import json
import os
import uuid
from pathlib import Path

from .branding import MAX_LOGO_BYTES, repository_logos, validate_logo
from .config import LocalConfig, parse_studio_config, validate_host, validate_id, validate_series
from .errors import ConfigError
from .fsutil import atomic_write_text
from .repository import FolderRepository

STUDIO_FILE = "config.json"
SCHEMA_VERSION = 1


def create_studio_repository(folder: Path, name: str, logo: Path | None = None, validate_rendering=None) -> Path:
    """Create a shared config without ever replacing an existing config or logo."""
    folder = Path(folder).absolute()
    document = {"schema_version": SCHEMA_VERSION, "studio": name, "hosts": {}}
    data = None
    target_logo = None
    if logo is not None:
        logo = Path(logo)
        with logo.open("rb") as source:
            data = source.read(MAX_LOGO_BYTES + 1)
        kind = validate_logo(data, logo.suffix)
        if validate_rendering is not None:
            validate_rendering(data, kind)
        target_logo = folder / logo.name
    text = json.dumps(document, indent=4) + "\n"
    parse_studio_config(text)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / STUDIO_FILE
    if path.exists():
        raise ConfigError(f"studio config already exists: {path}")
    existing_logos = repository_logos(folder)
    if len(existing_logos) > 1:
        raise ConfigError("repository must contain at most one PNG or SVG logo")
    if existing_logos:
        if target_logo is not None and existing_logos[0].resolve() != logo.resolve():
            raise ConfigError("repository already contains a PNG or SVG logo")
        existing_data = FolderRepository(folder).read_bytes(existing_logos[0].name, MAX_LOGO_BYTES)
        kind = validate_logo(existing_data, existing_logos[0].suffix)
        if validate_rendering is not None:
            validate_rendering(existing_data, kind)
        target_logo = None
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    logo_created = False
    try:
        if target_logo is not None and data is not None:
            with target_logo.open("xb") as sink:
                logo_created = True
                sink.write(data)
        temporary.write_text(text, encoding="utf-8")
        try:
            if os.name == "nt":
                os.rename(temporary, path)  # Windows rename fails rather than replacing an existing file.
            else:
                os.link(temporary, path)
        except FileExistsError:
            raise ConfigError(f"studio config already exists: {path}") from None
    except BaseException:
        if logo_created and target_logo is not None:
            target_logo.unlink(missing_ok=True)
        raise
    finally:
        temporary.unlink(missing_ok=True)
    return path


def studio_file(config: LocalConfig) -> Path:
    """The studio config's path, or an error saying it can't be edited (a web repository is read-only)."""
    remote = config.remote_repository
    if not isinstance(remote, Path):
        raise ConfigError(f"the repository is a web address ({remote.location}); the studio config can't be edited here")
    return remote / STUDIO_FILE


def can_edit_studio(config: LocalConfig) -> tuple[bool, str]:
    """Whether the studio config can be edited from this computer, and if not, why."""
    try:
        path = studio_file(config)
    except ConfigError as exc:
        return False, str(exc)
    folder = path.parent
    if not folder.is_dir():
        return False, f"the repository folder can't be reached ({folder})"
    try:
        if path.exists() and not os.access(path, os.W_OK):
            return False, f"{path} is read-only for you"
        if not os.access(folder, os.W_OK):
            return False, f"you can't write to the repository folder ({folder})"
    except OSError as exc:
        return False, str(exc)
    return True, ""


def _read_document(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return {"schema_version": SCHEMA_VERSION, "hosts": {}}
    except OSError as exc:
        raise ConfigError(f"studio config not readable ({exc})") from None
    try:
        document = json.loads(text)
    except ValueError as exc:
        raise ConfigError(f"studio config is not valid JSON ({exc}); fix it by hand before changing it") from None
    if not isinstance(document, dict):
        raise ConfigError("studio config must be a JSON object")
    return document


def studio_entries(config: LocalConfig) -> dict[tuple[str, str], str | None]:
    """{(host, series): bundle version or None} as the repository's studio config has it now."""
    path = studio_file(config)
    try:
        studio = parse_studio_config(path.read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise ConfigError(f"studio config not readable ({exc})") from None
    return {(host, series): version for host, series_map in studio.hosts.items() for series, version in series_map.items()}


def set_studio_bundle(config: LocalConfig, host: str, series: str, release: str | None) -> None:
    """Make `host` `series` use `release` (an id) or no bundle (None) in the studio config."""
    validate_host(host)
    validate_series(series)
    if release is not None:
        validate_id(release, "bundle_version")
    path = studio_file(config)
    document = _read_document(path)
    document.setdefault("schema_version", SCHEMA_VERSION)
    hosts = document.setdefault("hosts", {})
    if not isinstance(hosts, dict):
        raise ConfigError("studio config 'hosts' must be an object")
    series_map = hosts.setdefault(host, {})
    if not isinstance(series_map, dict):
        raise ConfigError(f"studio config 'hosts.{host}' must be an object")
    entry = series_map.get(series)
    series_map[series] = {**entry, "bundle_version": release} if isinstance(entry, dict) else {"bundle_version": release}
    text = json.dumps(document, indent=4) + "\n"
    parse_studio_config(text)  # raises ConfigError, before anything is written
    atomic_write_text(path, text)
