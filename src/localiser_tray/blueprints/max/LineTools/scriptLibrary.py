"""Discover scripts without executing them, and run a selected script on demand."""
import logging
import re
import runpy
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger("tls.max.line_tools.library")
SCRIPT_SUFFIXES = {".py", ".ms", ".mse"}
RAN, FAILED = "ran", "failed"


@dataclass(frozen=True)
class Script:
    section: str
    file_name: str
    title: str


@dataclass(frozen=True)
class Section:
    name: str
    title: str
    scripts: list[Script]


@dataclass(frozen=True)
class Library:
    top_level: list[Script]
    sections: list[Section]


def make_nice_name(name: str) -> str:
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    name = re.sub(r"([A-Z])([A-Z][a-z])", r"\1 \2", name)
    return " ".join(name.replace("_", " ").split()).title()


def default_root() -> Path:
    return Path(__file__).resolve().parent


def scan(root: Path | None = None) -> Library:
    root = Path(root) if root is not None else default_root()
    folders = sorted(
        (item for item in root.iterdir() if item.is_dir() and not item.name.startswith((".", "__"))),
        key=lambda item: (not item.name.startswith("_"), item.name.casefold()),
    )
    top_level, sections = [], []
    for folder in folders:
        scripts = [
            Script(folder.name, item.name, make_nice_name(item.stem))
            for item in sorted(folder.iterdir(), key=lambda item: item.name.casefold())
            if item.is_file() and item.suffix.lower() in SCRIPT_SUFFIXES and not item.name.startswith((".", "__"))
        ]
        if folder.name.startswith("_"):
            top_level.extend(scripts)
        elif scripts:
            sections.append(Section(folder.name, make_nice_name(folder.name), scripts))
    return Library(top_level, sections)


def run_script(section: str, file_name: str, root: Path | None = None, notify=None) -> str:
    root = (Path(root) if root is not None else default_root()).resolve()
    try:
        path = (root / section / file_name).resolve()
        if path.parent.parent != root or path.suffix.lower() not in SCRIPT_SUFFIXES:
            raise ValueError("choose a script directly inside a script-library section")
        if not path.is_file():
            raise FileNotFoundError(f"Script not found: {path}")
        if path.suffix.lower() == ".py":
            runpy.run_path(str(path), run_name="__main__")
        else:
            from pymxs import runtime as rt

            rt.fileIn(str(path), quiet=True)
    except Exception as exc:
        log.exception("[LINE SCRIPT][%s] %s failed", section, file_name)
        if notify is not None:
            notify(f"{file_name} failed: {exc}\n\nSee the MAXScript Listener for details.")
        return FAILED
    print(f"[LINE SCRIPT][{section}] {file_name}")
    return RAN
