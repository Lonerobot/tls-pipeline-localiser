"""Deploy a TVPaint bundle into existing per-user profiles."""
import json
import os
import re
import shutil
import stat
import sys
import tempfile
from pathlib import Path, PurePosixPath
from typing import Mapping

from .errors import LocaliserError
from .fsutil import atomic_write_text, sha256_file
from .install import _read_marker
from .layout import DataLayout

PLACEHOLDER = ".gitkeep"
DEPLOYMENT_LAYOUT = "george-root-v1"
_WINDOWS_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def profile_targets(series: str, environ: Mapping[str, str]) -> list[Path]:
    if not re.fullmatch(r"[0-9]+", series):
        raise LocaliserError(f"TVPaint series must be a major version such as 11, not {series!r}")
    if sys.platform.startswith("win"):
        base = environ.get("APPDATA", "").strip()
        if not base:
            raise LocaliserError("APPDATA is required to locate TVPaint profiles")
        candidates = [Path(base) / f"tvp animation {series}{suffix}" / "default" for suffix in ("", " pro")]
    elif sys.platform.startswith("linux"):
        base = environ.get("HOME", "").strip()
        if not base:
            raise LocaliserError("HOME is required to locate TVPaint profiles")
        candidates = [Path(base) / ".tvp" / f"tvp animation {series}{suffix}" for suffix in ("", " pro")]
    else:
        raise LocaliserError(f"TVPaint profile deployment is not supported on {sys.platform}")
    targets = []
    for path in candidates:
        try:
            mode = path.stat().st_mode
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise LocaliserError(f"Cannot inspect TVPaint profile {path}: {exc}") from exc
        if not stat.S_ISDIR(mode):
            raise LocaliserError(f"TVPaint profile is not a directory: {path}")
        if _is_link(path):
            raise LocaliserError(f"TVPaint profile is a link: {path}")
        targets.append(path)
    if not targets:
        raise LocaliserError(f"No existing TVPaint {series} profile found in {base}")
    return targets


def _state_path(layout: DataLayout, series: str) -> Path:
    return layout.state / "tvpaint" / f"{series}.json"


def _relative_path(value: object) -> Path:
    if not isinstance(value, str) or not value or "\\" in value or ":" in value or "\x00" in value:
        raise ValueError(f"invalid managed path: {value!r}")
    path = PurePosixPath(value)
    if path.is_absolute() or value != path.as_posix() or any(part in (".", "..") for part in path.parts):
        raise ValueError(f"invalid managed path: {value!r}")
    if not path.parts:
        raise ValueError(f"invalid managed path: {value!r}")
    if os.name == "nt" and any(
        part.endswith((" ", ".")) or any(char in '<>"|?*' for char in part)
        or part.split(".", 1)[0].casefold() in _WINDOWS_RESERVED | {"conin$", "conout$"}
        for part in path.parts
    ):
        raise ValueError(f"invalid managed path: {value!r}")
    return Path(*path.parts)


def _path_key(path: Path) -> str:
    return os.path.normcase(path.as_posix()).replace("\\", "/")


