$ErrorActionPreference = 'SilentlyContinue'
[Microsoft.Win32.Registry]::CurrentUser.DeleteSubKeyTree('Software\Classes\*\shell\imprint', $false)
$dir = Join-Path $env:LOCALAPPDATA 'imprint'
Remove-Item -Recurse -Force $dir
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if ($userPath) {
    $kept = ($userPath -split ';') | Where-Object { $_ -and $_ -ne $dir }
    [Environment]::SetEnvironmentVariable('Path', ($kept -join ';'), 'User')
}
Write-Host 'Removed.'
