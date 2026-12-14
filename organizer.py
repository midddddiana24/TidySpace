"""Windows-only, same-volume organization. No delete, copy or overwrite operations."""
from collections import defaultdict
from dataclasses import dataclass, field
from uuid import uuid4
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys
import winreg
from appcatalog import shortcut_name, write_shortcut


TYPES = {
    "Documents/Word": "doc docx docm dotx odt rtf",
    "Documents/PDF": "pdf",
    "Documents/Excel": "xls xlsx xlsm csv ods",
    "Documents/PowerPoint": "ppt pptx ppsx odp",
    "Documents/Project Plans": "mpp mpt",
    "Documents/Text": "txt md log",
    "Photos": "jpg jpeg jfif png gif bmp heic webp tif tiff svg avif dng raw",
    "Videos": "mp4 mov mkv avi webm wmv m4v mpg mpeg 3gp",
    "Audio": "mp3 wav aac m4a ogg flac wma opus",
    "Installers": "exe msi msix appx apk msixbundle",
    "Archives": "zip rar 7z tar gz tgz bz2 xz iso",
    "Code": "py pyw js jsx ts tsx html htm css xml json sql java cpp c h cs php ipynb go rs yaml yml",
}
BY_EXT = {"." + ext: Path(folder) for folder, exts in TYPES.items() for ext in exts.split()}
CATEGORIES = list(dict.fromkeys(p.parts[0] for p in BY_EXT.values())) + ["Others"]
RESERVED = {s.casefold() for s in CATEGORIES + ["Folders"]}
PROJECT = {".git", ".venv", "package.json", "node_modules", "requirements.txt", "pyproject.toml",
           "composer.json", "cargo.toml", "go.mod", "pom.xml", "pubspec.yaml", "build.gradle"}
IGNORED = {".lnk", ".url", ".website", ".tmp", ".temp", ".part", ".partial", ".crdownload",
           ".download", ".opdownload", ".filepart", ".sys", ".dll", ".ini"}
UNSAFE = (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM | stat.FILE_ATTRIBUTE_REPARSE_POINT
          | stat.FILE_ATTRIBUTE_OFFLINE | 0x40000 | 0x400000)
DATA = Path(os.environ["LOCALAPPDATA"]) / "TidySpace"


def shell_folder(value, fallback):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
            return Path(os.path.expandvars(winreg.QueryValueEx(key, value)[0]))
    except OSError:
        return Path.home() / fallback


def downloads():
    return shell_folder("{374DE290-123F-4565-9164-39C4925E467B}", "Downloads")


def desktops():
    active = shell_folder("Desktop", "Desktop")
    local = Path.home() / "Desktop"
    locations = {"Desktop": active}
    if local != active and local.is_dir():
        locations["Local Desktop"] = local
    return locations


def in_onedrive(path):
    return any(os.environ.get(k) and path.is_relative_to(Path(os.environ[k]))
               for k in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"))


def size_text(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:,.0f} B" if unit == "B" else f"{n:,.2f} {unit}"
        n /= 1024


def check_dir(path):
    st = path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_file_attributes & UNSAFE:
        raise ValueError(f"Choose a regular, locally stored folder. Protected or linked path: {path}")
    return st


def check_root(root):
    if not root.is_absolute() or root.parent == root or root.drive.startswith("\\") or ".." in root.parts:
        raise ValueError("Choose a folder on a local drive, below the drive root.")
    if root in (Path.home(), Path.home().parent) or DATA.is_relative_to(root):
        raise ValueError("Choose a more specific folder, such as Downloads.")
    for name in ("WINDIR", "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "LOCALAPPDATA", "APPDATA"):
        if os.getenv(name) and root.is_relative_to(Path(os.environ[name])):
            raise ValueError("Windows and application data folders are protected.")
    for folder in reversed(root.parents):
        if folder.parent != folder:
            check_dir(folder)
    st = check_dir(root)
    return f"{st.st_dev}:{st.st_ino}"


def path_parts(relative):
    p = Path(relative)
    if p.anchor or not p.parts or any(s in ("..", ".") or os.path.isreserved(s)
                                     or s.startswith(".") for s in p.parts):
        raise ValueError("Use a relative folder name such as Documents\\Reports.")
    return p.parts


def prepare(root, relative, create=False):
    folder = root
    for name in path_parts(relative):
        folder /= name
        if create:
            folder.mkdir(exist_ok=True)
        try:
            check_dir(folder)
        except FileNotFoundError:
            if create:
                raise
            break


def tag(st):
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_birthtime_ns)


def identity(path):
    st = path.lstat()
    if st.st_file_attributes & UNSAFE or not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode)):
        raise ValueError("Protected, linked or unavailable item")
    return tag(st)


