$ErrorActionPreference = "Continue"

$ProjectDir = "C:\trading_database"
$Python     = "$ProjectDir\.venv\Scripts\python.exe"
$LogDir     = "$ProjectDir\logs"
$LogFile    = "$LogDir\daily_update_$(Get-Date -Format 'yyyyMMdd').log"

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
Set-Location $ProjectDir

# Asegura salida UTF-8 en Python sin consola interactiva
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"

$StartStamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
"=== [$StartStamp] Inicio de daily_update ===" | Out-File -FilePath $LogFile -Append -Encoding utf8

& $Python -m src.daily_update 2>&1 | Out-File -FilePath $LogFile -Append -Encoding utf8
$ExitCode = $LASTEXITCODE

$EndStamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
"=== [$EndStamp] Fin (exit code: $ExitCode) ===" | Out-File -FilePath $LogFile -Append -Encoding utf8

# Elimina logs con más de 30 días
Get-ChildItem -Path $LogDir -Filter "daily_update_*.log" |
    Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-30) } |
    Remove-Item -Force -ErrorAction SilentlyContinue

exit $ExitCode