def _valid_hash(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _read_state(layout: DataLayout, series: str) -> dict | None:
    try:
        state = json.loads(_state_path(layout, series).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        raise LocaliserError(f"Cannot read TVPaint deployment state: {exc}") from exc
    try:
        if not isinstance(state, dict) or type(state.get("schema_version")) is not int:
            raise ValueError("invalid state")
        if state["schema_version"] == 1:
            return state
        if state["schema_version"] != 2 or type(state.get("in_progress")) is not bool:
            raise ValueError("unsupported state version")
        if not isinstance(state.get("profiles"), dict) or not isinstance(state.get("active_profiles"), list):
            raise ValueError("invalid profile list")
        if not all(isinstance(root, str) for root in state["active_profiles"]):
            raise ValueError("invalid active profile")
        for root, profile in state["profiles"].items():
            if not isinstance(root, str) or not isinstance(profile, dict) or not isinstance(profile.get("files"), dict):
                raise ValueError("invalid profile")
            seen = set()
            for name, digest in profile["files"].items():
                key = _path_key(_relative_path(name))
                if key in seen or not _valid_hash(digest):
                    raise ValueError("invalid managed file")
                seen.add(key)
            pending = profile.get("pending")
            if pending is not None:
                if not isinstance(pending, dict) or not _valid_hash(pending.get("sha256")):
                    raise ValueError("invalid pending file")
                _relative_path(pending.get("path"))
            legacy = profile.get("legacy")
            if legacy is not None and (
                not isinstance(legacy, dict) or not isinstance(legacy.get("release_id"), str)
                or not isinstance(legacy.get("studio_folder"), str)
            ):
                raise ValueError("invalid legacy profile")
        return state
    except (TypeError, ValueError) as exc:
        raise LocaliserError(f"Invalid TVPaint deployment state: {exc}") from exc


def _write_state(layout: DataLayout, series: str, state: dict) -> None:
    atomic_write_text(_state_path(layout, series), json.dumps(state, sort_keys=True, indent=2) + "\n")


def deployment_current(layout: DataLayout, series: str, release_id: str, environ: Mapping[str, str]) -> bool:
    targets = profile_targets(series, environ)
    state = _read_state(layout, series)
    if not state or state["schema_version"] != 2 or state["in_progress"]:
        return False
    if (state.get("release_id") != release_id or state.get("deployment_layout") != DEPLOYMENT_LAYOUT
            or state["active_profiles"] != [str(path) for path in targets]):
        return False
    try:
        for root in targets:
            profile = state["profiles"].get(str(root))
            if profile is None or profile.get("pending") or profile.get("legacy"):
                return False
            for relative, digest in profile["files"].items():
                if _file_hash(_destination(root, _relative_path(relative))) != digest:
                    return False
        return True
    except OSError as exc:
        raise LocaliserError(f"Cannot check TVPaint deployment: {exc}") from exc


def _is_link(path: Path) -> bool:
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


def _profile_files(source: Path) -> list[Path]:
    if _is_link(source) or not source.is_dir():
        raise LocaliserError(f"TVPaint bundle must contain a profile directory: {source}")
    files = []

    def failed(exc: OSError) -> None:
        raise exc

    for current, dirs, names in os.walk(source, onerror=failed):
        for name in dirs:
            path = Path(current) / name
            if _is_link(path):
                raise LocaliserError(f"TVPaint bundle contains a linked directory: {path}")
        for name in names:
            path = Path(current) / name
            if _is_link(path) or not path.is_file():
                raise LocaliserError(f"TVPaint bundle contains an unsafe file: {path}")
            if name != PLACEHOLDER:
                files.append(path.relative_to(source))
    return sorted(files)


def _destination(root: Path, relative: Path) -> Path:
    if _is_link(root):
        raise LocaliserError(f"TVPaint profile is a link: {root}")
    target = root
    for part in relative.parts:
        target = target / part
        if _is_link(target):
            raise LocaliserError(f"TVPaint destination is a link: {target}")
    return target


def _file_hash(path: Path) -> str | None:
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(mode):
        raise LocaliserError(f"TVPaint destination is not a regular file: {path}")
    return sha256_file(path)


def _bundle_files(source: Path, *, legacy_folder: str | None = None) -> dict:
    result = {}
    seen = set()
    if legacy_folder is not None:
        try:
            if len(_relative_path(legacy_folder).parts) != 1:
                raise ValueError(f"invalid studio folder: {legacy_folder!r}")
        except ValueError as exc:
            raise LocaliserError(f"Invalid TVPaint deployment path: {exc}") from exc
    for relative in _profile_files(source):
        parts = relative.parts
        if parts[0].lower() == "george" and len(parts) == 1:
            raise LocaliserError("The TVPaint bundle's george path must be a directory")
        if parts[0].lower() == "george" and legacy_folder is not None:
            destination = Path("george") / legacy_folder / Path(*parts[1:])
        elif parts[0].lower() == "george" and relative.suffix.lower() == ".grg":
            destination = Path("george") / relative.name
        else:
            destination = relative
        try:
            _relative_path(destination.as_posix())
        except ValueError as exc:
            raise LocaliserError(f"Invalid TVPaint bundle path: {exc}") from exc
        key = _path_key(destination)
        if key in seen:
            raise LocaliserError(f"TVPaint bundle contains conflicting paths: {destination}")
        seen.add(key)
        result[destination.as_posix()] = (source / relative, sha256_file(source / relative))
    return result


def _migrate_state(state: dict | None) -> dict:
    if state is None:
        profiles = {}
    elif state["schema_version"] == 2:
        return state
    else:
        if state.get("in_progress"):
            raise LocaliserError("The previous TVPaint deployment was interrupted and has no file manifest")
        release_id, folder, roots = state.get("release_id"), state.get("studio_folder"), state.get("profiles")
        if not isinstance(release_id, str) or not isinstance(folder, str) or not isinstance(roots, list):
            raise LocaliserError("Invalid previous TVPaint deployment state")
        if not all(isinstance(root, str) for root in roots):
            raise LocaliserError("Invalid previous TVPaint profile list")
        profiles = {
            root: {"files": {}, "legacy": {"release_id": release_id, "studio_folder": folder}}
            for root in roots
        }
    return {
        "schema_version": 2, "in_progress": True, "release_id": None, "studio_folder": None,
        "active_profiles": [], "profiles": profiles,
    }


def _claim_legacy(root: Path, profile: dict, layout: DataLayout) -> None:
    legacy = profile.get("legacy")
    if legacy is None:
        return
    release_id = legacy["release_id"]
    release = _read_marker(layout.release_dir("tvpaint", release_id), "tvpaint", release_id)
    if release is None:
        raise LocaliserError(f"Cannot migrate TVPaint deployment: previous bundle {release_id} is unavailable")
    for relative, (_, digest) in _bundle_files(
        release.release_root / "profile", legacy_folder=legacy["studio_folder"]
    ).items():
        target = _destination(root, _relative_path(relative))
        if _file_hash(target) == digest:
            profile["files"][relative] = digest
    del profile["legacy"]


def deploy_profile(release_root: Path, series: str, release_id: str, layout: DataLayout,
                   environ: Mapping[str, str]) -> None:
    """Reconcile bundle files with each profile, retaining paths not owned by the pipeline."""
    source = release_root / "profile"
    try:
        targets = profile_targets(series, environ)
        files = _bundle_files(source)
        state = _migrate_state(_read_state(layout, series))
        state["in_progress"] = True
        _write_state(layout, series, state)
        for root in targets:
            profile = state["profiles"].setdefault(str(root), {"files": {}})
            _claim_legacy(root, profile, layout)
            owned = {_path_key(Path(relative)): relative for relative in profile["files"]}
            pending = profile.get("pending")
            if pending is not None:
                target = _destination(root, _relative_path(pending["path"]))
                if _file_hash(target) == pending["sha256"]:
                    key = _path_key(Path(pending["path"]))
                    previous = owned.get(key)
                    if previous is not None and previous != pending["path"]:
                        del profile["files"][previous]
                    profile["files"][pending["path"]] = pending["sha256"]
                    owned[key] = pending["path"]
                del profile["pending"]
            _write_state(layout, series, state)
            desired_keys = {_path_key(Path(relative)) for relative in files}
            for relative in sorted(profile["files"]):
                if _path_key(Path(relative)) in desired_keys:
                    continue
                target = _destination(root, _relative_path(relative))
                if _file_hash(target) is not None:
                    target.unlink()
                del profile["files"][relative]
                _write_state(layout, series, state)
            for relative, (origin, digest) in files.items():
                key = _path_key(Path(relative))
                previous = owned.get(key)
                if previous is not None and previous != relative:
                    profile["files"][relative] = profile["files"].pop(previous)
                    owned[key] = relative
                    _write_state(layout, series, state)
                target = _destination(root, _relative_path(relative))
                if _file_hash(target) == digest:
                    if profile["files"].get(relative) != digest:
                        profile["files"][relative] = digest
                        _write_state(layout, series, state)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                profile["pending"] = {"path": relative, "sha256": digest}
                _write_state(layout, series, state)
                handle, temporary_name = tempfile.mkstemp(prefix=".tls-tvpaint-", dir=target.parent)
                os.close(handle)
                temporary = Path(temporary_name)
                try:
                    shutil.copyfile(origin, temporary)
                    if sha256_file(temporary) != digest:
                        raise LocaliserError(f"TVPaint bundle file changed during deployment: {origin}")
                    os.replace(temporary, target)
                finally:
                    temporary.unlink(missing_ok=True)
                profile["files"][relative] = digest
                del profile["pending"]
                _write_state(layout, series, state)
        state.update({
            "in_progress": False, "release_id": release_id, "deployment_layout": DEPLOYMENT_LAYOUT,
            "active_profiles": [str(path) for path in targets],
        })
        _write_state(layout, series, state)
    except OSError as exc:
        raise LocaliserError(f"TVPaint profile deployment failed: {exc}") from exc