def fingerprint(path):
    """Track edits inside a moved directory without following any links or reading file contents."""
    digest = hashlib.sha256()

    def visit(p):
        st = p.lstat()
        digest.update(repr((str(p.relative_to(path)), tag(st))).encode("utf-8", "surrogatepass"))
        if stat.S_ISDIR(st.st_mode) and not st.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            for child in sorted(p.iterdir(), key=lambda x: x.name):
                visit(child)

    identity(path)
    visit(path)
    return digest.hexdigest()


def project(path):
    with os.scandir(path) as entries:
        return any(e.name.casefold() in PROJECT or e.name.lower().endswith((".sln", ".csproj")) for e in entries)


@dataclass
class Item:
    source: Path
    stamp: tuple
    folder: bool
    category: str
    destination: Path
    selected: bool
    project: bool = False
    error: str = ""
    application: object = None

    @property
    def size(self):
        return 0 if self.folder else self.stamp[2]


@dataclass
class Preview:
    root: Path
    root_id: str
    items: list
    skipped: list
    is_project: bool
    shortcuts: list = field(default_factory=list)


def shortcut_preview(root, apps, relative):
    root_id = check_root(root)
    prepare(root, relative)
    if root not in desktops().values():
        raise ValueError("Choose a personal Desktop for app shortcuts.")
    stage = DATA / "Shortcuts" / uuid4().hex
    items, reserved = [], set()
    for app in apps:
        name = shortcut_name(app.name)
        src = stage / name
        if src in reserved:
            raise ValueError("Two apps have the same shortcut name. Add them to separate groups.")
        reserved.add(src)
        dst = root / relative / name
        if os.path.lexists(dst):
            raise ValueError(f"{name} already exists there. Deselect it or choose another folder.")
        items.append(Item(src, (), False, "Apps", dst, True, application=app))
    return Preview(root, root_id, items, [], False)


def staged(src):
    return (src.parent.parent == DATA / "Shortcuts" and len(src.parent.name) == 32
            and all(c in "0123456789abcdef" for c in src.parent.name) and src.suffix == ".lnk")


def valid_original(src, root):
    if src.parent == root:
        return True
    if not staged(src):
        return False
    for folder in (DATA, src.parent.parent, src.parent):
        check_dir(folder)
    return True


def propose(item, relative, reserved=()):
    root = item.source.parent
    prepare(root, relative)
    base = root / relative / item.source.name
    dest = base
    suffix = "" if item.folder else base.suffix
    stem = base.name.removesuffix(suffix)
    i = 1
    while os.path.lexists(dest) or dest in reserved:
        dest = base.with_name(f"{stem} ({i}){suffix}")
        i += 1
    item.destination = dest
    item.error = ""


def scan(root, progress=lambda _: None):
    root = Path(root)
    root_id = check_root(root)
    is_project = project(root)
    desktop = root in desktops().values()
    manual = is_project or desktop
    shortcuts = []
    items, skipped, reserved = [], [], set()
    for source in sorted(root.iterdir(), key=lambda x: x.name.casefold()):
        try:
            stamp = identity(source)
            folder = source.is_dir()
            ext = source.suffix.lower()
            if desktop and not folder and ext == ".lnk" and not source.name.startswith("."):
                if source.name.casefold() == "tidyspace.lnk":
                    skipped.append((source.name, "TidySpace shortcut"))
                    continue
                item = Item(source, stamp, False, "Apps", root / "Apps" / source.name, False)
                try:
                    propose(item, "Apps", reserved)
                    reserved.add(item.destination)
                except (OSError, ValueError) as exc:
                    item.error = str(exc)
                shortcuts.append(item)
                continue
            if source.name.startswith((".", "~$")) or (not folder and ext in IGNORED):
                skipped.append((source.name, "Temporary, shortcut or protected item"))
                continue
            if folder and source.name.casefold() in RESERVED:
                skipped.append((source.name, "Category folder"))
                continue
            if folder and (DATA.is_relative_to(source) or Path(sys.executable).is_relative_to(source)
                           or Path(__file__).is_relative_to(source)):
                skipped.append((source.name, "Contains this application or its data"))
                continue
            relative = Path("Folders") if folder else BY_EXT.get(ext, Path("Others"))
            category = relative.parts[0]
            item = Item(source, stamp, folder, category, root / relative / source.name,
                        not folder and category != "Others" and not manual, folder and project(source))
            try:
                propose(item, relative, reserved)
                reserved.add(item.destination)
            except (OSError, ValueError) as exc:
                item.error, item.selected = str(exc), False
            items.append(item)
        except (ValueError, OSError) as exc:
            skipped.append((source.name, str(exc)))
    return Preview(root, root_id, items, skipped, is_project, shortcuts)


