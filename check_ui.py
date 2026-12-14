"""Run an offline GUI acceptance pass against a fresh disposable folder."""
import os
import sys
import tempfile
from pathlib import Path
from time import monotonic
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "windows")
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QCheckBox, QPushButton, QDialog, QMessageBox
from PySide6.QtTest import QTest
from app import Window


def settled(w):
    end = monotonic()+20
    while w.job and monotonic() < end:
        QTest.qWait(40)
    assert not w.job, "Worker timeout"
    QTest.qWait(230)


def click_modal(text):
    def click():
        dlg = QApplication.activeModalWidget()
        for btn in dlg.findChildren(QPushButton):
            if btn.text().startswith(text):
                btn.click()
                return
        dlg.reject()
        raise AssertionError(text)
    QTimer.singleShot(100, click)


def run():
    app = QApplication([])
    app.setStyle("Fusion")
    out = Path(__file__).parent / "checks"
    out.mkdir(exist_ok=True)
    def shot(key):
        settled(w)
        assert w.grab().save(str(out / f"{key}-{os.getenv('QT_SCALE_FACTOR','1')}.png"))
    with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
        root = Path(tmp) / "Downloads"
        root.mkdir()
        for i, ext in enumerate(("mp3", "mp4", "jpg", "pdf", "exe", "zip", "py", "docx", "odd")):
            (root / f"Example {i}.{ext}").write_bytes(bytes(800*(i+1)**2))
        (root / "Copy.pdf").write_bytes((root / "Example 3.pdf").read_bytes())
        (root / "Projects").mkdir()
        (root / "Projects" / "package.json").write_text("{}")
        db = Path(tmp) / "test.db"
        w = Window(db, root)
        w.setAttribute(Qt.WA_DontShowOnScreen)
        w.resize(1100, 758)
        w.show()
        shot("overview")
        assert w.preview and len(w.preview.items) == 11
        w.navigation["Organizer"].click()
        shot("files")
        assert len(w.chosen) == 9
        w.search.setText("copy")
        assert len(w.chosen) == 1
        click_modal("Cancel")
        w.move_btn.click()
        assert (root / "Copy.pdf").exists()
        click_modal("Move ")
        w.move_btn.click()
        shot("history")
        assert (root / "Documents/PDF/Copy.pdf").exists()
        assert w.page == "History"
        w.close()
        w = Window(db, root)
        w.setAttribute(Qt.WA_DontShowOnScreen)
        w.show()
        settled(w)
        w.navigation["History"].click()
        click_modal("Undo moves")
        w.undo_btn.click()
        settled(w)
        assert (root / "Copy.pdf").exists()
        w.navigation["Duplicates"].click()
        w.find_duplicates()
        shot("duplicates")
        assert len(w.matches[0]) == 1
        w.navigation["Settings"].click()
        w.body.findChildren(QCheckBox)[0].click()
        shot("settings")
        assert w.dark
        w.go("Overview")
        shot("dark")
        w.resize(836, 535)
        w.show_folders()
        shot("folders")
        assert len(w.items) == 1 and not w.chosen
        w.select(True)
        assert len(w.chosen) == 1
        click_modal("Move ")
        QTimer.singleShot(250, lambda: QApplication.activeModalWidget().reject())
        w.review()
        assert (root / "Projects").exists()
        w.close()
        desktop = Path(tmp) / "Desktop"
        local = Path(tmp) / "Local"
        local.mkdir()
        for name in ["Homework", "Notes", "Travel"]:
            (desktop / name).mkdir(parents=True)
            (desktop / name / "keep.txt").write_text("keep")
        (desktop / "loose.pdf").write_text("loose")
        (desktop / "TidySpace.lnk").write_text("shortcut")
        (desktop / "Example.lnk").write_text("link")
        locations = {"Desktop": desktop, "Local Desktop": local}
        with patch("app.desktops", return_value=locations), patch("organizer.desktops", return_value=locations), \
                patch("organizer.DATA", Path(tmp) / "Cache"), \
                patch.dict(os.environ, {"OneDrive": str(desktop.parent)}):
            w = Window(db, root)
            w.setAttribute(Qt.WA_DontShowOnScreen)
            w.resize(835, 535)
            w.show()
            settled(w)
            w.place_buttons["Local Desktop"].click()
            settled(w)
            assert w.root == local and w.mode == "Folders"
            w.place_buttons["Desktop"].click()
            settled(w)
            assert w.root == desktop and w.mode == "Folders" and len(w.items) == 3
            assert not any(i.selected for i in w.preview.items)
            for n in [0, 1]:
                w.grid.item(n, 0).setCheckState(Qt.Checked)
            with patch("app.QInputDialog.getText", return_value=("School", True)):
                w.group_btn.click()
            shot("desktop")
            assert len(w.chosen) == 2 and all(i.destination.parent.name == "School" for i in w.chosen)
            assert not (desktop / "School").exists()
            click_modal("Move ")
            w.move_btn.click()
            settled(w)
            assert all((desktop / "School" / k / "keep.txt").is_file() for k in ("Homework", "Notes"))
            assert (desktop / "Travel/keep.txt").exists() and (desktop / "loose.pdf").exists()
            assert (desktop / "TidySpace.lnk").exists()
            click_modal("Undo moves")
            w.undo_btn.click()
            settled(w)
            assert all((desktop / k / "keep.txt").is_file() for k in ("Homework", "Notes"))
            w.navigation["Apps"].click()
            settled(w)
            assert w.catalog and not w.selected_apps
            w.resize(1040, 690)
            QTest.qWait(1500)
            w.app_grid.item(0, 0).setCheckState(Qt.Checked)
            w.app_search.setText("NoMatchingApplicationHere123456")
            assert not w.selected_apps
            w.app_search.clear()
            assert len(w.selected_apps) == 1
            shot("apps")
            with patch("app.QInputDialog.getText", return_value=("Tools", True)):
                click_modal("Create ")
                w.create_btn.click()
            settled(w)
            assert len(list((desktop / "Tools").glob("*.lnk"))) == 1
            assert w.undo_btn.text() == "Undo shortcuts"
            click_modal("Undo shortcuts")
            w.undo_btn.click()
            settled(w)
            assert not list((desktop / "Tools").glob("*.lnk"))
            w.navigation["Apps"].click()
            next(b for b in w.body.findChildren(QPushButton) if b.text() == "Group Desktop shortcuts").click()
            settled(w)
            assert w.mode == "Shortcuts" and len(w.items) == 1 and not w.chosen
            w.select(True)
            with patch("app.QInputDialog.getText", return_value=("School", True)):
                w.group_btn.click()
            shot("shortcuts")
            click_modal("Move ")
            w.move_btn.click()
            settled(w)
            assert (desktop / "School/Example.lnk").read_text() == "link"
            assert (desktop / "TidySpace.lnk").exists()
            click_modal("Undo moves")
            w.undo_btn.click()
            settled(w)
            assert (desktop / "Example.lnk").read_text() == "link"
            w.close()
        print("PASS - installed app library, shortcut creation, grouping and Undo")
        print("PASS - Desktop, Local Desktop, group preview, selective move and undo")
        print("PASS - preview, filtering, cancel, move, restart, undo, duplicates, dark mode, project warning")


if __name__ == "__main__":
    run()
