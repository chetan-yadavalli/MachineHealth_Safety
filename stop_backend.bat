@echo off
setlocal
call "%~dp0config.bat"
powershell -NoProfile -Command "$listeners = Get-NetTCPConnection -LocalPort %PORT% -State Listen -ErrorAction SilentlyContinue; if (-not $listeners) { Write-Output 'No server is listening on port %PORT%.'; exit 0 }; foreach ($listener in $listeners) { $process = Get-CimInstance Win32_Process -Filter ('ProcessId = ' + $listener.OwningProcess); if ($process.CommandLine -match 'uvicorn backend\.main:app') { Stop-Process -Id $listener.OwningProcess -Force; Write-Output 'Backend stopped.' } else { Write-Output ('Port %PORT% is used by another process (PID ' + $listener.OwningProcess + '); leaving it running.'); exit 1 } }"
endlocal