def validate(preview, chosen):
    if check_root(preview.root) != preview.root_id:
        raise ValueError("The source folder has changed. Scan again.")
    destinations = set()
    folders = {i.source for i in chosen if i.folder}
    for item in chosen:
        dest = item.destination
        if item.application is not None:
            if (not staged(item.source) or dest.name != item.source.name or preview.root not in desktops().values()
                    or dest.parent == preview.root):
                raise ValueError("Invalid shortcut destination.")
        elif item.error or item.source.parent != preview.root:
            raise ValueError("Resolve the highlighted paths before moving.")
        path_parts(dest.parent.relative_to(preview.root))
        if dest in destinations or any(parent in folders for parent in dest.parents):
            raise ValueError("Two moves conflict. Check for identical destinations or a destination inside a selected folder.")
        destinations.add(dest)
    if any(parent in destinations for dest in destinations for parent in dest.parents):
        raise ValueError("A proposed destination contains another move. Choose separate destinations.")


def duplicates(preview, progress=lambda _: None):
    by_size = defaultdict(list)
    for item in preview.items:
        if not item.folder:
            by_size[item.size].append(item)
    hashes, failed = defaultdict(list), []
    candidates = [i for group in by_size.values() if len(group) > 1 for i in group]
    for n, item in enumerate(candidates, 1):
        progress(f"Checking file {n} of {len(candidates)}")
        try:
            if identity(item.source) != item.stamp:
                raise ValueError("Changed since scan")
            with item.source.open("rb") as f:
                key = hashlib.file_digest(f, "sha256").digest()
            hashes[key].append(item)
        except (OSError, ValueError) as exc:
            failed.append((item.source.name, str(exc)))
    results = []
    for group in hashes.values():
        if len(group) < 2:
            continue
        progress("Comparing file contents…")
        same = [group[0]]
        for other in group[1:]:
            try:
                if any(identity(i.source) != i.stamp for i in (group[0], other)):
                    raise ValueError("Changed during comparison")
                with group[0].source.open("rb") as a, other.source.open("rb") as b:
                    while True:
                        block = a.read(1024 * 1024)
                        if block != b.read(1024 * 1024):
                            break
                        if not block:
                            if all(identity(i.source) == i.stamp for i in (group[0], other)):
                                same.append(other)
                            break
            except (ValueError, OSError) as exc:
                failed.append((other.source.name, str(exc)))
        if len(same) > 1:
            results.append(same)
    return results, failed


