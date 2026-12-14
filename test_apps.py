import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pythoncom
from win32com.shell import shell

from organizer import Journal, scan, shortcut_preview, propose
from appcatalog import applications, shortcut_name, write_shortcut


class AppsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        apps = applications()
        cls.apps = [next(a for a in apps if a.kind == k) for k in ("Desktop", "Packaged") if any(a.kind == k for a in apps)]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.root = base / "Desktop"
        self.root.mkdir()
        self.cache = base / "Cache"
        self.enterContext(patch("organizer.DATA", self.cache))
        self.enterContext(patch("organizer.desktops", return_value={"Desktop": self.root}))
        self.db = Journal(base / "test.sqlite")
        self.addCleanup(self.db.db.close)

    def target(self, p):
        link = pythoncom.CoCreateInstance(shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER,
                                           shell.IID_IShellLink)
        link.QueryInterface(pythoncom.IID_IPersistFile).Load(str(p))
        return tuple(link.GetIDList())

    def test_apps_targets_and_undo(self):
        self.assertTrue(self.apps)
        preview = shortcut_preview(self.root, self.apps, "Study")
        self.assertFalse((self.root / "Study").exists())
        batch = self.db.apply(preview)
        for i in preview.items:
            self.assertEqual(self.target(i.destination), i.application.pidl)
        self.db.update(self.db.entries(batch)[0]["id"], "Moving")
        self.db.recover()
        self.db.undo(batch)
        for i in preview.items:
            self.assertFalse(i.destination.exists())
            self.assertEqual(self.target(i.source), i.application.pidl)

    def test_no_overwrite_and_no_escape(self):
        for name in ("..", "C:\\Windows", ".", "nul", " "):
            with self.assertRaises(ValueError):
                shortcut_preview(self.root, self.apps, name)
        preview = shortcut_preview(self.root, self.apps[:1], "Apps")
        dest = preview.items[0].destination
        dest.parent.mkdir()
        dest.write_text("external")
        with self.assertRaises(ValueError):
            shortcut_preview(self.root, self.apps[:1], "Apps")
        batch = self.db.apply(preview)
        self.assertEqual("Skipped", self.db.entries(batch)[0]["state"])
        self.assertEqual(dest.read_text(), "external")

    def test_existing_links(self):
        path = self.root / "Existing.lnk"
        write_shortcut(path, self.apps[0])
        (self.root / "TidySpace.lnk").write_text("keep")
        p = scan(self.root)
        self.assertFalse(p.items)
        self.assertEqual(len(p.shortcuts), 1)
        link = p.shortcuts[0]
        self.assertFalse(link.selected)
        link.selected = True
        propose(link, "School")
        p.items = [link]
        batch = self.db.apply(p)
        self.assertEqual(self.target(link.destination), self.apps[0].pidl)
        self.db.undo(batch)
        self.assertEqual(self.target(path), self.apps[0].pidl)
        self.assertTrue((self.root / "TidySpace.lnk").exists())

    def test_changed_shortcut(self):
        p = shortcut_preview(self.root, self.apps[:1], "Apps")
        batch = self.db.apply(p)
        link = p.items[0].destination
        link.write_text("changed")
        self.db.undo(batch)
        self.assertEqual(self.db.entries(batch)[0]["state"], "Undo blocked")
        self.assertEqual(link.read_text(), "changed")

    def test_shortcut_name(self):
        self.assertEqual(shortcut_name("A:B/C"), "A_B_C.lnk")
        self.assertEqual(shortcut_name("CON"), "_CON.lnk")
