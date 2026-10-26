# Makes Rose start (hidden) every time you log in to Windows.
$startup = [Environment]::GetFolderPath("Startup")
$lnk = Join-Path $startup "Rose.lnk"
$sh = New-Object -ComObject WScript.Shell
$s = $sh.CreateShortcut($lnk)
$s.TargetPath = "powershell.exe"
$s.Arguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSScriptRoot\start_rose.ps1`""
$s.WorkingDirectory = $PSScriptRoot
$s.Save()
Write-Host "Autostart installed: $lnk"
