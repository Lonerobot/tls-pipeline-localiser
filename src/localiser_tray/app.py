"""The tray app: keeps the local pipeline bundles current and lets a user choose what to keep current.

It calls the localiser core and nothing else; every decision it makes lives in `model`, which has no Qt in it.
A check runs when the app starts and then whenever the configured interval has passed, off the UI thread.
"""
import os
import sys
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping

from PySide6.QtCore import QLockFile, QObject, QStandardPaths, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QPalette
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from localiser import (
    ZippedSourceError,
    apply_hosts,
    available_releases,
    can_edit_studio,
    clean_legacy_dev_copies,
    clone_bundle,
    install_pipeline_code,
    list_clones,
    pipeline_root,
    publish_to_repository,
    read_overrides,
    read_status,
    save_local_config,
    set_override,
    set_studio_bundle,
    studio_entries,
)
from localiser.config import LocalConfig, default_pipeline_root, load_local_config, managed_repository
from localiser.branding import Branding, BrandingLogoError, cached_branding, refresh_branding
from localiser.errors import ConfigError, LocaliserError
from localiser.hosts import HOSTS, ICONS_DIR
from localiser.install_code import pipeline_source
from localiser.launch import launch_host
from localiser.repository import WebRepository
from localiser.studio import create_studio_repository

from . import model
from .blueprint import blueprint_sources
from .icons import level_icon, status_icon, studio_logo_pixmap, validate_logo_rendering
from .launcher import LauncherWindow
from .notification import ACCENT, OVERRIDE_ACCENT, NotificationManager
from .version import __version__
from .window import MainWindow, releases_location

TICK_SECONDS = 60  # how often to ask whether a check is due; cheap, it only reads the status file
APP_NAME = "THE LINE Pipeline"
INTERNAL_STUDIO_REPOSITORY = r"P:\pipeline\repository"


def apply_dark_theme(app: QApplication) -> None:
    """Use the same widget style and colours regardless of the desktop's theme."""
    app.setStyle("Fusion")
    palette = app.style().standardPalette()
    for role, colour in (
        (QPalette.ColorRole.Window, "#262626"),
        (QPalette.ColorRole.WindowText, "#d8dce2"),
        (QPalette.ColorRole.Base, "#1e1e1e"),
        (QPalette.ColorRole.AlternateBase, "#303030"),
        (QPalette.ColorRole.Text, "#d8dce2"),
        (QPalette.ColorRole.Button, "#333333"),
        (QPalette.ColorRole.ButtonText, "#d8dce2"),
        (QPalette.ColorRole.ToolTipBase, "#333333"),
        (QPalette.ColorRole.ToolTipText, "#d8dce2"),
        (QPalette.ColorRole.BrightText, "#ffffff"),
        (QPalette.ColorRole.Highlight, "#ff391e"),
        (QPalette.ColorRole.HighlightedText, "#ffffff"),
        (QPalette.ColorRole.Link, "#ff6a52"),
        (QPalette.ColorRole.PlaceholderText, "#999999"),
        (QPalette.ColorRole.Light, "#484848"),
        (QPalette.ColorRole.Midlight, "#3b3b3b"),
        (QPalette.ColorRole.Mid, "#222222"),
        (QPalette.ColorRole.Dark, "#181818"),
        (QPalette.ColorRole.Shadow, "#101010"),
    ):
        palette.setColor(role, QColor(colour))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor("#7a7f87"))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Highlight, QColor("#484848"))
    app.setPalette(palette)


