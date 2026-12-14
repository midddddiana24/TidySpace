param([switch]$Shortcut)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) {
    py -3.14 -m venv .venv
    if ($LASTEXITCODE) { throw 'Python 3.14 is required to build.' }
}
& $python -m pip install --disable-pip-version-check -r requirements.txt
if ($LASTEXITCODE) { throw 'Package installation failed.' }
& $python -m unittest -v
if ($LASTEXITCODE) { throw 'Tests failed.' }
& $python make_icon.py
if ($LASTEXITCODE) { throw 'Icon generation failed.' }
& $python -m PyInstaller --noconfirm --onefile --windowed --name TidySpace --icon TidySpace.ico --noupx app.py
if ($LASTEXITCODE) { throw 'Packaging failed.' }
$exe = (Resolve-Path -LiteralPath '.\dist\TidySpace.exe').Path
if ($Shortcut) {
    & '.\shortcut.ps1'
}
Write-Output $exe
