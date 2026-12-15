"""Validated studio branding, refreshed from the repository and cached per repository."""
import base64
import binascii
import hashlib
import json
import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from .config import LocalConfig, parse_studio_config
from .errors import ConfigError
from .fsutil import atomic_write_text
from .repository import FolderRepository, as_repository

MAX_LOGO_BYTES = 2 * 1024 * 1024


@dataclass(frozen=True)
class Branding:
    name: str = "THE LINE"
    logo: bytes | None = None
    logo_format: str | None = None


class BrandingLogoError(ConfigError):
    def __init__(self, name: str, message: str):
        super().__init__(message)
        self.name = name


def _cache_path(config: LocalConfig) -> Path:
    repository = as_repository(config.remote_repository)
    identity = repository.location
    if isinstance(config.remote_repository, Path):
        identity = os.path.normcase(os.path.abspath(os.fspath(config.remote_repository)))
    key = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    return config.bundle_repository / "state" / "branding" / (key + ".json")


def validate_logo(data: bytes, suffix: str) -> str:
    if not data or len(data) > MAX_LOGO_BYTES:
        raise ConfigError(f"studio logo must be between 1 and {MAX_LOGO_BYTES} bytes")
    suffix = suffix.lower()
    if suffix == ".png" and data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if suffix == ".svg":
        try:
            root = ET.fromstring(data)
        except ET.ParseError as exc:
            raise ConfigError(f"studio logo is not a valid SVG: {exc}") from None
        if root.tag in ("svg", "{http://www.w3.org/2000/svg}svg"):
            return "svg"
    raise ConfigError("studio logo must be a valid PNG or SVG")


def repository_logos(folder: Path) -> list[Path]:
    return sorted(
        (path for path in folder.iterdir() if path.suffix.lower() in (".png", ".svg") and path.is_file()),
        key=lambda path: path.name.casefold(),
    )


def _cache_branding(config: LocalConfig, branding: Branding) -> None:
    document = {
        "name": branding.name,
        "logo": base64.b64encode(branding.logo).decode("ascii") if branding.logo else None,
        "format": branding.logo_format,
    }
    atomic_write_text(_cache_path(config), json.dumps(document) + "\n")


def refresh_branding(config: LocalConfig, validate_rendering=None) -> Branding:
    """Fetch and cache branding, clearing a stale logo when its replacement is invalid."""
    repository = as_repository(config.remote_repository)
    studio = parse_studio_config(repository.read_text("config.json")).studio
    data = None
    kind = None
    if isinstance(repository, FolderRepository):
        try:
            logos = repository_logos(repository.root)
            if len(logos) > 1:
                raise ConfigError("repository must contain at most one PNG or SVG logo")
            logo = logos[0].name if logos else studio.logo
            if logo:
                try:
                    data = repository.read_bytes(logo, MAX_LOGO_BYTES)
                except FileNotFoundError:
                    pass
                else:
                    kind = validate_logo(data, Path(logo).suffix)
                    if validate_rendering is not None:
                        validate_rendering(data, kind)
        except (OSError, ConfigError) as exc:
            _cache_branding(config, Branding(studio.name))
            raise BrandingLogoError(studio.name, f"studio logo: {exc}") from exc
    branding = Branding(studio.name, data, kind)
    _cache_branding(config, branding)
    return branding


def has_cached_branding(config: LocalConfig) -> bool:
    return _cache_path(config).is_file()


def cached_branding(config: LocalConfig) -> Branding:
    """Read only local state; return the product default when no snapshot exists."""
    try:
        text = _cache_path(config).read_text(encoding="utf-8")
    except FileNotFoundError:
        return Branding()
    try:
        document = json.loads(text)
        studio = parse_studio_config(json.dumps({"schema_version": 1, "hosts": {}, "studio": document["name"]}))
        encoded, kind = document["logo"], document["format"]
        if encoded is None and kind is None:
            return Branding(studio.studio.name)
        if kind not in ("png", "svg") or not isinstance(encoded, str) or len(encoded) > (MAX_LOGO_BYTES * 4 // 3 + 8):
            raise ValueError("invalid cached logo")
        data = base64.b64decode(encoded, validate=True)
        validate_logo(data, "." + kind)
        return Branding(studio.studio.name, data, kind)
    except (ValueError, KeyError, TypeError, binascii.Error, ConfigError) as exc:
        raise ConfigError(f"invalid cached studio branding: {exc}") from None
