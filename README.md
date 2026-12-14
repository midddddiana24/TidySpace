# TidySpace for Windows 11

TidySpace helps you sort Downloads, group Desktop folders and organize app shortcuts on Windows 11. Review each proposed move, check for identical files and undo a cleanup from History.

![TidySpace showing file categories in a sample Downloads folder](docs/overview.png)

## Run from source

Use Python 3.14 x64 on Windows 11. From the repository folder in PowerShell, run

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

The repository contains source code. To build a standalone executable and a Desktop shortcut, run `.\build.ps1 -Shortcut`. After building, double-click `dist\TidySpace.exe` or open **TidySpace** on the Desktop. The app runs locally and needs no account or administrator access.

| Review moves before confirming | Organize app shortcuts |
| --- | --- |
| ![File destinations in the organizer](docs/preview.png) | ![Installed apps in dark mode](docs/apps.png) |

Screenshots use sample files and a selection of Windows apps.

## Organize apps

Select **Apps** on the left. The list comes from Windows Applications and includes desktop programs, packaged apps and Start menu utilities. It can include more than one entry for the same program and excludes software that has no Windows Applications entry. Use refresh after installing software.

- **Already on your Desktop?** Click **Group Desktop shortcuts**. Check the personal shortcuts you want to move, click **Group into…**, enter a name such as School, then choose **Review moves**. You can also select **Desktop** or **Local Desktop**, then switch the dropdown from **Folders** to **Shortcuts**.
- **Need a new shortcut?** Check the apps you want and click **Create shortcuts…**. Choose a folder name, review the full list and confirm. Only visible checked entries are included. Existing shortcuts are kept. If a name is already taken, choose another folder or deselect that app.
- **Changed your mind?** Open **History**. **Undo moves** restores existing shortcuts. **Undo shortcuts** moves new, unchanged shortcuts into TidySpace's local storage. Empty folders remain.

TidySpace leaves installed program files, shared Desktop icons, its own launcher and the Start menu alone. The shortcut list covers personal Windows .lnk files. Internet links are excluded. OneDrive can sync Desktop changes to other devices, where a shortcut may require the same app to be installed. New shortcut staging and Undo use the same drive as local app data.

## First cleanup

For desktop folders, click **Desktop** in the sidebar to open the current Windows Desktop. **Local Desktop** appears when a separate Desktop folder exists in your Windows profile. For example, Windows may show a Desktop backed by OneDrive while older projects remain on the local Desktop. The two locations stay separate. Use **Downloads** to switch back.

Check only the folders you want to group. Select **Group into…**, enter a destination such as **School**, then check the proposed paths. Select **Review moves** and confirm to move the checked folders intact. If you skip **Group into…**, folders go inside **Folders** by default. To edit a single path, double-click its row. OneDrive may sync changes to other devices. Desktop files and folders start unchecked. Shortcuts and unavailable items are excluded. **History** provides Undo.

1. Check the folder shown on **Overview**. The first launch uses your Windows Downloads folder. Later launches use the most recently scanned location.
2. Select **Preview organization** or click a category. For a small first run, try **Photos** and search for one file.
3. Review the checkboxes and proposed destinations. Search by part of a name or an extension such as `.pdf`. Filters also narrow the set of files that can move. Only visible checked rows are included. **Clear** and **Select visible** affect the current view.
4. To change one destination, double-click its row or select **Edit destination**. Enter a folder relative to the current location, such as `School\Reports`. The current file name is retained unless a numbered suffix is needed.
5. Select **Review moves**. Check both columns and click **Move** to confirm or **Cancel** to leave everything in place. Refreshing the folder resets the preview.
6. Review the results in **History**. Select any row for details. Use the batch menu to find earlier cleanups.

**Review folders** opens a separate list. Each selected folder moves intact into `Folders` by default, including nested contents. Existing folders start unchecked. TidySpace looks for project indicators such as Git and package manifests and asks for extra confirmation. Some projects may have no recognizable indicators. Moving a project, installed program, saved web page or its supporting folder may break paths. Leave related files together.

## Destinations and exclusions

Loose files go into Documents (Word, PDF, Excel, PowerPoint, Project Plans, Text), Photos, Videos, Audio, Installers, Archives, Code or Others within the selected folder. Categories are based on extensions. An EXE may also be a portable app. Unknown types start unchecked. The storage bar, sizes and duplicate check cover eligible top-level files only. KB, MB and GB use powers of 1024.

Use **Choose folder** for another regular local folder. **Settings** remembers selected folders and lets you change dark mode or transitions. **Forget** removes a saved shortcut. No file is deleted.

- Protected items, linked folders, offline placeholders, common partial downloads and standard destination folders are excluded from the top-level list. Personal Desktop shortcuts have their own view. See **Excluded items** for details. A linked OneDrive location may be unavailable. Use an ordinary local folder.
- Custom destinations are ordinary folders. On a later scan they can appear in the folder list, unchecked.
- Only the selected folder is sorted. No scheduled cleanup or automatic deletion runs.
- **Duplicates** compares same-size files using SHA-256 and a second byte comparison. The report is read-only. Refresh after changing files externally.

## Undo and recovery

Select **History**, pick a cleanup and select **Undo moves**. Undo applies to the entire batch. TidySpace skips items if the original name is occupied, the item is missing, or its identity or metadata changed. Folder checks include nested item names and metadata without following links. Changes preserving all checked metadata may go undetected. Undo leaves empty category folders in place.

If **Undo blocked** appears, select the row to see why. If a name is occupied, keep both copies safe and choose a different name for the new file in Explorer before retrying. For a modified item, check the original and destination manually. Undo is a move history, not a backup of file contents.

Close files in use and refresh before retrying skipped or failed moves. After an interruption, reopen TidySpace and review **History**. The app checks recorded locations without replaying moves. **Review** means the result could not be verified. Inspect both paths before taking action.

Settings, original paths, destinations and operation results stay in `%LOCALAPPDATA%\TidySpace\history.sqlite`. Keep this database to retain Undo across restarts. Keep the executable in place for the desktop shortcut.

## Build and test

Use Windows 11 with Python 3.14 x64. In PowerShell from this folder, run `.\build.ps1 -Shortcut` to create the virtual environment, install build dependencies, run the file tests, package the executable and create a desktop shortcut. Omit `-Shortcut` to package only. Close the app before rebuilding. The local build is unsigned.

Run `.\.venv\Scripts\python.exe check_ui.py` for the GUI checks. This uses disposable sample files and a separate database and writes screen captures in `checks`. Run `.\.venv\Scripts\python.exe -m unittest -v` for file operation tests. Start the editable version with `.\.venv\Scripts\python.exe app.py`.
