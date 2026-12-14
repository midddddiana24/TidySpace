import ctypes
from collections import Counter
from pathlib import Path
import os
import sys
from dataclasses import replace

from PySide6.QtCore import Qt, QThread, Signal, QLockFile, QSize, QPropertyAnimation
from PySide6.QtGui import QIcon, QFontMetrics, QPalette, QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QWidget,
    QScrollArea, QLineEdit, QComboBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QMessageBox, QFileDialog, QDialog, QInputDialog, QCheckBox,
    QGraphicsOpacityEffect, QSizePolicy,
)

from design import ART, COLORS, Distribution, icon, render, theme
from organizer import (Journal, DATA, downloads, scan, size_text, duplicates, propose, validate,
                       check_root, CATEGORIES, desktops, in_onedrive, shortcut_preview, staged)
from appcatalog import applications, app_image, apartment


def box(horizontal=False, name="", margin=0, gap=10):
    w = QWidget()
    w.setObjectName(name)
    layout = QHBoxLayout(w) if horizontal else QVBoxLayout(w)
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(gap)
    return w, layout


def label(text, role="", wrap=False):
    w = QLabel()
    w.setTextFormat(Qt.PlainText)
    w.setText(text)
    w.setObjectName(role)
    w.setWordWrap(wrap)
    return w


class Elided(QLabel):
    def __init__(self, text, role="muted"):
        super().__init__()
        self.full = text
        self.setTextFormat(Qt.PlainText)
        self.setObjectName(role)
        self.setToolTip(text)
        self.setMinimumWidth(40)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

    def resizeEvent(self, event):
        self.setText(QFontMetrics(self.font()).elidedText(self.full, Qt.ElideMiddle, self.width()))
        super().resizeEvent(event)


class Dropdown(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(self.palette().color(QPalette.Text), 1.6))
        x, y = self.width()-16, self.height()//2
        p.drawLine(x-4, y-2, x, y+2)
        p.drawLine(x, y+2, x+4, y-2)
        p.end()


def button(text, fn, role="", glyph=None, color=None):
    b = QPushButton(text)
    b.setObjectName(role)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda checked=False: fn())
    if glyph:
        b.setIcon(icon(glyph, color or ("white" if role == "primary" else "#6485b8")))
        b.setIconSize(QSize(18, 18))
    return b


def row(layout, *widgets, gap=10):
    h = QHBoxLayout()
    h.setSpacing(gap)
    for w in widgets:
        if w is None:
            h.addStretch()
        elif isinstance(w, tuple):
            h.addWidget(*w)
        else:
            h.addWidget(w)
    layout.addLayout(h)
    return h


def quantity(count, noun):
    return f"{count:,} {noun}" + ("" if count == 1 else "s")


def rule(layout):
    line = QWidget()
    line.setObjectName("line")
    line.setFixedHeight(1)
    layout.addWidget(line)


def table(headers, widths):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setShowGrid(False)
    t.setWordWrap(False)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(41)
    t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    t.horizontalHeader().setMinimumSectionSize(36)
    for n, width in enumerate(widths):
        if width:
            t.setColumnWidth(n, width)
        else:
            t.horizontalHeader().setSectionResizeMode(n, QHeaderView.Stretch)
    return t


def fill(t, cells):
    n = t.rowCount()
    t.insertRow(n)
    for c, value in enumerate(cells):
        cell = QTableWidgetItem(str(value))
        cell.setToolTip(str(value))
        t.setItem(n, c, cell)
    return n


def question(parent, title, message, action):
    dlg = QMessageBox(parent)
    dlg.setWindowTitle(title)
    dlg.setTextFormat(Qt.PlainText)
    dlg.setText(message)
    accept = dlg.addButton(action, QMessageBox.AcceptRole)
    cancel = dlg.addButton(QMessageBox.Cancel)
    dlg.setDefaultButton(cancel)
    dlg.exec()
    return dlg.clickedButton() == accept


class Job(QThread):
    progress = Signal(str)

    def __init__(self, task):
        super().__init__()
        self.task = task
        self.error = ""
        self.result = None

    def run(self):
        try:
            self.result = self.task(self.progress.emit)
        except Exception as exc:
            self.error = str(exc) or type(exc).__name__


def journal_job(dbfile, action, argument):
    def run(progress):
        j = Journal(dbfile)
        try:
            return getattr(j, action)(argument, progress)
        finally:
            j.db.close()
    return run


