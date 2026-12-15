"""The launcher: THE LINE logo and one button per application. It starts things and changes nothing."""
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QGridLayout, QLabel, QMenu, QToolButton, QVBoxLayout, QWidget

from localiser.hosts import HOSTS
from localiser.launch import supports_launch_console

from . import model
from .icons import brand_icon, level_icon, logo_pixmap, studio_logo_pixmap
from .notification import OVERRIDE_ACCENT

BUTTON_SIZE = 56
TILE_SIZE = 72
COLUMNS = 2
GAP = 8
MARGIN = 12
CONTENT_WIDTH = COLUMNS * TILE_SIZE + GAP
STYLE = """
QWidget#launcher { background: #262626; }
QLabel { color: #d8dce2; }
QToolButton { background: transparent; border: 1px solid transparent; border-radius: 6px; padding: 6px; }
QToolButton:hover { background: #343434; border-color: #4a4a4a; }
QToolButton:pressed { background: #3f3f3f; }
QToolButton[override="true"] { background: #5a3d12; border: 2px solid %s; }
QToolButton[override="true"]:hover { background: #76511a; }
QToolButton[override="true"]:pressed { background: #46300e; }
""" % OVERRIDE_ACCENT


class LauncherWindow(QWidget):
    """Closing it hides it: the app keeps running in the tray."""

    launchRequested = Signal(str, str)  # host, series
    consoleLaunchRequested = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.setObjectName("launcher")
        self.setWindowTitle("THE LINE Launcher")
        self.setWindowIcon(brand_icon())
        self.setWindowFlag(Qt.WindowType.WindowMinMaxButtonsHint, False)
        self.setFixedWidth(CONTENT_WIDTH + 2 * MARGIN)
        self.setStyleSheet(STYLE)
        self.buttons = {}  # (host, series) -> QToolButton
        self.logo = QLabel()
        self.logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.logo.setTextFormat(Qt.TextFormat.PlainText)
        self.set_branding(None)
        self.tiles = QWidget()
        self.empty = QLabel("No applications are enabled.\nChoose them under Settings.", self.tiles)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.grid = QGridLayout(self.tiles)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(GAP)
        for column in range(COLUMNS):
            self.grid.setColumnMinimumWidth(column, TILE_SIZE)
        self._layout = QVBoxLayout(self)
        layout = self._layout
        layout.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        layout.setSpacing(12)
        layout.addWidget(self.logo)
        layout.addWidget(self.tiles)
        self.show_choices([])

    def set_branding(self, branding):
        name = branding.name if branding else "THE LINE"
        self.setWindowTitle(f"{name} Launcher")
        self.setWindowIcon(brand_icon(branding))
        logo = studio_logo_pixmap(branding, CONTENT_WIDTH, 80) if branding else logo_pixmap(CONTENT_WIDTH)
        if branding and branding.name == "THE LINE" and not branding.logo:
            logo = logo_pixmap(CONTENT_WIDTH)
        self.logo.clear()
        if logo is not None:
            self.logo.setPixmap(logo)
        else:
            self.logo.setText(name)
            self.logo.setWordWrap(True)
            self.logo.setStyleSheet("font-size: 20px; font-weight: bold;")

    def show_choices(self, choices, overrides=None):
        """One button for each (host, series) given; clicking it asks for that application to be launched."""
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        rows = max(2, (len(choices) + COLUMNS - 1) // COLUMNS)
        for row in range(max(rows, self.grid.rowCount())):
            self.grid.setRowMinimumHeight(row, TILE_SIZE if row < rows else 0)
        self.tiles.setFixedSize(CONTENT_WIDTH, rows * TILE_SIZE + (rows - 1) * GAP)
        overrides = overrides or {}
        self.buttons = {}
        for index, (host, series) in enumerate(choices):
            info = HOSTS.get(host)
            button = QToolButton()
            button.setFixedSize(TILE_SIZE, TILE_SIZE)
            button.setIcon(QIcon(str(info.icon)) if info and info.icon else level_icon(model.LEVEL_IDLE))
            button.setIconSize(QSize(BUTTON_SIZE, BUTTON_SIZE))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            override = overrides.get(f"{host}/{series}")
            button.setProperty("override", bool(override))
            tooltip = f"Launch {model.display_name(host)} {series}"
            button.setToolTip(tooltip + (f"\nOverride: {override}" if override else ""))
            button.setAutoRaise(True)
            button.clicked.connect(lambda _=False, h=host, s=series: self.launchRequested.emit(h, s))
            if supports_launch_console(host):
                menu = QMenu(button)
                action = menu.addAction("Launch with Console")
                action.triggered.connect(lambda _=False, h=host, s=series: self.consoleLaunchRequested.emit(h, s))
                button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                button.customContextMenuRequested.connect(lambda pos, b=button, m=menu: m.popup(b.mapToGlobal(pos)))
            self.grid.addWidget(button, *divmod(index, COLUMNS))
            self.buttons[(host, series)] = button
        self.empty.setVisible(not choices)
        self.empty.setGeometry(self.tiles.rect())
        self._layout.invalidate()
        self.setFixedHeight(self._layout.sizeHint().height())

    def closeEvent(self, event):
        event.ignore()
        self.hide()

    def bring_to_front(self):
        self.show()
        self.raise_()
        self.activateWindow()