class Manager(QObject):
    cycleFinished = Signal(object, bool)  # CycleResult, whether the user asked for it
    cycleFailed = Signal(str, bool)
    progressChanged = Signal(int, int, str)  # done, total, what is being worked on; emitted from the worker thread
    createFinished = Signal(str)  # the folder made
    createFailed = Signal(str)
    publishFinished = Signal(str, str)  # what to tell the user, the release's folder
    publishFailed = Signal(str)
    zipFound = Signal(dict, str)  # the request, and what was found: the source holds a zipped bundle
    releasesReady = Signal(str, list)  # host, its ReleaseChoices
    studioReady = Signal(object, object)  # the studio config's entries (a dict keyed by tuples), (can it be edited, why not)
    studioWritten = Signal(bool, str)  # whether a studio change worked, and what to tell the user
    brandingReady = Signal(object, object, str)

    def __init__(self, environ: Mapping[str, str] | None = None):
        super().__init__()
        self.environ = dict(os.environ if environ is None else environ)
        self.config: LocalConfig | None = None
        self.branding = Branding()
        self.branding_problem = ""
        self._branding_inflight = False
        self.problem = ""
        self.settings_warning = ""
        self.root: Path | None = None
        self.busy = False
        self.creating = False
        self._syncing = False
        self.level = model.LEVEL_IDLE
        self.summary = ""
        self._notified: set = set()
        self._first_run = False

        self.window = MainWindow()
        self.launcher = LauncherWindow()
        self.notifications = NotificationManager()
        self.tray = QSystemTrayIcon(status_icon(self.level))
        self._build_menu()
        self.tray.activated.connect(self._tray_activated)
        self.launcher.launchRequested.connect(self.launch)
        self.launcher.consoleLaunchRequested.connect(lambda host, series: self.launch(host, series, show_console=True))
        self.window.status.syncRequested.connect(lambda: self.start_cycle(manual=True, sync=True))
        self.window.status.launchRequested.connect(self.launch)
        self.window.status.overrideRequested.connect(self.change_override)
        self.window.create.createRequested.connect(self.create_bundle)
        self.window.settings.saveRequested.connect(self.save_settings)
        self.window.create.createRepositoryRequested.connect(self.create_repository)
        self.window.on_revert(self.reload)
        self.cycleFinished.connect(self._finished)
        self.cycleFailed.connect(self._failed)
        self.progressChanged.connect(self._progress)
        self.createFinished.connect(self._created)
        self.createFailed.connect(self._create_failed)
        self.window.create.publishRequested.connect(self.publish_bundle)
        self.publishFinished.connect(self._published)
        self.publishFailed.connect(self._publish_failed)
        self.zipFound.connect(self._zip_found)
        self.releasesReady.connect(self._releases_ready)
        self.studioReady.connect(self._studio_ready)
        self.studioWritten.connect(self._studio_written)
        self.brandingReady.connect(self._branding_ready)
        self.window.adminChanged.connect(self._admin_changed)
        self.window.status.studioReleaseRequested.connect(self.change_studio_release)
        self.window.create.hostChanged.connect(self.refresh_releases)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)

    # setup ---------------------------------------------------------------------------------------

    def _build_menu(self):
        menu = QMenu()
        self.host_actions = {}
        self.host_separator = menu.addSeparator()
        self.host_separator.setVisible(False)
        launcher = menu.addAction("Launcher", self._show_launcher)
        font = launcher.font()
        font.setBold(True)
        launcher.setFont(font)
        menu.addSeparator()
        self.status_action = menu.addAction("Starting...")
        self.status_action.setEnabled(False)
        self.sync_action = menu.addAction("Update now", lambda: self.start_cycle(manual=True, sync=True))
        menu.addSeparator()
        menu.addAction("Settings...", self.open_settings)
        menu.addAction("Quit", QApplication.quit)
        self.menu = menu
        menu.aboutToShow.connect(self._refresh_launcher)
        self.tray.setContextMenu(menu)

    def _refresh_launcher(self):
        choices = model.launcher_choices(self.config)
        overrides = read_overrides(self.config) if self.config else {}
        self.launcher.show_choices(choices, overrides)
        for action in self.host_actions.values():
            self.menu.removeAction(action)
            action.deleteLater()
        self.host_actions = {}
        for host, series in choices:
            info = HOSTS.get(host)
            icon = QIcon(str(info.icon)) if info and info.icon else level_icon(model.LEVEL_IDLE)
            action = QAction(icon, f"Run {model.display_name(host)} {series}", self.menu)
            override = overrides.get(f"{host}/{series}")
            action.setToolTip(f"Override: {override}" if override else f"Launch {model.display_name(host)} {series}")
            action.triggered.connect(lambda _=False, h=host, s=series: self.launch(h, s))
            self.menu.insertAction(self.host_separator, action)
            self.host_actions[(host, series)] = action
        self.host_separator.setVisible(bool(choices))

    def _show_launcher(self):
        self._refresh_launcher()
        self.menu.close()
        self.launcher.bring_to_front()

    def start(self, show_window: bool = False):
        self.reload()
        self.tray.show()
        self.timer.start(TICK_SECONDS * 1000)
        if self.config is None or self._first_run:
            self.window.show_settings()
        elif show_window:
            self.window.bring_to_front()
        self._tick()

    def reload(self):
        """Read the config and the versions found on this computer, and refresh what the window shows."""
        self.config, self.problem = None, ""
        try:
            self.root = pipeline_root(self.environ)
        except ConfigError:
            self.root = default_pipeline_root(self.environ)
        self._first_run = self.root is not None and not (self.root / "config.json").exists()
        default_bundles = None
        if self._first_run:
            try:
                default_bundles = releases_location(QStandardPaths.StandardLocation.DocumentsLocation)
            except ValueError as exc:
                self.problem = f"Cannot determine the Documents folder: {exc} Choose a local releases folder."
        managed = managed_repository(self.environ)
        if self.root is not None and self._first_run and managed and default_bundles is not None:
            try:
                save_local_config(self.root / "config.json", {"bundle_repository": default_bundles}, self.environ)
            except (ConfigError, OSError) as exc:
                self.problem = str(exc)
        if self.root is None:
            self.problem = "No place to keep the pipeline could be found for this user."
        elif not (self.root / "config.json").exists():
            self.problem = self.problem or "Review the settings below and save to get started."
        else:
            try:
                self.config = load_local_config(self.root / "config.json", self.environ)
            except ConfigError as exc:
                self.problem = str(exc)
        warning = self.problem
        install_problem = ""
        if self.root is not None:
            try:
                install_pipeline_code(self.root)  # keeps the stubs and core in the root current, so a launch finds them
            except (LocaliserError, OSError) as exc:
                install_problem = f"The pipeline files could not be installed into {self.root}: {exc}"
        if install_problem:
            warning = install_problem
        elif self.config and not (self.root / "bootstrap").is_dir():
            warning = f"The pipeline files are missing from {self.root}; applications can't load it until it is installed."
        self.settings_warning = warning
        self.window.settings.load(self.config, model.host_choices(self.config), warning)
        remote = self.config.remote_repository if self.config else None
        self.window.status.set_https(isinstance(remote, WebRepository) and remote.base_url.startswith("https://"))
        if self.config is None and self._first_run:
            settings = self.window.settings
            if default_bundles is not None:
                settings.bundles.setText(str(default_bundles))
            if managed:
                settings.remote.setText(managed)
                settings.remote.setReadOnly(True)
                settings.remote_choose.setEnabled(False)
                settings.remote_note.setVisible(True)
            elif sys.platform == "win32":
                settings.remote.setText(INTERNAL_STUDIO_REPOSITORY)
        self._load_branding()
        if self.config:
            self.refresh_branding()
        if self.config:
            try:
                clean_legacy_dev_copies(self.config)  # throwaway copies older versions made at every start
            except OSError:
                pass
        self._refresh_launcher()
        self._show_last_status()

    def _show_last_status(self):
        document = read_status(self.config) if self.config else None
        entries = [model.EntryStatus(**entry) for entry in (document or {}).get("entries", [])]
        self.window.status.show_entries(
            entries, model.parse_time((document or {}).get("checked_at")), *self._override_view()
        )
        self.refresh_releases()
        self._refresh_bundles()
        if self.config is None:
            self._set_level(model.LEVEL_IDLE, self.problem)
        else:
            self._set_level(*model.overall(entries))

    def _refresh_bundles(self):
        """The bundles in the dev folder, which the Create tab can publish from."""
        clones = {host: list_clones(self.config, host) for host in HOSTS} if self.config else {}
        self.window.create.set_bundles(clones)
        self.window.create.set_dev_folder(self.config.bundle_repository / "dev" if self.config else None)

    def _override_view(self):
        """What the Status tab needs to offer overrides: the saved overrides and the bundles each host has."""
        if self.config is None:
            return {}, {}
        return read_overrides(self.config), {host: list_clones(self.config, host) for host in HOSTS}

    # scheduling ----------------------------------------------------------------------------------

    def _tick(self):
        if self.busy or self.config is None:
            return
        if model.is_due(read_status(self.config), self.config.check_interval_minutes):
            self.start_cycle(manual=False)

    def start_cycle(self, manual: bool, sync: bool = False):
        if self.busy:
            return
        if self.config is None:
            if manual:
                self.window.show_settings()
            return
        self.refresh_branding()
        self._syncing = sync
        self._set_busy(True)

        def work():
            try:
                config = load_local_config(self.root / "config.json", self.environ)  # a fresh read: edits and installs apply
                run = model.sync_now if sync else model.run_cycle
                result = run(config, self.environ, progress=self.progressChanged.emit)
            except Exception as exc:  # the worker must report, never die silently
                self.cycleFailed.emit(str(exc), manual)
            else:
                self.cycleFinished.emit(result, manual)

        threading.Thread(target=work, name="pipeline-cycle", daemon=True).start()

    def _set_busy(self, busy: bool):
        self.busy = busy
        self.window.status.set_busy(busy)
        self.sync_action.setEnabled(not busy)
        if busy:
            self.status_action.setVisible(True)
            self.status_action.setText("Updating..." if self._syncing else "Checking...")
            self.window.show_progress("Updating..." if self._syncing else "Checking...")
        else:
            self.window.hide_progress()

    def _progress(self, done: int, total: int, label: str):
        """Worker progress, delivered on the UI thread: a bar counting entries, and the same words in the tray."""
        if not self.busy or not total:
            return
        verb = "Updating" if self._syncing else "Checking"
        text = f"{verb} {label} ({min(done + 1, total)} of {total})" if done < total else f"{label}..."
        self.window.show_progress(text, done, total)
        self.status_action.setText(text)
        self.tray.setToolTip(f"{self.app_name}\n{text}")

    # results -------------------------------------------------------------------------------------

    def _finished(self, result, manual: bool):
        self._set_busy(False)
        self.reload_config_only()
        self._refresh_launcher()
        self.window.status.show_entries(result.entries, datetime.now(timezone.utc), *self._override_view())
        self.refresh_releases()
        self._set_level(*model.overall(result.entries))
        if result.changes:
            self.notify(self.app_name, model.change_message(result.changes), duration=10000)
        elif result.level == model.LEVEL_UPDATE:
            waiting = frozenset((e.host, e.series, e.target) for e in result.entries if model.needs_sync(e))
            if waiting not in self._notified:  # once per set of updates, not on every check
                self._notified.add(waiting)
                self.notify(self.app_name, self.summary, duration=8000)
        elif manual and result.level == model.LEVEL_OK:
            self.notify(self.app_name, self.summary)

    def _failed(self, message: str, manual: bool):
        self._set_busy(False)
        self._set_level(model.LEVEL_PROBLEM, "The last check failed")
        if manual:
            self.window.show_error("Check failed", message)

    def reload_config_only(self):
        try:
            self.config = load_local_config(self.root / "config.json", self.environ)
        except (ConfigError, OSError):
            pass

    def _set_level(self, level: str, summary: str):
        self.level, self.summary = level, summary
        self.tray.setIcon(status_icon(level))
        self.window.set_level(level)
        self.launcher.setWindowIcon(status_icon(level))
        self.tray.setToolTip(f"{self.app_name}\n{summary}")
        self.status_action.setText(summary)
        self.status_action.setVisible(level != model.LEVEL_OK)  # a healthy pipeline needs no status line

    def _tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self._show_launcher()

    # launching, overrides and creating bundles --------------------------------------------------

    def change_override(self, host: str, series: str, tag):
        """Launch `host` `series` from the bundle `tag` (remembered), or back to the studio release when None."""
        if self.config is None:
            return
        try:
            set_override(self.config, host, series, tag)
        except (LocaliserError, OSError) as exc:
            self.window.show_error("Can't change the override", str(exc))
        self.window.status.show_entries(
            self.window.status.entries, self.window.status.checked_at, *self._override_view()
        )
        self._refresh_launcher()

    def create_bundle(self, request: dict):
        """Make a bundle in the dev folder, off the UI thread, and say where it is when it's done."""
        if self.config is None:
            self.window.create.show_result(False, "Set the pipeline repository on the Settings tab first.")
            return
        if self.creating:
            return
        self.creating = True
        self.window.create.set_busy(True)
        self.window.show_progress("Creating...")
        config = self.config

        def work():
            try:
                if not request.get("tag"):
                    raise ConfigError("Enter a version tag for the new bundle.")
                if "release" in request:
                    if not request["release"]:
                        raise ConfigError("Choose the published release to start from.")
                elif not request.get("blueprint") and not request.get("source"):
                    raise ConfigError("Choose the bundle source folder to start from.")
                source, shared = (
                    blueprint_sources(request["host"]) if request.get("blueprint")
                    else (request.get("source"), request.get("shared", ()))
                )
                folder = clone_bundle(
                    config, request["host"], request["tag"], release=request.get("release"),
                    source=source, shared=shared, unzip=request.get("unzip", False),
                    omit_placeholders=bool(request.get("blueprint")),
                )
            except ZippedSourceError as exc:  # not a failure: ask whether to unzip it
                self.zipFound.emit(request, str(exc))
            except Exception as exc:  # the worker must report, never die silently
                self.createFailed.emit(str(exc))
            else:
                self.createFinished.emit(str(folder))

        threading.Thread(target=work, name="pipeline-create", daemon=True).start()

    def _zip_found(self, request: dict, message: str):
        self._create_done()
        if self.window.confirm("Zipped bundle", f"{message}.\n\nUnzip it and start from what is inside?"):
            self.create_bundle({**request, "unzip": True})
        else:
            self.window.create.show_result(False, "Nothing was created: the source folder holds a zipped bundle.")

    def _created(self, folder: str):
        self._create_done()
        self.window.create.show_result(True, f"Created {folder}", folder)
        self._refresh_bundles()
        self.window.status.show_entries(
            self.window.status.entries, self.window.status.checked_at, *self._override_view()
        )
        self.refresh_releases()

    def refresh_releases(self, host: str | None = None):
        """Look up the published releases of `host` off the UI thread, since listing the repository can be slow on a
        share. By default the application chosen on the Create tab, or every application in admin mode."""
        if self.config is None:
            return
        hosts = [host] if host else (list(HOSTS) if self.window.admin else [self.window.create.host.currentData()])
        config = self.config

        def work(name):
            try:
                choices = available_releases(config, name)
            except Exception:  # a list that can't be made is an empty one, never a crash
                choices = []
            self.releasesReady.emit(name, choices)

        for name in hosts:
            threading.Thread(target=work, args=(name,), name="pipeline-releases", daemon=True).start()

    def _releases_ready(self, host: str, choices: list):
        self.window.create.set_host_releases(host, choices)
        self.window.status.set_release_choices(host, choices)

    # admin mode ----------------------------------------------------------------------------------

    def open_settings(self):
        """The tray menu's Settings...: holding Shift opens the manager in admin mode, otherwise normally."""
        self.window.set_admin(bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier))
        self.window.bring_to_front()

    def _admin_changed(self, admin: bool):
        if admin:
            self.refresh_studio()
            self.refresh_releases()
        self.window.status.show_entries(
            self.window.status.entries, self.window.status.checked_at, *self._override_view()
        )

    def refresh_studio(self):
        """Read the studio config's entries, and whether it can be edited, off the UI thread (it is on a share)."""
        if self.config is None:
            return
        config = self.config

        def work():
            try:
                entries, editable = studio_entries(config), can_edit_studio(config)
            except (LocaliserError, OSError) as exc:
                entries, editable = {}, (False, str(exc))
            self.studioReady.emit(entries, editable)

        threading.Thread(target=work, name="pipeline-studio", daemon=True).start()

    def _studio_ready(self, entries, editable):
        self.window.status.set_studio_view(entries, editable)

    def change_studio_release(self, host: str, series: str, release):
        """Admin: select `release` (or no bundle) for `host` `series` in the studio config, then update."""
        if self.config is None or not self.window.admin:
            return
        if self.busy:
            self.window.show_error("Please wait", "A check or update is running; try again when it has finished.")
            self.refresh_studio()
            return
        config = self.config
        name = f"{model.display_name(host)} {series}"
        self.window.show_progress("Changing the studio release...")

        def work():
            try:
                set_studio_bundle(config, host, series, release)
            except (LocaliserError, OSError) as exc:
                self.studioWritten.emit(False, f"Can't change {name}: {exc}")
            else:
                self.studioWritten.emit(True, f"{name} now uses {release or 'no bundle'}")

        threading.Thread(target=work, name="pipeline-studio-write", daemon=True).start()

    def _studio_written(self, ok: bool, message: str):
        self.window.hide_progress()
        self.refresh_studio()
        if not ok:
            self.window.show_error("Studio config", message)
            return
        self.notify("Studio release changed", message, accent=OVERRIDE_ACCENT)
        self._notified.clear()
        self.start_cycle(manual=True, sync=True)

    def _create_failed(self, message: str):
        self._create_done()
        self.window.create.show_result(False, message)

    def publish_bundle(self, request: dict):
        """Publish a bundle as a new release of the studio repository, after asking: it can't be undone."""
        if self.config is None:
            self.window.create.show_result(False, "Set the pipeline repository on the Settings tab first.")
            return
        if self.creating:
            return
        problem = None
        if not request.get("version"):
            problem = "Enter the version to publish."
        elif "bundle" in request and not request["bundle"]:
            problem = "Choose the development bundle to publish."
        elif "bundle" not in request and not request.get("source"):
            problem = "Choose the bundle source folder to publish."
        if problem:
            self.window.create.show_result(False, problem)
            return
        name = f"{model.display_name(request['host'])} {request['version']}"
        where = getattr(self.config.remote_repository, "location", None) or str(self.config.remote_repository)
        if not self.window.confirm(
            "Publish to the studio repository",
            f"Publish {name} to\n{where}?\n\nA published release can't be changed or removed afterwards.",
        ):
            return
        self.creating = True
        self.window.create.set_busy(True)
        self.window.show_progress("Publishing...")
        config = self.config

        def work():
            try:
                _, folder = publish_to_repository(
                    config, request["host"], request["version"], bundle=request.get("bundle"),
                    source=request.get("source"), shared=request.get("shared", ()),
                )
            except Exception as exc:  # the worker must report, never die silently
                self.publishFailed.emit(str(exc))
            else:
                self.publishFinished.emit(f"Published {name} to {where}. Nothing uses it until the studio config's "
                                          f"bundle_version selects it.", str(folder))

        threading.Thread(target=work, name="pipeline-publish", daemon=True).start()

    def _published(self, message: str, folder: str):
        self._create_done()
        self.window.create.show_result(True, message, folder)
        self.refresh_releases()

    def _publish_failed(self, message: str):
        self._create_done()
        self.window.create.show_result(False, message)

    def _create_done(self):
        self.creating = False
        if not self.busy:
            self.window.hide_progress()
        self.window.create.set_busy(False)

    def launch(self, host: str, series: str, *, show_console: bool = False):
        """Start the application with the pipeline environment (supplied to that process only), without waiting."""
        if self.root is None:
            self.window.show_error("Can't launch", self.problem)
            return
        name = f"{model.display_name(host)} {series}"
        try:
            config = load_local_config(self.root / "config.json", self.environ)
            launch_host(host, series, config, self.environ, show_console=show_console)
        except (LocaliserError, OSError) as exc:
            self.window.show_error(f"Can't launch {name}", str(exc))
            return
        info = HOSTS.get(host)
        override = read_overrides(config).get(f"{host}/{series}")
        selected = next((e.selected for e in self.window.status.entries if (e.host, e.series) == (host, series)), None)
        detail = f"Override: {override}" if override else (f"Pipeline {selected}" if selected else "")
        self.notify(
            f"Launching {name}", detail, info.icon if info else None, 3500,
            OVERRIDE_ACCENT if override else ACCENT,
        )

    def notify(self, title: str, message: str = "", icon=None, duration: int = 4000, accent: str = ACCENT):
        """A popup above the taskbar; with no icon given it carries the pipeline's own."""
        self.notifications.show(title, message, icon if icon is not None else status_icon(self.level), duration, accent)

    # settings ------------------------------------------------------------------------------------

    @property
    def app_name(self):
        return f"{self.branding.name} Pipeline"

    def _apply_branding(self, branding):
        self.branding = branding
        self.window.set_branding(branding)
        self.launcher.set_branding(branding)
        self._set_level(self.level, self.summary)

    def _load_branding(self):
        self.branding_problem = ""
        try:
            branding = cached_branding(self.config) if self.config else Branding()
        except (ConfigError, OSError) as exc:
            branding = Branding()
            self.branding_problem = f"Studio branding cache: {exc}"
        self._apply_branding(branding)
        self._show_branding_warning()

    def _show_branding_warning(self):
        warning = "\n".join(part for part in (self.settings_warning, self.branding_problem) if part)
        self.window.settings.warning.setText(warning)
        self.window.settings.warning.setVisible(bool(warning))

    def refresh_branding(self):
        if self.config is None or self._branding_inflight:
            return
        config = self.config
        self._branding_inflight = True

        def work():
            try:
                branding = refresh_branding(config, validate_logo_rendering)
            except BrandingLogoError as exc:
                self.brandingReady.emit(config, Branding(exc.name), str(exc))
            except (ConfigError, OSError, UnicodeError) as exc:
                self.brandingReady.emit(config, None, str(exc))
            except Exception as exc:  # report unexpected worker failures rather than leaving refresh stuck
                self.brandingReady.emit(config, None, f"unexpected error: {exc}")
            else:
                self.brandingReady.emit(config, branding, "")

        threading.Thread(target=work, name="pipeline-branding", daemon=True).start()

    def _branding_ready(self, config, branding, problem):
        self._branding_inflight = False
        if self.config is None:
            return
        if (config.remote_repository, config.bundle_repository) != (self.config.remote_repository, self.config.bundle_repository):
            self.refresh_branding()
            return
        if branding and branding.logo and studio_logo_pixmap(branding, 64, 64) is None:
            problem = "The configured studio logo could not be rendered."
            branding = Branding(branding.name)
        elif branding is None and problem:
            branding = Branding(self.branding.name)
        if branding:
            self._apply_branding(branding)
        self.branding_problem = f"Studio branding: {problem}" if problem else ""
        self._show_branding_warning()

    def create_repository(self, folder: str, name: str, logo: str):
        if self.root is None:
            self.window.show_error("Can't create repository", self.problem)
            return
        if managed_repository(self.environ):
            self.window.show_error("Can't create repository", "The repository is controlled by your organisation.")
            return
        if not folder:
            self.window.show_error("Can't create repository", "Choose a repository folder.")
            return
        if self.config is None and not self.window.settings.bundles.text().strip():
            self.window.show_error("Can't create repository", "Choose a local releases folder in Settings.")
            return
        try:
            path = create_studio_repository(Path(folder), name, Path(logo) if logo else None, validate_logo_rendering)
        except (ConfigError, OSError) as exc:
            self.window.show_error("Can't create repository", str(exc))
            return
        hosts, other = self.window.settings.values()
        other["remote_repository"] = str(path.parent)
        try:
            apply_hosts(self.root, hosts, other, self.environ)
        except (LocaliserError, OSError) as exc:
            self.window.show_error("Repository created, but settings could not be saved", f"{path} was created. {exc}")
            return
        self.reload()
        self.window.create.show_result(True, f"Created repository: {path}", path.parent)
        self.start_cycle(manual=True, sync=True)

    def save_settings(self, hosts: dict, other: dict):
        """Write the config and the per-application entries in one step, then update straight away."""
        if self.root is None:
            self.window.show_error("Can't save", self.problem)
            return
        if self.config is None and not other.get("bundle_repository"):
            self.window.show_error("Can't save settings", "Choose a local releases folder.")
            return
        try:
            apply_hosts(self.root, hosts, other, self.environ)
        except (LocaliserError, OSError) as exc:
            self.window.show_error("Can't save settings", str(exc))
            return
        self.reload()
        self._notified.clear()
        self.start_cycle(manual=True, sync=True)


