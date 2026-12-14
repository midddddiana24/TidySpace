$ErrorActionPreference = 'Stop'
$exe = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'dist\TidySpace.exe')).Path
$desktop = [Environment]::GetFolderPath("DesktopDirectory")
$path = Join-Path $desktop 'TidySpace.lnk'
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($path)
if ((Test-Path -LiteralPath $path) -and $link.TargetPath -ne $exe) { throw 'A different shortcut already uses this name.' }
$link.TargetPath = $exe
$link.WorkingDirectory = Split-Path -Parent $exe
$link.IconLocation = "$exe,0"
$link.Description = 'Review and organize local files'
$link.Save()
if ($shell.CreateShortcut($path).TargetPath -ne $exe) { throw 'Shortcut target mismatch.' }
Write-Output $path