class AppIcons(QThread):
    ready = Signal(int, object)

    def __init__(self, apps, parent):
        super().__init__(parent)
        self.apps = apps

    def run(self):
        with apartment():
            for index, app in enumerate(self.apps):
                if self.isInterruptionRequested():
                    return
                try:
                    image = app_image(app)
                    if image and not image.isNull():
                        self.ready.emit(index, image)
                except Exception:
                    continue  # An unavailable icon still has a generic fallback.


class Window(QMainWindow):
    def __init__(self, dbfile=DATA / "history.sqlite", source=None):
        super().__init__()
        self.setWindowTitle("TidySpace")
        self.setWindowIcon(QIcon(render(ART, 96, 72)))
        self.dbfile = dbfile
        self.db = Journal(dbfile)
        self.recovered = self.db.recover()
        self.root = Path(source or self.db.get("recent", str(downloads())))
        self.saved = self.db.get("saved", [])
        self.desktops = desktops()
        self.places = {"Downloads": downloads(), **self.desktops}
        self.preview = self.matches = self.job = None
        self.catalog = self.icon_worker = None
        self.icons = {}
        self.page = "Overview"
        self.mode = "Files"
        self.category = "All types"
        self.dark = self.db.get("dark", False)
        self.motion = self.db.get("motion", True)
        self.resize(1100, 758)
        self.setMinimumSize(820, 510)
        screen = self.screen().availableGeometry()
        self.resize(min(self.width(), screen.width()-30), min(self.height(), screen.height()-60))
        self.shell()
        self.go("Overview")
        self.refresh()

    def shell(self):
        style, self.c = theme(self.dark)
        app = QApplication.instance()
        palette = app.style().standardPalette()
        for role, name in [(QPalette.Window, "bg"), (QPalette.WindowText, "ink"), (QPalette.Text, "ink"),
                           (QPalette.Base, "bg"), (QPalette.Button, "side"), (QPalette.ButtonText, "ink"),
                           (QPalette.Highlight, "accent"), (QPalette.PlaceholderText, "muted")]:
            palette.setColor(role, QColor(self.c[name]))
        app.setPalette(palette)
        app.setStyleSheet(style)
        base, frame = box(True, gap=0)
        self.setCentralWidget(base)
        rail, left = box(name="rail", gap=4)
        rail.setFixedWidth(193)
        left.setContentsMargins(13, 17, 13, 13)
        mark = label("")
        mark.setPixmap(render(ART, 44, 33))
        row(left, mark, label("TidySpace", "brand"), None, gap=4)
        left.addSpacing(10)
        self.navigation = {}
        for name in ["Overview", "Organizer", "Apps", "Duplicates", "History", "Settings"]:
            if name == "Settings":
                rule(left)
                self.place_buttons = {}
                for title, folder in self.places.items():
                    shortcut = button("  " + title, lambda path=folder: self.open_root(path),
                                      "place", title, self.c["accent"])
                    shortcut.setToolTip(str(folder))
                    shortcut.setCheckable(True)
                    self.place_buttons[title] = shortcut
                    left.addWidget(shortcut)
                left.addStretch()
            b = button("   " + name, lambda k=name: self.go(k), "nav")
            self.navigation[name] = b
            b.setCheckable(True)
            b.setIconSize(QSize(19, 19))
            left.addWidget(b)
        rule(left)
        left.addSpacing(5)
        badge = label("")
        badge.setPixmap(icon("Shield", "#22aa91").pixmap(18, 18))
        row(left, badge, label("Runs on this PC", "muted"), None)
        frame.addWidget(rail)
        self.main, right = box(name="main", gap=16)
        right.setContentsMargins(27, 22, 27, 19)
        frame.addWidget(self.main, 1)
        self.title = label("", "title")
        self.change = button("Choose folder", self.choose, glyph="Organizer", color=self.c["accent"])
        self.rescan = button("", self.refresh, glyph="Refresh", color=self.c["muted"])
        self.rescan.setToolTip("Refresh folder")
        self.rescan.setAccessibleName("Refresh folder")
        row(right, self.title, None, self.rescan, self.change)
        self.area, self.area_layout = box()
        right.addWidget(self.area, 1)
        self.status = label("", "muted", True)
        right.addWidget(self.status)
        self.status.hide()

    def busy(self, text, task, callback):
        if self.job:
            return
        self.centralWidget().setEnabled(False)
        self.status.setText(text)
        self.status.show()
        self.callback = callback
        self.job = Job(task)
        self.job.progress.connect(self.status.setText)
        self.job.finished.connect(self.finished)
        self.job.start()

    def finished(self):
        job, self.job = self.job, None
        self.centralWidget().setEnabled(True)
        self.status.hide()
        job.deleteLater()
        if job.error:
            self.db.recover()
            self.go(self.page)
            QMessageBox.warning(self, "TidySpace", job.error)
        else:
            self.callback(job.result)

    def closeEvent(self, event):
        if self.job:
            event.ignore()
            return
        for worker in self.findChildren(AppIcons):
            worker.requestInterruption()
            worker.wait()
        self.db.db.close()
        event.accept()

    def refresh(self):
        if self.page == "Apps":
            self.load_apps()
            return
        self.preview = self.matches = None
        if self.root not in self.desktops.values():
            self.mode = "Files"
        elif self.mode != "Shortcuts":
            self.mode = "Folders"
        self.category = "All types"
        self.go(self.page)
        self.busy("Reading folder…", lambda progress: scan(self.root, progress), self.scanned)

    def scanned(self, preview):
        self.preview = preview
        self.db.set("recent", str(self.root))
        self.go(self.page)

    def choose(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose a local folder", str(self.root),
                                                  QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks)
        if folder:
            self.open_root(Path(folder))

    def open_root(self, folder, mode="Folders"):
        try:
            check_root(folder)
        except (OSError, ValueError) as exc:
            self.go(self.page)
            QMessageBox.warning(self, "Folder unavailable", str(exc))
            return
        if str(folder) not in self.saved and folder not in self.places.values():
            self.saved.append(str(folder))
            self.db.set("saved", self.saved)
        self.root = folder
        self.mode = mode
        self.page = "Organizer" if folder in self.desktops.values() else "Overview"
        self.refresh()

    def go(self, name):
        self.page = name
        self.title.setText("Installed apps" if name == "Apps" else name)
        for place, shortcut in self.place_buttons.items():
            shortcut.setChecked(name != "Apps" and self.root == self.places[place])
        for k, btn in self.navigation.items():
            btn.setChecked(name == k)
            btn.setIcon(icon(k, self.c["accent" if name == k else "muted"]))
        for btn in (self.change, self.rescan):
            btn.setVisible(name not in ("Settings", "History"))
        self.change.setVisible(name not in ("Settings", "History", "Apps"))
        self.rescan.setToolTip("Refresh installed apps" if name == "Apps" else "Refresh folder")
        if self.area_layout.count():
            old = self.area_layout.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        self.body, self.layout = box(gap=13)
        if name in ("Overview", "Settings"):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(self.body)
            self.body.setObjectName("viewport")
            self.area_layout.addWidget(scroll)
        else:
            self.area_layout.addWidget(self.body)
        if name in ("History", "Settings"):
            (self.history if name == "History" else self.settings)()
        elif name == "Apps":
            if self.catalog is None:
                self.load_apps()
            else:
                self.apps_page()
        elif self.preview is None:
            self.layout.addWidget(Elided(str(self.root)))
            self.layout.addWidget(label("Choose a local folder or refresh to scan again.", "muted"))
            self.layout.addStretch()
        else:
            {"Overview": self.overview, "Organizer": self.organizer, "Duplicates": self.duplicate_page}[name]()
        if self.motion and self.isVisible():
            effect = QGraphicsOpacityEffect(self.body)
            self.body.setGraphicsEffect(effect)
            self.fade = QPropertyAnimation(effect, b"opacity", self.body)
            self.fade.setDuration(150)
            self.fade.setStartValue(.55)
            self.fade.setEndValue(1.0)
            self.fade.finished.connect(lambda w=self.body: w.setGraphicsEffect(None))
            self.fade.start()

    def overview(self):
        items = self.preview.items
        files = [i for i in items if not i.folder]
        folders = len(items)-len(files)
        if self.recovered:
            self.layout.addWidget(button("Interrupted cleanup detected. View history", lambda: self.go("History"), "link"))
        hero, h = box(True, "hero", 17, 12)
        info, v = box(gap=6)
        v.addWidget(Elided(self.root.name, "title"))
        v.addWidget(Elided(str(self.root)))
        v.addSpacing(4)
        row(v, label(f"{quantity(len(files), 'file')}     /     {quantity(folders, 'folder')}     /     {size_text(sum(i.size for i in files))}", "strong"), None)
        v.addSpacing(7)
        row(v, button("Preview organization", self.show_files, "primary", "Organizer"), None)
        h.addWidget(info, 1)
        art = label("")
        art.setPixmap(render(ART, 184, 138))
        h.addWidget(art)
        self.layout.addWidget(hero)
        if self.preview.is_project:
            self.layout.addWidget(label("This looks like a project. All items start unchecked to protect its structure.", "notice", True))
        self.layout.addSpacing(4)
        row(self.layout, label("File categories", "heading"), None,
            button("Review folders", self.show_folders, "link", "Folders", self.c["accent"]))
        grouped = {k: [i for i in files if i.category == k] for k in CATEGORIES}
        sizes = {k: sum(i.size for i in group) for k, group in grouped.items() if group}
        sizes = dict(sorted(sizes.items(), key=lambda kv: -kv[1]))
        self.layout.addWidget(Distribution(sizes, self.c["edge"]))
        self.layout.addWidget(label("Sizes cover loose files only. Select a category to review its moves.", "muted", True))
        if not sizes:
            self.layout.addWidget(label("No loose files to organize in this folder.", "strong"))
        for k, size in sizes.items():
            b = button("", lambda key=k: self.show_files(key), "nav")
            b.setFixedHeight(36)
            b.setAccessibleName(k)
            inner = QHBoxLayout(b)
            inner.setContentsMargins(10, 0, 10, 0)
            for glyph, color in [(k, COLORS[k]), ("Next", self.c["muted"])]:
                pic = label("")
                pic.setPixmap(icon(glyph, color).pixmap(19, 19))
                inner.addWidget(pic)
                if glyph == k:
                    inner.addSpacing(7)
                    inner.addWidget(label(k, "strong"), 1)
                    count = len(grouped[k])
                    number = label(f"{count} file" + ("s" if count != 1 else ""), "muted")
                    number.setFixedWidth(88)
                    inner.addWidget(number)
                    amount = label(size_text(size), "strong")
                    amount.setFixedWidth(105)
                    amount.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    inner.addWidget(amount)
                    inner.addSpacing(20)
            self.layout.addWidget(b)
        self.layout.setSpacing(6)
        self.layout.addSpacing(4)
        rule(self.layout)
        row(self.layout, button(quantity(len(self.preview.skipped), "excluded item"), self.exclusions, "link"), None,
            button("Check for duplicates", lambda: self.go("Duplicates"), "link", "Duplicates", self.c["accent"]))
        self.layout.addStretch()

    def details(self, title, data):
        dlg = QDialog(self)
        dlg.setWindowTitle(title)
        dlg.resize(680, 400)
        lay = QVBoxLayout(dlg)
        t = table(["Item", "Reason"], [230, 0])
        for entry in data:
            fill(t, entry)
        lay.addWidget(t)
        row(lay, None, button("Close", dlg.accept))
        dlg.exec()

    def exclusions(self):
        self.details("Excluded from this scan", self.preview.skipped)

    def show_files(self, category="All types"):
        self.mode, self.category = "Files", category
        self.go("Organizer")

    def show_folders(self):
        self.mode, self.category = "Folders", "All types"
        self.go("Organizer")

    def load_apps(self):
        if self.icon_worker:
            self.icon_worker.requestInterruption()
            self.icon_worker = None
        self.catalog = []
        self.busy("Reading the Windows app list…", applications, self.apps_ready)

    def apps_ready(self, apps):
        self.catalog = apps
        self.icons = {}
        self.go("Apps")
        self.icon_worker = AppIcons(apps, self)
        self.icon_worker.ready.connect(self.icon_ready)
        self.icon_worker.start()

    def icon_ready(self, index, image):
        if self.sender() is not self.icon_worker or index >= len(self.catalog):
            return
        self.icons[index] = QIcon(QPixmap.fromImage(image))
        if self.page == "Apps":
            cell = self.app_grid.item(index, 1)
            if cell:
                cell.setIcon(self.icons[index])

    def apps_page(self):
        row(self.layout, label("Windows app library", "heading"), None,
            button("Group Desktop shortcuts", lambda: self.open_root(self.desktops["Desktop"], "Shortcuts"),
                   glyph="Organizer", color=self.c["accent"]))
        self.layout.addWidget(label("Create shortcuts for visible, checked apps in a Desktop folder. Your programs and Start menu stay in place.", "muted", True))
        self.app_search = QLineEdit()
        self.app_search.setPlaceholderText("Search apps and Windows utilities")
        self.app_search.setClearButtonEnabled(True)
        self.app_filter = Dropdown()
        self.app_filter.addItems(["All apps", "Desktop", "Packaged"])
        row(self.layout, (self.app_search, 1), self.app_filter)
        self.app_grid = t = table(["", "Application", "Type"], [42, 0, 134])
        fallback = icon("Apps", self.c["accent"])
        for i, entry in enumerate(self.catalog):
            fill(t, ["", entry.name, entry.kind])
            cell = t.item(i, 0)
            cell.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
            cell.setCheckState(Qt.Unchecked)
            t.item(i, 1).setIcon(self.icons.get(i, fallback))
        self.layout.addWidget(t, 1)
        self.app_count = label("", "strong")
        self.create_btn = button("Create shortcuts…", self.create_links, "primary", "Plus")
        row(self.layout, self.app_count, None, button("Clear", self.clear_apps, "link"), self.create_btn)
        t.itemChanged.connect(lambda cell: self.filter_apps() if cell.column() == 0 else None)
        self.app_search.textChanged.connect(self.filter_apps)
        self.app_filter.currentTextChanged.connect(self.filter_apps)
        self.filter_apps()

    def clear_apps(self):
        self.app_grid.blockSignals(True)
        for i in range(len(self.catalog)):
            self.app_grid.item(i, 0).setCheckState(Qt.Unchecked)
        self.app_grid.blockSignals(False)
        self.filter_apps()

    def filter_apps(self):
        query = self.app_search.text().strip().casefold()
        kind = self.app_filter.currentText()
        self.selected_apps = []
        count = 0
        for i, entry in enumerate(self.catalog):
            visible = query in entry.name.casefold() and kind in ("All apps", entry.kind)
            self.app_grid.setRowHidden(i, not visible)
            count += int(visible)
            if visible and self.app_grid.item(i, 0).checkState() == Qt.Checked:
                self.selected_apps.append(entry)
        self.app_count.setText(f"{len(self.selected_apps)} of {count} visible selected")
        self.create_btn.setEnabled(bool(self.selected_apps))

    def create_links(self):
        root = self.desktops["Desktop"]
        group, ok = QInputDialog.getText(self, "Create app shortcuts",
                                         "Folder on your Windows Desktop, e.g. School or Design", text="Apps")
        if not ok:
            return
        try:
            preview = shortcut_preview(root, self.selected_apps, group.strip())
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Check the shortcut folder", str(exc))
            return
        self.review(preview)

    def organizer(self):
        self.group = Dropdown()
        self.group.addItems(["Files", "Folders"])
        if self.root in self.desktops.values():
            self.group.addItem("Shortcuts")
        self.group.setCurrentText(self.mode)
        def switch(mode):
            self.mode, self.category = mode, "All types"
            self.go("Organizer")
        self.group.currentTextChanged.connect(switch)
        row(self.layout, self.group, (Elided(str(self.root)), 1), button("Excluded items", self.exclusions, "link"))
        if self.mode == "Shortcuts":
            hint = "Group personal Desktop shortcuts. Shared icons and the TidySpace shortcut stay in place."
        elif self.mode == "Folders":
            hint = "Check folders, then choose Group into… to give them a shared destination. Projects may depend on their paths."
        elif self.preview.is_project:
            hint = "Project detected. Moving source files can break the project. Review each path."
        else:
            hint = "Only visible, checked items will move. Double-click a row to edit its destination."
        if in_onedrive(self.root):
            hint = "OneDrive may sync moves to other devices. " + hint
        self.layout.addWidget(label(hint, "notice" if self.preview.is_project or in_onedrive(self.root) else "muted", True))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search name or extension")
        self.search.setClearButtonEnabled(True)
        self.types, self.sizes = Dropdown(), Dropdown()
        self.types.addItems(["All types"] + CATEGORIES)
        self.types.setCurrentText(self.category)
        self.sizes.addItems(["Any size", "Under 1 MB", "1 – 100 MB", "100 MB or more"])
        row(self.layout, (self.search, 1), self.types, self.sizes)
        self.types.setVisible(self.mode == "Files")
        self.sizes.setVisible(self.mode == "Files")
        self.items = (self.preview.shortcuts if self.mode == "Shortcuts" else
                      [i for i in self.preview.items if i.folder == (self.mode == "Folders")])
        self.grid = table(["", "Original name", "Proposed destination", "Size"], [41, 0, 0, 105])
        for item in self.items:
            n = fill(self.grid, ["", item.source.name, "", size_text(item.size) if not item.folder else "Folder"])
            check = self.grid.item(n, 0)
            check.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable)
            check.setCheckState(Qt.Checked if item.selected else Qt.Unchecked)
            name = self.grid.item(n, 1)
            name.setToolTip(str(item.source))
            name.setIcon(icon(item.category, COLORS[item.category]))
            if item.project:
                name.setText("Project  ·  " + item.source.name)
            self.destination_cell(n)
        self.grid.itemChanged.connect(self.checked)
        self.grid.cellDoubleClicked.connect(lambda r, c: self.edit_destination(r) if c else None)
        self.layout.addWidget(self.grid, 1)
        self.selection = label("", "strong", True)
        self.layout.addWidget(self.selection)
        self.move_btn = button("Review moves", self.review, "primary", "Arrow")
        self.group_btn = button("Group into…", self.group_into)
        self.group_btn.setVisible(self.mode != "Files")
        edit = button("Edit destination", lambda: self.edit_destination(self.grid.currentRow()))
        edit.setVisible(self.mode == "Files")
        row(self.layout, button("Select visible", lambda: self.select(True), "link"),
            button("Clear", lambda: self.select(False), "link"),
            edit, self.group_btn,
            None, self.move_btn, gap=5)
        self.search.textChanged.connect(self.filter)
        self.types.currentTextChanged.connect(self.filter)
        self.sizes.currentIndexChanged.connect(self.filter)
        self.filter()

    def destination_cell(self, n):
        item = self.items[n]
        cell = self.grid.item(n, 2)
        cell.setText("Blocked · Edit destination" if item.error else str(item.destination.relative_to(self.root)))
        cell.setToolTip(item.error or str(item.destination))
        if item.error or item.destination.name != item.source.name:
            cell.setForeground(QColor("#f2ac52" if self.dark else "#a64a04"))
        else:
            cell.setForeground(QColor(self.c["ink"]))

    def checked(self, cell):
        if cell.column() == 0:
            self.items[cell.row()].selected = cell.checkState() == Qt.Checked
            self.count_selection()

    def edit_destination(self, n):
        if n < 0 or self.grid.isRowHidden(n):
            QMessageBox.information(self, "Destination", "Select a row first.")
            return
        item = self.items[n]
        path, ok = QInputDialog.getText(self, "Edit destination", "Folder inside the selected location",
                                        text=str(item.destination.parent.relative_to(self.root)))
        if ok:
            try:
                propose(item, path.strip(), {i.destination for i in self.preview.items if i is not item})
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, "Invalid folder", str(exc))
                return
            self.destination_cell(n)
            self.count_selection()

    def select(self, yes):
        self.grid.blockSignals(True)
        for n, item in enumerate(self.items):
            if not self.grid.isRowHidden(n):
                item.selected = yes and not item.error
                self.grid.item(n, 0).setCheckState(Qt.Checked if item.selected else Qt.Unchecked)
        self.grid.blockSignals(False)
        self.count_selection()

    def group_into(self):
        if not self.chosen:
            return
        name, ok = QInputDialog.getText(self, "Group selected " + self.mode.lower(),
                                        "Destination inside this location, e.g. School or Projects",
                                        text="Apps" if self.mode == "Shortcuts" else "Folders")
        if not ok:
            return
        selected = {i.source for i in self.chosen}
        reserved = {i.destination for i in self.items if i.source not in selected}
        proposed = [replace(i) for i in self.chosen]
        try:
            for item in proposed:
                propose(item, name.strip(), reserved)
                reserved.add(item.destination)
            validate(self.preview, proposed)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Choose another destination", str(exc))
            return
        changes = {i.source: i.destination for i in proposed}
        for n, item in enumerate(self.items):
            if item.source in changes:
                item.destination = changes[item.source]
                item.error = ""
                self.destination_cell(n)

    def filter(self):
        self.category = self.types.currentText()
        query, idx = self.search.text().casefold().strip(), self.sizes.currentIndex()
        for n, item in enumerate(self.items):
            mb = item.size / 1048576
            visible = (query in item.source.name.casefold() and self.category in ("All types", item.category)
                       and (True, mb < 1, 1 <= mb < 100, mb >= 100)[idx])
            self.grid.setRowHidden(n, not visible)
        self.count_selection()

    def count_selection(self):
        visible = [i for n, i in enumerate(self.items) if not self.grid.isRowHidden(n)]
        self.chosen = [i for i in visible if i.selected]
        total = len(self.chosen)
        detail = "Folders move with all contents" if self.mode == "Folders" else size_text(sum(i.size for i in self.chosen))
        self.selection.setText(f"{total} of {len(visible)} visible selected    ·    {detail}" if visible else "No matching items")
        self.move_btn.setEnabled(bool(total))
        self.group_btn.setEnabled(bool(total))

    def review(self, preview=None):
        creating = preview is not None
        if not creating:
            preview = replace(self.preview, items=self.chosen[:])
        chosen = preview.items
        try:
            validate(preview, chosen)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Check the proposed moves", str(exc))
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Confirm organization")
        dlg.resize(min(820, self.width()-50), min(510, self.height()-60))
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.setSpacing(12)
        lay.addWidget(label("Review " + quantity(len(chosen), "new shortcut" if creating else "selected item"), "heading"))
        lay.addWidget(Elided(str(preview.root)))
        t = table(["Application", "Create shortcut in"] if creating else ["From", "Move to"], [0, 0])
        for item in chosen:
            fill(t, [item.application.name if creating else item.source.name, item.destination.relative_to(preview.root)])
        lay.addWidget(t, 1)
        if in_onedrive(preview.root):
            lay.addWidget(label("OneDrive may sync these changes to your other devices.", "notice", True))
        lay.addWidget(label("Existing files stay in place. New conflicts will be skipped. Undo is available in History.", "muted", True))
        action = "Create " + quantity(len(chosen), "shortcut") if creating else "Move " + quantity(len(chosen), "item")
        confirm = button(action, dlg.accept, "primary")
        confirm.setAutoDefault(False)
        cancel = button("Cancel", dlg.reject)
        cancel.setDefault(True)
        row(lay, None, cancel, confirm)
        if not dlg.exec():
            return
        if preview.is_project or any(i.project for i in chosen):
            if not question(self, "Project detected", "These moves could break project paths or build settings. Move them anyway?", "Move anyway"):
                return
        self.busy("Preparing shortcuts…" if creating else "Preparing moves…",
                  journal_job(self.dbfile, "apply", preview), self.completed)

    def completed(self, batch):
        self.preview = self.matches = None
        self.active_batch = batch
        self.page = "History"
        self.go("History")
        self.busy("Updating folder…", lambda progress: scan(self.root, progress), self.scanned)

    def duplicate_page(self):
        self.layout.addWidget(Elided(str(self.root)))
        self.layout.addWidget(label("Compare loose files by size, SHA-256 and byte content. Files stay where they are.", "muted", True))
        row(self.layout, button("Check for duplicates" if self.matches is None else "Check again",
                                self.find_duplicates, "primary", "Duplicates"), None)
        if self.matches is None:
            self.layout.addStretch()
            return
        groups, failed = self.matches
        headline = quantity(len(groups), "group") + " of identical files" if groups else "No identical files found among compared files"
        self.layout.addWidget(label(headline, "heading", True))
        if failed:
            self.layout.addWidget(button(f"{len(failed)} checks skipped", lambda: self.details("Skipped checks", failed), "link"))
        t = table(["Group", "File name", "Size"], [86, 0, 120])
        for n, group in enumerate(groups, 1):
            for item in group:
                fill(t, [n, item.source.name, size_text(item.size)])
        self.layout.addWidget(t, 1)
        row(self.layout, None, button("Open folder in Explorer", self.explore))

    def explore(self):
        try:
            if check_root(self.root) != self.preview.root_id:
                raise ValueError("Folder changed. Scan again.")
            os.startfile(str(self.root), "explore")
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Cannot open folder", str(exc))

    def find_duplicates(self):
        self.busy("Comparing files…", lambda progress: duplicates(self.preview, progress), self.found)

    def found(self, results):
        self.matches = results
        self.go("Duplicates")

    def history(self):
        self.recovered = 0
        batches = self.db.batches()
        if not batches:
            self.layout.addWidget(label("No moves yet", "heading"))
            self.layout.addWidget(label("After a cleanup, open this page to check each result or undo the moves.", "muted", True))
            self.layout.addStretch()
            return
        combo = Dropdown()
        combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        for b in batches:
            combo.addItem(f"#{b['id']}    {b['created']}    ·    {Path(b['root']).name}", b["id"])
        combo.setCurrentIndex(max(0, combo.findData(getattr(self, "active_batch", None))))
        self.undo_btn = button("Undo moves", self.undo, glyph="Undo", color=self.c["accent"])
        row(self.layout, (combo, 1), self.undo_btn)
        path = label("", "muted", True)
        self.layout.addWidget(path)
        stats = label("", "strong", True)
        self.layout.addWidget(stats)
        t = table(["Result", "Original", "Destination"], [123, 0, 0])
        self.layout.addWidget(t, 1)
        detail = label("", "muted", True)
        self.layout.addWidget(detail)
        def update():
            self.active_batch = combo.currentData()
            entries = self.db.entries(self.active_batch)
            folder = Path(batches[combo.currentIndex()]["root"])
            path.setText(str(folder))
            t.setRowCount(0)
            counts = Counter(r["state"] for r in entries)
            self.undo_btn.setText("Undo shortcuts" if entries and staged(Path(entries[0]["src"])) else "Undo moves")
            titles = {"Moved": "Created", "Restored": "Undone"} if self.undo_btn.text() == "Undo shortcuts" else {}
            stats.setText("     ·     ".join(f"{titles.get(key, key)}  {count}" for key, count in counts.items()))
            for r in entries:
                new = staged(Path(r["src"]))
                state = {"Moved":"Created", "Restored":"Undone"}.get(r["state"], r["state"]) if new else r["state"]
                n = fill(t, [state, "New shortcut" if new else Path(r["src"]).name, Path(r["dst"]).relative_to(folder)])
                t.item(n, 0).setToolTip(r["detail"])
                t.item(n, 1).setToolTip(r["src"])
                t.item(n, 2).setToolTip(r["dst"])
            self.undo_btn.setEnabled(bool(counts["Moved"] or counts["Undo blocked"]))
            detail.setText("Select a row for details. Undo skips changed items and occupied original names.")
        def selected(r, *_):
            if r >= 0 and t.item(r, 0):
                detail.setText(t.item(r, 0).toolTip() or t.item(r, 2).toolTip())
        t.currentCellChanged.connect(selected)
        combo.currentIndexChanged.connect(update)
        update()

    def undo(self):
        action = self.undo_btn.text()
        message = ("Move the unchanged new shortcuts back into TidySpace storage? Installed apps stay in place."
                   if action == "Undo shortcuts" else "Return unchanged items in this batch to their original locations?")
        if question(self, "Undo cleanup", message, action):
            self.busy("Checking moved items…", journal_job(self.dbfile, "undo", self.active_batch), self.completed)

    def settings(self):
        self.layout.addWidget(label("Appearance", "heading"))
        dark = QCheckBox("Dark mode")
        dark.setChecked(self.dark)
        def change_theme(enabled):
            self.dark = enabled
            self.db.set("dark", enabled)
            self.shell()
            self.go("Settings")
        dark.toggled.connect(change_theme)
        self.layout.addWidget(dark)
        motion = QCheckBox("Animate page transitions")
        motion.setChecked(self.motion)
        def set_motion(enabled):
            self.motion = enabled
            self.db.set("motion", enabled)
        motion.toggled.connect(set_motion)
        self.layout.addWidget(motion)
        rule(self.layout)
        row(self.layout, label("Saved folders", "heading"), None, button("Add folder", self.choose, glyph="Plus"))
        for path in dict.fromkeys([*map(str, self.places.values()), *self.saved]):
            widgets = [(Elided(path, "strong"), 1), button("Open", lambda s=path: self.open_root(Path(s)))]
            if path in self.saved:
                widgets.append(button("Forget", lambda s=path: self.forget(s), "link"))
            row(self.layout, *widgets)
        rule(self.layout)
        self.layout.addWidget(label("Privacy and storage", "heading"))
        self.layout.addWidget(label("Scans run locally. Preferences and move history are saved on this PC. Forgetting a folder removes its shortcut only.", "muted", True))
        self.layout.addWidget(Elided(str(self.dbfile)))
        self.layout.addStretch()

    def forget(self, path):
        self.saved.remove(path)
        self.db.set("saved", self.saved)
        if path == str(self.root):
            self.db.set("recent", str(downloads()))
        self.go("Settings")


def main():
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TidySpace.Desktop.1")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    DATA.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(DATA / "app.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        QMessageBox.information(None, "TidySpace", "Another window is open or local storage is unavailable.")
        return 1
    window = Window()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
