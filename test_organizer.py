import ctypes
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from organizer import Journal, scan, propose, duplicates


class OrganizerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "Downloads"
        self.root.mkdir()
        self.dbfile = self.base / "test.sqlite"
        self.history = Journal(self.dbfile)
        self.addCleanup(self.history.db.close)

    def write(self, name, data="example"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data)
        return path

    def test_types_and_skips(self):
        for name in ("A.MPP", "b.jfif", "c.PDF", "d.apk", "e.sql", "raw.xyz", "a.lnk",
                     "file.crdownload", "desktop.ini", "folder/abc.doc", "Photos/old.png", "~$test.xlsx"):
            self.write(name)
        p = scan(self.root)
        self.assertEqual(len(p.skipped), 5)
        self.assertEqual([i.selected for i in p.items], [True]*5 + [False, False])
        self.history.apply(p)
        for path in ("Documents/Project Plans/A.MPP", "Photos/b.jfif", "Documents/PDF/c.PDF",
                     "Installers/d.apk", "Code/e.sql", "raw.xyz", "folder/abc.doc"):
            self.assertTrue((self.root / path).exists(), path)
        self.assertFalse(any(i.selected for i in scan(self.root).items))

    def test_collision_and_restart(self):
        src = self.write("image.jpg")
        old = self.write("Photos/image.jpg", "keep")
        p = scan(self.root)
        self.assertEqual(p.items[0].destination.name, "image (1).jpg")
        batch = self.history.apply(p)
        self.assertFalse(src.exists())
        j = Journal(self.dbfile)
        self.addCleanup(j.db.close)
        j.undo(batch)
        self.assertEqual(src.read_text(), "example")
        self.assertEqual(old.read_text(), "keep")

    def test_duplicate_comparison(self):
        for n, data in enumerate(["abcd", "dcba", "abcd", "abc", "abcd"]):
            self.write(f"{n}.txt", data)
        groups, errors = duplicates(scan(self.root))
        self.assertEqual(errors, [])
        self.assertEqual([[i.source.name for i in group] for group in groups], [["0.txt", "2.txt", "4.txt"]])

    def test_numbered_names_in_same_batch(self):
        self.write("Photos/book.jpg", "first")
        self.write("book.jpg", "second")
        self.write("book (1).jpg", "third")
        rows = self.history.entries(self.history.apply(scan(self.root)))
        self.assertEqual([r["state"] for r in rows], ["Moved", "Moved"])
        self.assertEqual({p.read_text() for p in (self.root / "Photos").iterdir()}, {"first", "second", "third"})

    def test_hidden_and_blocked_target(self):
        hidden = self.write("private.jpg")
        self.assertTrue(ctypes.windll.kernel32.SetFileAttributesW(str(hidden), 2))
        self.write("Photos", "keep")
        self.write("picture.jpg")
        p = scan(self.root)
        self.assertEqual(p.skipped[0][0], hidden.name)
        self.assertFalse(any(i.selected for i in p.items))
        self.assertTrue(next(i for i in p.items if i.source.name == "picture.jpg").error)
        self.assertEqual((self.root / "Photos").read_text(), "keep")

    def test_stale_preview_and_occupied_target(self):
        src = self.write("paper.doc")
        self.write("other.txt")
        p = scan(self.root)
        src.write_text("changed!")
        other = self.write("Documents/Text/other.txt", "preserve")
        rows = self.history.entries(self.history.apply(p))
        self.assertEqual([r["state"] for r in rows], ["Skipped", "Skipped"])
        self.assertEqual(other.read_text(), "preserve")
        self.assertTrue(src.exists())

    def test_undo_guards(self):
        src = self.write("one.jpg")
        self.write("two.jpg")
        batch = self.history.apply(scan(self.root))
        src.write_text("new")
        self.write("Photos/two.jpg", "changed")
        self.history.undo(batch)
        self.assertEqual([r["state"] for r in self.history.entries(batch)], ["Undo blocked"]*2)
        self.assertEqual(src.read_text(), "new")
        self.assertEqual((self.root / "Photos/two.jpg").read_text(), "changed")

    def test_intact_folder(self):
        self.write("demo/.git/config")
        self.write("demo/sub/deep/a.py")
        p = scan(self.root)
        self.assertTrue(p.items[0].project)
        self.assertFalse(p.items[0].selected)
        p.items[0].selected = True
        batch = self.history.apply(p)
        self.assertTrue((self.root / "Folders/demo/sub/deep/a.py").exists())
        self.history.undo(batch)
        self.assertTrue((self.root / "demo/.git/config").exists())
        batch = self.history.apply(p)
        self.write("Folders/demo/sub/deep/a.py", "a different file")
        self.history.undo(batch)
        self.assertEqual(self.history.entries(batch)[0]["state"], "Undo blocked")

    def test_interruption(self):
        self.write("a.jpg")
        self.write("b.jpg")
        with patch.object(self.history, "update", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.history.apply(scan(self.root))
        self.assertEqual(self.history.recover(), 2)
        self.assertEqual([r["state"] for r in self.history.entries(1)], ["Moved", "Skipped"])
        self.history.undo(1)
        self.assertTrue((self.root / "a.jpg").exists())
        self.history.update(1, "Restoring")
        self.history.recover()
        self.assertEqual(self.history.entries(1)[0]["state"], "Restored")

    def test_custom_destination(self):
        self.write("a.pdf")
        self.write("work/file.py")
        p = scan(self.root)
        for dest in ("../Outside", "C:\\Outside", "NUL", "x:y", "a."):
            with self.assertRaises(ValueError):
                propose(p.items[0], dest)
        propose(p.items[0], "work")
        p.items[1].selected = True
        with self.assertRaises(ValueError):
            self.history.apply(p)
        propose(p.items[0], "Reports/2026")
        self.history.apply(p)
        self.assertTrue((self.root / "Reports/2026/a.pdf").exists())

    def test_locked_file(self):
        src = self.write("locked.jpg")
        k = ctypes.WinDLL("kernel32")
        k.CreateFileW.restype = ctypes.c_void_p
        handle = k.CreateFileW(str(src), 0x80000000, 1, None, 3, 0, None)
        self.assertNotEqual(handle, ctypes.c_void_p(-1).value)
        try:
            batch = self.history.apply(scan(self.root))
            self.assertEqual(self.history.entries(batch)[0]["state"], "Failed")
            self.assertTrue(src.exists())
        finally:
            k.CloseHandle(ctypes.c_void_p(handle))


if __name__ == "__main__":
    unittest.main()