def acquire_single_instance() -> QLockFile | None:
    """A lock so a second launch (at login and from a shortcut, say) doesn't start a second tray icon."""
    lock = QLockFile(str(Path(tempfile.gettempdir()) / "theline-pipeline-manager.lock"))
    lock.setStaleLockTime(0)  # a lock left by a crashed run is never held against a new launch
    return lock if lock.tryLock(100) else None


def main(argv=None) -> int:
    argv = list(sys.argv if argv is None else argv)
    smoke_test = "--smoke-test" in argv
    app = QApplication(argv)
    apply_dark_theme(app)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setQuitOnLastWindowClosed(False)  # the tray keeps it alive
    if smoke_test:
        expected_version = next(
            (argument.split("=", 1)[1] for argument in argv if argument.startswith("--expected-version=")),
            __version__,
        )
        if app.applicationVersion() != expected_version:
            raise LocaliserError(
                f"The packaged application version is {app.applicationVersion()}, expected {expected_version}"
            )
        source = pipeline_source()
        if source is None or not (ICONS_DIR / "TheLineLogo.svg").is_file():
            raise LocaliserError("The packaged pipeline payload or logo is missing")
        for host in HOSTS:
            blueprint_sources(host)
        with tempfile.TemporaryDirectory(prefix="theline-payload-") as directory:
            install_pipeline_code(Path(directory))
        window = MainWindow()
        if window.settings.version_label.text() != f"Application version: {expected_version}":
            raise LocaliserError("The packaged settings do not show the running application version")
        return 0
    lock = acquire_single_instance()
    if lock is None:
        print(f"{APP_NAME} is already running.")
        return 0
    if not QSystemTrayIcon.isSystemTrayAvailable():
        print("No system tray is available on this desktop; the window opens instead.")
    manager = Manager()
    manager.start(show_window="--show" in argv or "--admin" in argv or not QSystemTrayIcon.isSystemTrayAvailable())
    if "--admin" in argv:  # for testing: the same as holding Shift on Settings...
        manager.window.set_admin(True)
    code = app.exec()
    lock.unlock()
    return code
