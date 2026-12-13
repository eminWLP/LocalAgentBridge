<#
.SYNOPSIS
    Package LocalAgentBridge as a standalone Windows desktop application (--onedir, ADR-008 LGPLv3).
.EXAMPLE
    .\scripts\build_windows_app.ps1 -CreateDesktopShortcut
#>
param(
    [switch]$CreateDesktopShortcut
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    throw ".venv not found. Create it with Python 3.12 and install '.[desktop]' first."
}

& $VenvPython -m pip show pyinstaller *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installing PyInstaller into .venv..."
    uv pip install pyinstaller --python $VenvPython
}

Write-Host "Building standalone Windows --onedir bundle (preserving LGPLv3 replaceable Qt DLLs)..."
& $VenvPython -m PyInstaller `
    --noconfirm `
    --clean `
    --onedir `
    --windowed `
    --name "LocalAgentBridge" `
    --paths (Join-Path $RepoRoot "src") `
    (Join-Path $RepoRoot "scripts\run_desktop.py")

$BundleDir = Join-Path $RepoRoot "dist\LocalAgentBridge"
Copy-Item (Join-Path $RepoRoot "LICENSE") -Destination $BundleDir -Force
Copy-Item (Join-Path $RepoRoot "THIRD_PARTY_NOTICES.md") -Destination $BundleDir -Force

$ExePath = Join-Path $BundleDir "LocalAgentBridge.exe"
Write-Host "Build complete: $ExePath"

if ($CreateDesktopShortcut) {
    $Desktop = [Environment]::GetFolderPath("Desktop")
    $ShortcutPath = Join-Path $Desktop "LocalAgentBridge.lnk"
    $WshShell = New-Object -ComObject WScript.Shell
    $Shortcut = $WshShell.CreateShortcut($ShortcutPath)
    $Shortcut.TargetPath = $ExePath
    $Shortcut.WorkingDirectory = $BundleDir
    $Shortcut.Description = "LocalAgentBridge — Local-first AI & Obsidian Bridge"
    $Shortcut.Save()
    Write-Host "Desktop shortcut created: $ShortcutPath"
}