class Journal:
    def __init__(self, dbfile=DATA / "history.sqlite"):
        dbfile.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(dbfile, autocommit=True)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
            CREATE TABLE IF NOT EXISTS batches(id INTEGER PRIMARY KEY,created TEXT,root TEXT,root_id TEXT);
            CREATE TABLE IF NOT EXISTS moves(id INTEGER PRIMARY KEY,batch INTEGER,src TEXT,dst TEXT,
                signature TEXT,state TEXT,detail TEXT);
        """)

    def get(self, key, default):
        row = self.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (key, json.dumps(value)))

    def batches(self):
        return self.db.execute("SELECT * FROM batches ORDER BY id DESC").fetchall()

    def entries(self, batch):
        return self.db.execute("SELECT * FROM moves WHERE batch=? ORDER BY id", (batch,)).fetchall()

    def update(self, key, state, detail=""):
        self.db.execute("UPDATE moves SET state=?, detail=? WHERE id=?", (state, detail, key))

    def apply(self, preview, progress=lambda _: None):
        chosen = [i for i in preview.items if i.selected]
        validate(preview, chosen)
        if chosen and chosen[0].application is not None:
            stage = chosen[0].source.parent
            stage.parent.mkdir(exist_ok=True, parents=True)
            check_dir(DATA)
            check_dir(stage.parent)
            stage.mkdir()
        self.db.execute("BEGIN IMMEDIATE")
        try:
            batch = self.db.execute("INSERT INTO batches VALUES(NULL,?,?,?)",
                                    (datetime.now().strftime("%Y-%m-%d  %H:%M:%S"),
                                     str(preview.root), preview.root_id)).lastrowid
            self.db.executemany("INSERT INTO moves VALUES(NULL,?,?,?,'','Queued','')",
                                [(batch, str(i.source), str(i.destination)) for i in chosen])
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        for n, (row, item) in enumerate(zip(self.entries(batch), chosen), 1):
            progress(f"Moving {n} of {len(chosen)}")
            src, dst = item.source, item.destination
            try:
                if check_root(preview.root) != preview.root_id:
                    raise ValueError("Folder changed since preview.")
                if item.application is not None:
                    if not valid_original(src, preview.root) or os.path.lexists(src):
                        raise ValueError("Shortcut staging location unavailable")
                    write_shortcut(src, item.application)
                    item.stamp = identity(src)
                if identity(src) != item.stamp:
                    raise ValueError("Changed since preview. Scan again.")
                if item.folder and project(src) and not item.project:
                    raise ValueError("Project detected. Scan again.")
                prepare(preview.root, dst.parent.relative_to(preview.root), True)
                signature = fingerprint(src)
                self.db.execute("UPDATE moves SET state='Moving',signature=? WHERE id=?", (signature, row["id"]))
                if identity(src) != item.stamp:
                    raise ValueError("Changed before move")
                # On Windows rename fails if the target exists, even after a preview race.
                os.rename(src, dst)
            except (ValueError, FileExistsError, FileNotFoundError) as exc:
                self.update(row["id"], "Skipped", str(exc))
            except OSError as exc:
                self.update(row["id"], "Failed", str(exc))
            else:
                self.update(row["id"], "Moved")
        return batch

    def undo(self, batch, progress=lambda _: None):
        info = self.db.execute("SELECT * FROM batches WHERE id=?", (batch,)).fetchone()
        root = Path(info["root"])
        rows = [r for r in reversed(self.entries(batch)) if r["state"] in ("Moved", "Undo blocked")]
        for n, row in enumerate(rows, 1):
            progress(f"Restoring {n} of {len(rows)}")
            src, dst = Path(row["src"]), Path(row["dst"])
            try:
                if check_root(root) != info["root_id"] or not valid_original(src, root):
                    raise ValueError("Original folder changed")
                prepare(root, dst.parent.relative_to(root))
                if os.path.lexists(src):
                    raise ValueError("Original name is occupied")
                if fingerprint(dst) != row["signature"]:
                    raise ValueError("Moved item changed")
                self.update(row["id"], "Restoring")
                os.rename(dst, src)
            except (ValueError, OSError) as exc:
                self.update(row["id"], "Undo blocked", str(exc))
            else:
                self.update(row["id"], "Restored")
        return batch

    def recover(self):
        rows = self.db.execute("""SELECT m.*,b.root,b.root_id FROM moves m JOIN batches b ON m.batch=b.id
                                  WHERE state IN ('Queued','Moving','Restoring','Review')""").fetchall()
        for row in rows:
            if row["state"] == "Queued":
                self.update(row["id"], "Skipped", "Interrupted before move")
                continue
            src, dst, root = Path(row["src"]), Path(row["dst"]), Path(row["root"])
            state = "Review"
            try:
                if check_root(root) == row["root_id"] and valid_original(src, root):
                    prepare(root, dst.parent.relative_to(root))
                    if dst.exists() and fingerprint(dst) == row["signature"]:
                        state = "Moved"
                    elif src.exists() and fingerprint(src) == row["signature"]:
                        state = "Skipped" if row["state"] == "Moving" else "Restored"
            except (ValueError, OSError):
                pass
            self.update(row["id"], state, "Interrupted operation. Check both locations." if state == "Review"
                        else "Recovered after interruption")
        return len(rows)
