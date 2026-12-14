"""Enumerate Windows Applications and build shell shortcuts without running the targets."""
from dataclasses import dataclass
from pathlib import Path
from contextlib import contextmanager
import os
import re

import pythoncom
from win32com.shell import shell, shellcon
import win32gui


@contextmanager
def apartment():
    pythoncom.CoInitialize()
    try:
        yield
    finally:
        pythoncom.CoUninitialize()


@dataclass(frozen=True)
class Application:
    name: str
    pidl: tuple
    kind: str


def applications(progress=lambda _: None):
    with apartment():
        root = shell.SHParseDisplayName("shell:AppsFolder", 0)[0]
        folder = shell.SHGetDesktopFolder().BindToObject(root, None, shell.IID_IShellFolder)
        entries = []
        for child in folder.EnumObjects(0, shellcon.SHCONTF_FOLDERS | shellcon.SHCONTF_NONFOLDERS):
            try:
                name = folder.GetDisplayNameOf(child, shellcon.SHGDN_NORMAL)
                app_id = folder.GetDisplayNameOf(child, shellcon.SHGDN_FORPARSING | shellcon.SHGDN_INFOLDER)
            except pythoncom.com_error:
                continue
            if name:
                entries.append(Application(name, tuple(root + child),
                                           "Packaged" if "!" in app_id else "Desktop"))
        return sorted(entries, key=lambda app: app.name.casefold())


def app_image(app):
    from PySide6.QtGui import QImage
    flags = shellcon.SHGFI_PIDL | shellcon.SHGFI_ICON | shellcon.SHGFI_SMALLICON
    _, (handle, *_) = shell.SHGetFileInfo(list(app.pidl), 0, flags)
    if handle:
        try:
            return QImage.fromHICON(handle)
        finally:
            win32gui.DestroyIcon(handle)


def shortcut_name(name):
    cleaned = re.sub(r'[\x00-\x1f<>:"/\\|?*]', "_", name).strip(" .")[:130].rstrip(" .") or "App"
    if os.path.isreserved(cleaned + ".lnk"):
        cleaned = "_" + cleaned
    return cleaned + ".lnk"


def write_shortcut(path: Path, app):
    """Save into a fresh, private staging directory. Publish with a no-replace rename."""
    with apartment():
        try:
            link = pythoncom.CoCreateInstance(shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER,
                                              shell.IID_IShellLink)
            link.SetIDList(list(app.pidl))
            link.SetDescription(app.name[:200])
            link.QueryInterface(pythoncom.IID_IPersistFile).Save(str(path), 0)
        except pythoncom.com_error as exc:
            raise OSError("Windows could not create this shortcut") from exc
