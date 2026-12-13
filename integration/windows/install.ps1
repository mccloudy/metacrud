# Copyright 2026 John A. McCloud
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# Install metacrud for the current user on Windows: the command, and a
# right-click "Show metadata" entry for every file type.  No admin rights needed.
#   powershell -ExecutionPolicy Bypass -File install.ps1 [-AddToPath]
# On Windows 11 the entry appears under "Show more options".
param([switch]$AddToPath)
$ErrorActionPreference = 'Stop'

$pyz = Join-Path $PSScriptRoot '..\..\dist\metacrud.pyz'
if (-not (Test-Path $pyz)) { throw 'dist\metacrud.pyz not found; run: python build.py' }

# Find Python: prefer a real install, fall back to the py launcher.
$python  = (Get-Command python.exe  -ErrorAction SilentlyContinue | Where-Object { $_.Source -notlike '*WindowsApps*' } | Select-Object -First 1).Source
$pythonw = (Get-Command pythonw.exe -ErrorAction SilentlyContinue | Where-Object { $_.Source -notlike '*WindowsApps*' } | Select-Object -First 1).Source
if (-not $python) {
    $py = (Get-Command py.exe -ErrorAction SilentlyContinue).Source
    if (-not $py) { throw 'Python 3 was not found. Install it from python.org, then run this again.' }
    $python  = (& $py -3 -c 'import sys; print(sys.executable)').Trim()
    $pythonw = Join-Path (Split-Path $python) 'pythonw.exe'
}
if (-not $pythonw -or -not (Test-Path $pythonw)) { $pythonw = $python }

# Remove an installation made under one of the tool's former names, to avoid
# two menu entries.
foreach ($old in 'imprint', 'filemeta') {
    try { [Microsoft.Win32.Registry]::CurrentUser.DeleteSubKeyTree("Software\Classes\*\shell\$old", $false) } catch {}
    $oldDir = Join-Path $env:LOCALAPPDATA $old
    if (Test-Path $oldDir) {
        Remove-Item -Recurse -Force $oldDir -ErrorAction SilentlyContinue
        $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
        if ($userPath) {
            $kept = ($userPath -split ';') | Where-Object { $_ -and $_ -ne $oldDir }
            [Environment]::SetEnvironmentVariable('Path', ($kept -join ';'), 'User')
        }
    }
}

$dir = Join-Path $env:LOCALAPPDATA 'metacrud'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
Copy-Item $pyz (Join-Path $dir 'metacrud.pyz') -Force
$target = Join-Path $dir 'metacrud.pyz'

# Command-line wrappers: the command, and its short name
foreach ($name in 'metacrud', 'mcrud') {
    Set-Content -Path (Join-Path $dir "$name.cmd") -Encoding ASCII -Value "@echo off`r`n`"$python`" `"$target`" %*"
}

# The example set: a commented metacrud.conf, a template and a vocabulary to
# read and copy from.  It is not in use where it lies.  A copy already there
# is left alone, in case it has been edited.
$examples = Join-Path $env:APPDATA 'metacrud\examples'
if (-not (Test-Path $examples)) { & $python $target config --example $examples }

# Right-click entry for all files (per-user registry; '*' needs the .NET API, not a provider path)
$root = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey('Software\Classes\*\shell\metacrud')
$root.SetValue('', 'Show metadata')
$root.SetValue('Icon', 'shell32.dll,-16770')
$cmd = $root.CreateSubKey('command')
$cmd.SetValue('', "`"$pythonw`" `"$target`" gui `"%1`"")
$cmd.Close(); $root.Close()

if ($AddToPath) {
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if (($userPath -split ';') -notcontains $dir) {
        [Environment]::SetEnvironmentVariable('Path', ($userPath.TrimEnd(';') + ';' + $dir), 'User')
        Write-Host "Added $dir to your PATH (open a new terminal to use it)."
    }
}
Write-Host "metacrud installed in $dir"
