"""The Create tab: create a repository, make a local bundle, or publish a studio release."""
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from localiser.hosts import HOSTS

from .icons import folder_icon, mode_icon
from .widgets import open_folder, with_browse

LOCAL, PUBLISH, REPOSITORY = "local", "publish", "repository"
ACCENT = "#49b7a5"


def _folder_button(accessible_name: str) -> QToolButton:
    button = QToolButton()
    button.setIcon(folder_icon())
    button.setIconSize(QSize(20, 20))
    button.setAutoRaise(True)
    button.setAccessibleName(accessible_name)
    return button


MODE_STYLE = """
QPushButton#mode {
    background-color: #2b2b2b; border: 1px solid #484848; border-left: 4px solid #484848; text-align: left;
}
QPushButton#mode:hover { background-color: #333333; }
QPushButton#mode:checked { border-color: %(accent)s; background-color: #263b38; }
QLabel { background: transparent; border: none; }
QLabel#modeTitle { color: #ffffff; font-size: 12px; font-weight: 600; }
QLabel#modeInfo { color: #c8c8c8; font-size: 12px; }
""" % {"accent": ACCENT}


class ModeButton(QPushButton):
    """A big check button: an icon on the left, a title and a line of smaller text, like the popups."""

    def __init__(self, kind: str, title: str, info: str):
        super().__init__()
        self.setObjectName("mode")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(78)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(6)
        icon = QLabel()
        icon.setFixedSize(28, 28)
        icon.setPixmap(mode_icon(kind).pixmap(28, 28))
        text = QVBoxLayout()
        text.setSpacing(2)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("modeTitle")
        self.title_label.setWordWrap(True)
        self.info_label = QLabel(info)
        self.info_label.setObjectName("modeInfo")
        self.info_label.setWordWrap(True)
        text.addStretch(1)
        text.addWidget(self.title_label)
        text.addWidget(self.info_label)
        text.addStretch(1)
        layout.addWidget(icon)
        layout.addLayout(text, 1)
        for child in (icon, self.title_label, self.info_label):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)


