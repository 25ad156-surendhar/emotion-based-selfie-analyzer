# ==============================================================================
# Emotion-Based Selfie Analyzer — One-Click MySQL 8.0 Root Password Reset
# Run via `fix_mysql.bat` (auto-requests Administrator permission).
# ==============================================================================

$ErrorActionPreference = "Stop"

$projectDir = Split-Path -Parent $PSScriptRoot
$envFile    = Join-Path $projectDir ".env"
$venvPython = Join-Path $projectDir ".venv\Scripts\python.exe"
$mysqldExe  = "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe"
$initFile   = Join-Path $env:TEMP "mysql_root_reset_init.sql"
$logFile    = Join-Path $env:TEMP "mysql_root_reset.log"

Write-Host ""
Write-Host "==============================================================" -ForegroundColor Cyan
Write-Host "  Emotion-Based Selfie Analyzer — MySQL 8.0 Password Fix" -ForegroundColor Cyan
Write-Host "==============================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Confirm Administrator privileges
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator
)
if (-not $isAdmin) {
    Write-Host "ERROR: Please run fix_mysql.bat (right-click -> Run as administrator)." -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}

# 2. Detect my.ini path from MySQL80 service definition
$myIni = "C:\ProgramData\MySQL\MySQL Server 8.0\my.ini"
try {
    $svc = Get-CimInstance Win32_Service -Filter "Name='MySQL80'" -ErrorAction Stop
    if ($svc.PathName -match '--defaults-file="([^"]+)"') {
        $myIni = $Matches[1]
    } elseif ($svc.PathName -match '--defaults-file=([^\s]+)') {
        $myIni = $Matches[1]
    }
} catch {
    # Keep default my.ini path
}

if (-not (Test-Path $mysqldExe)) {
    Write-Host "ERROR: Could not find mysqld.exe at: $mysqldExe" -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}
if (-not (Test-Path $myIni)) {
    Write-Host "ERROR: Could not find MySQL config file (my.ini) at: $myIni" -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}

# 3. Prompt user for a new MySQL root password
do {
    $pw = Read-Host "Enter a NEW password for MySQL 'root' (avoid quotes/backslashes)"
    $valid = $true
    if ([string]::IsNullOrWhiteSpace($pw)) {
        Write-Host "Password cannot be empty. Try again." -ForegroundColor Yellow
        $valid = $false
    } elseif ($pw -match "['""\\]") {
        Write-Host "For simplicity, avoid quotes (' or `") or backslashes (\). Try again." -ForegroundColor Yellow
        $valid = $false
    }
} until ($valid)

$proc = $null
try {
    Write-Host ""
    Write-Host "[1/5] Stopping MySQL80 service..." -ForegroundColor Gray
    Stop-Service -Name "MySQL80" -Force -ErrorAction Stop
    Start-Sleep -Seconds 2

    # Build temporary SQL init script
    $sql = @(
        "ALTER USER 'root'@'localhost' IDENTIFIED BY '$pw';"
        "FLUSH PRIVILEGES;"
    ) -join "`r`n"
    [System.IO.File]::WriteAllText($initFile, $sql, [System.Text.Encoding]::ASCII)

    Write-Host "[2/5] Applying new password to MySQL 8.0..." -ForegroundColor Gray
    $argsList = @(
        "--defaults-file=`"$myIni`"",
        "--init-file=`"$initFile`"",
        "--log-error=`"$logFile`""
    )
    $proc = Start-Process -FilePath $mysqldExe -ArgumentList $argsList -PassThru -WindowStyle Hidden

    # Wait up to 20s for mysqld init to complete
    Start-Sleep -Seconds 10

    Write-Host "[3/5] Stopping temporary MySQL process..." -ForegroundColor Gray
    if ($proc -and -not $proc.HasExited) {
        Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 2
    }
    # Ensure no lingering temporary mysqld process holds the port
    Get-Process -Name "mysqld" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 1
} catch {
    Write-Host "ERROR while resetting password: $($_.Exception.Message)" -ForegroundColor Red
    if (Test-Path $logFile) {
        Write-Host "MySQL log tail:" -ForegroundColor Yellow
        Get-Content $logFile -Tail 15
    }
} finally {
    # Always delete the temporary SQL file containing the password
    if (Test-Path $initFile) { Remove-Item $initFile -Force -ErrorAction SilentlyContinue }
    if (Test-Path $logFile)  { Remove-Item $logFile -Force -ErrorAction SilentlyContinue }
}

Write-Host "[4/5] Starting MySQL80 service..." -ForegroundColor Gray
Start-Service -Name "MySQL80" -ErrorAction Stop
(Get-Service -Name "MySQL80").WaitForStatus("Running", [TimeSpan]::FromSeconds(20))

# Update .env (UTF-8 without BOM)
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $projectDir ".env.example") $envFile
}
$lines = Get-Content $envFile
$updated = $false
$newLines = foreach ($line in $lines) {
    if ($line -match "^DB_PASSWORD=") {
        $updated = $true
        "DB_PASSWORD=$pw"
    } else {
        $line
    }
}
if (-not $updated) {
    $newLines += "DB_PASSWORD=$pw"
}
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllLines($envFile, $newLines, $utf8NoBom)

Write-Host "[5/5] Creating database and tables (database.init_db)..." -ForegroundColor Gray
Push-Location $projectDir
try {
    & $venvPython -m database.init_db
    $exitCode = $LASTEXITCODE
} finally {
    Pop-Location
}

Write-Host ""
if ($exitCode -eq 0) {
    Write-Host "==============================================================" -ForegroundColor Green
    Write-Host "  SUCCESS! MySQL is fixed, .env is updated, and DB is ready!" -ForegroundColor Green
    Write-Host "  Now restart Flask:  .\.venv\Scripts\python.exe app.py" -ForegroundColor Green
    Write-Host "  And open:           http://127.0.0.1:5000/register" -ForegroundColor Green
    Write-Host "==============================================================" -ForegroundColor Green
} else {
    Write-Host "==============================================================" -ForegroundColor Red
    Write-Host "  Database initialization returned exit code $exitCode." -ForegroundColor Red
    Write-Host "  Please share the error line printed above." -ForegroundColor Red
    Write-Host "==============================================================" -ForegroundColor Red
}

Write-Host ""
Read-Host "Press Enter to close this window"
