$ProjectDir = "C:\Users\jagar\OneDrive\Escritorio\trading_database"
$Python = "$ProjectDir\.venv\Scripts\python.exe"
$LogDir = "$ProjectDir\logs"
$LogFile = "$LogDir\daily_update_$(Get-Date -Format 'yyyyMMdd').log"

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

Set-Location $ProjectDir

& $Python -m src.daily_update *>> $LogFile

exit $LASTEXITCODE