class CreatePage(QWidget):
    """What do you want to create? Either a local bundle in the dev folder, to edit and run in place, or a new
    release published to the studio repository from a dev bundle or a source folder."""

    createRequested = Signal(dict)  # host, tag and either release or source (+ shared)
    publishRequested = Signal(dict)  # host, version and either bundle or source (+ shared)
    createRepositoryRequested = Signal(str, str, str)
    hostChanged = Signal(str)  # the application chosen: the releases offered need refreshing

    def __init__(self):
        super().__init__()
        self.setStyleSheet(MODE_STYLE)
        self.releases = {}  # host -> ReleaseChoices to offer
        self.bundles = {}  # host -> tags of the bundles in the dev folder
        self.folder = None
        self.dev_folder: Path | None = None
        self._version_edited = False

        self.mode_local = ModeButton(LOCAL, "A local pipeline bundle", "Develop new features")
        self.mode_publish = ModeButton(PUBLISH, "Publish new studio bundle", "Publish a new studio release")
        self.mode_repository = ModeButton(REPOSITORY, "Create repository", "Set up a studio repository")
        group = QButtonGroup(self)
        group.setExclusive(True)
        group.addButton(self.mode_local)
        group.addButton(self.mode_publish)
        group.addButton(self.mode_repository)
        self.mode_local.setChecked(True)
        modes = QHBoxLayout()
        modes.setSpacing(10)
        modes.addWidget(self.mode_local, 1)
        modes.addWidget(self.mode_publish, 1)
        modes.addWidget(self.mode_repository, 1)
        question = QLabel("What do you want to create?")
        question.setStyleSheet("font-size: 15px; font-weight: bold;")

        self.host = QComboBox()
        for name, info in HOSTS.items():
            self.host.addItem(info.display_name, name)
        self.host_icon = QLabel()
        self.host_icon.setFixedSize(40, 40)
        self.host_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.open_dev = _folder_button("Open development bundles folder")
        self.open_dev.clicked.connect(self._open_dev_folder)
        self.set_dev_folder(None)
        host_row = QWidget()
        host_layout = QHBoxLayout(host_row)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.addWidget(self.host_icon)
        host_layout.addWidget(self.host, 1)
        host_layout.addWidget(self.open_dev)
        self.application = QWidget()
        application = QFormLayout(self.application)
        application.setContentsMargins(0, 0, 0, 0)
        application.addRow("Application", host_row)
        self._update_host_icon()

        self.local_panel = self._build_local()
        self.publish_panel = self._build_publish()
        self.repository_panel = self._build_repository()

        self.result = QLabel()
        self.result.setWordWrap(True)
        self.open_folder = _folder_button("Open result folder")
        self.open_folder.setVisible(False)
        self.create_button = QPushButton("Create bundle")
        self.publish_button = QPushButton("Publish bundle")
        self.repository_button = QPushButton("Create repository")
        for button in (self.create_button, self.publish_button, self.repository_button):
            button.setMinimumSize(160, 44)
            font = button.font()
            font.setBold(True)
            button.setFont(font)
        buttons = QHBoxLayout()
        buttons.addWidget(self.result, 1)
        buttons.addWidget(self.open_folder)
        buttons.addWidget(self.create_button)
        buttons.addWidget(self.publish_button)
        buttons.addWidget(self.repository_button)

        layout = QVBoxLayout(self)
        layout.addWidget(question)
        layout.addLayout(modes)
        layout.addWidget(self.application)
        layout.addWidget(self.local_panel)
        layout.addWidget(self.publish_panel)
        layout.addWidget(self.repository_panel)
        layout.addStretch(1)
        layout.addLayout(buttons)

        self.host.currentIndexChanged.connect(self._on_host_changed)
        group.buttonToggled.connect(lambda *_: self._apply_mode())
        for button in (self.from_release, self.from_source, self.from_blueprint, self.pub_from_bundle, self.pub_from_source):
            button.toggled.connect(self._update_enabled)
        self.from_blueprint.toggled.connect(self._blueprint_selected)
        self.bundle.currentIndexChanged.connect(self._bundle_chosen)
        self.version.textEdited.connect(lambda _: setattr(self, "_version_edited", True))
        self.create_button.clicked.connect(lambda: self.createRequested.emit(self.request()))
        self.publish_button.clicked.connect(lambda: self.publishRequested.emit(self.publish_request()))
        self.repository_button.clicked.connect(
            lambda: self.createRepositoryRequested.emit(
                self.repository_folder.text().strip(), self.repository_name.text().strip(),
                self.repository_logo.text().strip(),
            )
        )
        self.open_folder.clicked.connect(self._open_folder)
        self._apply_mode()

    # building ------------------------------------------------------------------------------------

    def _build_local(self) -> QWidget:
        self.from_release = QRadioButton("A published release")
        self.from_source = QRadioButton("A bundle source folder")
        self.from_blueprint = QRadioButton("A new pipeline blueprint")
        self.from_release.setChecked(True)
        self.release = QComboBox()  # only releases that exist: nothing to mistype
        self.release.setMinimumContentsLength(28)
        self.source = QLineEdit()
        self.source.setPlaceholderText("e.g. structure/bundle_sources/nuke/2.0.0")
        self.shared = QLineEdit()
        self.shared.setPlaceholderText("Optional: folder of shared packages to merge in")
        self.tag = QLineEdit()
        self.tag.setPlaceholderText("e.g. 2.1.0-wip")

        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        details = QGroupBox("New bundle")
        QFormLayout(details).addRow("Version tag", self.tag)
        start = QGroupBox("Start from")
        form = QFormLayout(start)
        form.addRow(self.from_release, self.release)
        self.source_row = with_browse(self.source, self)
        self.shared_row = with_browse(self.shared, self)
        form.addRow(self.from_source, self.source_row)
        form.addRow("Shared packages", self.shared_row)
        form.addRow(self.from_blueprint)
        self.local_note = QLabel()
        self.local_note.setWordWrap(True)
        self._update_local_note()
        layout.addWidget(details)
        layout.addWidget(start)
        layout.addWidget(self.local_note)
        return panel

    def _build_publish(self) -> QWidget:
        self.pub_from_bundle = QRadioButton("A local development bundle")
        self.pub_from_source = QRadioButton("A bundle source folder")
        self.pub_from_bundle.setChecked(True)
        self.bundle = QComboBox()
        self.bundle.setMinimumContentsLength(28)
        self.pub_source = QLineEdit()
        self.pub_source.setPlaceholderText("A version that lives somewhere else, to publish from there")
        self.pub_shared = QLineEdit()
        self.pub_shared.setPlaceholderText("Usually empty")
        self.version = QLineEdit()
        self.version.setPlaceholderText("e.g. 2.1.0")

        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        details = QGroupBox("New studio release")
        form0 = QFormLayout(details)
        form0.addRow("Release version", self.version)
        what = QGroupBox("Publish from")
        form = QFormLayout(what)
        form.addRow(self.pub_from_bundle, self.bundle)
        form.addRow(self.pub_from_source, with_browse(self.pub_source, self))
        form.addRow("Shared packages", with_browse(self.pub_shared, self))
        shared_note = QLabel("Shared packages (such as logging) rarely change, so they are normally already inside the "
                             "bundle: a development bundle has them, and so does a copy of an earlier release. Add a folder "
                             "only to merge in newer ones.")
        shared_note.setWordWrap(True)
        warning = QLabel("A published release can't be changed or removed, and nobody uses it until the studio config's "
                         "bundle_version selects it.")
        warning.setWordWrap(True)
        layout.addWidget(details)
        layout.addWidget(what)
        layout.addWidget(shared_note)
        layout.addWidget(warning)
        return panel

    def _build_repository(self) -> QWidget:
        self.repository_folder = QLineEdit()
        self.repository_folder.setPlaceholderText("Choose a folder for the new repository")
        self.repository_name = QLineEdit()
        self.repository_name.setPlaceholderText("Studio name")
        self.repository_logo = QLineEdit()
        self.repository_logo.setPlaceholderText("Optional PNG or SVG, up to 2 MiB")
        logo_row = QWidget()
        logo_layout = QHBoxLayout(logo_row)
        logo_layout.setContentsMargins(0, 0, 0, 0)
        logo_layout.addWidget(self.repository_logo, 1)
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse_logo)
        logo_layout.addWidget(browse)
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        group = QGroupBox("New studio repository")
        form = QFormLayout(group)
        form.addRow("Repository folder", with_browse(self.repository_folder, self))
        form.addRow("Studio name", self.repository_name)
        form.addRow("Logo (optional)", logo_row)
        note = QLabel("Creates an empty config and connects this computer. Publish and select bundles before launching applications.")
        note.setWordWrap(True)
        layout.addWidget(group)
        layout.addWidget(note)
        return panel

    def _browse_logo(self):
        chosen, _ = QFileDialog.getOpenFileName(self, "Studio logo", self.repository_logo.text(), "Images (*.png *.svg)")
        if chosen:
            self.repository_logo.setText(chosen)

    # mode ----------------------------------------------------------------------------------------

    @property
    def mode(self) -> str:
        if self.mode_repository.isChecked():
            return REPOSITORY
        return PUBLISH if self.mode_publish.isChecked() else LOCAL

    def _apply_mode(self):
        self.application.setVisible(self.mode != REPOSITORY)
        self.local_panel.setVisible(self.mode == LOCAL)
        self.publish_panel.setVisible(self.mode == PUBLISH)
        self.repository_panel.setVisible(self.mode == REPOSITORY)
        self.create_button.setVisible(self.mode == LOCAL)
        self.publish_button.setVisible(self.mode == PUBLISH)
        self.repository_button.setVisible(self.mode == REPOSITORY)
        self.show_result(True, "")
        self._update_enabled()

    def _update_enabled(self):
        release = self.from_release.isChecked()
        self.release.setEnabled(release and self.release.count() > 0)
        self.source_row.setEnabled(self.from_source.isChecked())
        self.shared_row.setEnabled(self.from_source.isChecked())
        bundle = self.pub_from_bundle.isChecked()
        self.bundle.setEnabled(bundle and self.bundle.count() > 0)
        self.pub_source.setEnabled(not bundle)
        self.pub_shared.setEnabled(not bundle)

    def _blueprint_selected(self, selected: bool):
        if selected:
            self.tag.setText("0.0.0-dev")
        elif self.tag.text() == "0.0.0-dev":
            self.tag.clear()

    # releases and bundles on offer ------------------------------------------------------------------

    def set_host_releases(self, host: str, choices: list):
        """The `ReleaseChoice`s found for `host`. Redrawn only if that application is the one chosen."""
        self.releases[host] = list(choices)
        if self.host.currentData() == host:
            self._fill_releases(keep=True)

    def set_bundles(self, bundles: dict):
        """The tags of the bundles in the dev folder, by host."""
        self.bundles = {host: list(tags) for host, tags in bundles.items()}
        self._fill_bundles(keep=True)

    def set_dev_folder(self, folder: Path | None):
        self.dev_folder = folder
        self.open_dev.setEnabled(folder is not None)
        self.open_dev.setToolTip(
            f"Open development bundles folder:\n{folder}" if folder is not None
            else "Set the local releases folder in Settings first"
        )

    def _on_host_changed(self):
        self._update_host_icon()
        self._update_local_note()
        self._fill_releases(keep=False)  # another application's release can't be used for this one
        self._version_edited = False
        self._fill_bundles(keep=False)
        self.hostChanged.emit(self.host.currentData())

    def _update_local_note(self):
        instruction = (
            "Edit it there, then override an application with it on the Status tab."
            if HOSTS[self.host.currentData()].supports_launch
            else "Edit it there, then publish it and select the studio release to deploy it."
        )
        self.local_note.setText(
            "The new bundle is made in the dev folder of the local releases folder: "
            f"dev/<application>/<version tag>. {instruction}"
        )

    def _update_host_icon(self):
        info = HOSTS[self.host.currentData()]
        self.host_icon.clear()
        if info.icon:
            self.host_icon.setPixmap(QIcon(str(info.icon)).pixmap(40, 40))
        self.host_icon.setToolTip(f"Selected application: {info.display_name}")
        self.host_icon.setAccessibleName(f"Selected application: {info.display_name}")

    def _fill_releases(self, keep: bool = False):
        previous = self.release.currentData() if keep else None
        choices = self.releases.get(self.host.currentData(), [])
        self.release.clear()
        for choice in choices:
            note = f"  ·  studio default ({', '.join(choice.studio_series)})" if choice.studio_series else ""
            if not choice.installed:
                note += "  ·  downloaded when used"
            self.release.addItem(f"{choice.release_id}{note}", choice.release_id)
        wanted = next((i for i in range(self.release.count()) if self.release.itemData(i) == previous), None)
        if wanted is None:  # start on the studio default, the usual place to start from
            wanted = next((i for i, c in enumerate(choices) if c.studio_series), 0)
        if self.release.count():
            self.release.setCurrentIndex(wanted)
        self.release.setToolTip("" if choices else "No published releases were found for this application")
        self._update_enabled()

    def _fill_bundles(self, keep: bool = False):
        previous = self.bundle.currentData() if keep else None
        tags = self.bundles.get(self.host.currentData(), [])
        self.bundle.blockSignals(True)
        self.bundle.clear()
        for tag in tags:
            self.bundle.addItem(tag, tag)
        index = self.bundle.findData(previous) if previous else -1
        if self.bundle.count():
            self.bundle.setCurrentIndex(max(index, 0))
        self.bundle.blockSignals(False)
        self.bundle.setToolTip("" if tags else "No bundles have been made for this application yet: use the first choice above")
        self._bundle_chosen()
        self._update_enabled()

    def _bundle_chosen(self):
        """The release version follows the bundle's name until the user types a version of their own."""
        if not self._version_edited and self.bundle.currentData():
            self.version.setText(self.bundle.currentData())

    # requests ------------------------------------------------------------------------------------

    def request(self) -> dict:
        request = {"host": self.host.currentData(), "tag": self.tag.text().strip()}
        if self.from_release.isChecked():
            request["release"] = self.release.currentData() or ""
        elif self.from_blueprint.isChecked():
            request["blueprint"] = True
        else:
            request["source"] = self.source.text().strip()
            request["shared"] = [p for p in (self.shared.text().strip(),) if p]
        return request

    def publish_request(self) -> dict:
        request = {"host": self.host.currentData(), "version": self.version.text().strip()}
        if self.pub_from_bundle.isChecked():
            request["bundle"] = self.bundle.currentData() or ""
        else:
            request["source"] = self.pub_source.text().strip()
            request["shared"] = [p for p in (self.pub_shared.text().strip(),) if p]
        return request

    # results -------------------------------------------------------------------------------------

    def set_busy(self, busy: bool):
        self.create_button.setEnabled(not busy)
        self.publish_button.setEnabled(not busy)
        self.repository_button.setEnabled(not busy)
        if busy:
            self.result.setStyleSheet("")
            self.result.setText("Publishing..." if self.mode == PUBLISH else "Creating...")
            self.open_folder.setVisible(False)

    def show_result(self, ok: bool, text: str, folder=None):
        self.result.setStyleSheet("" if ok else "color: #d64545;")
        self.result.setText(text)
        self.folder = folder if ok else None
        self.open_folder.setToolTip(f"Open folder:\n{self.folder}" if self.folder else "")
        self.open_folder.setVisible(bool(self.folder))

    def _open_folder(self):
        if self.folder:
            open_folder(self.folder, self)

    def _open_dev_folder(self):
        if self.dev_folder is not None:
            open_folder(self.dev_folder, self)
