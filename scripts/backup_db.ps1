# PostgreSQL Backup Script (PowerShell)
# Usage:
#   .\scripts\backup_db.ps1
#   .\scripts\backup_db.ps1 -PlainSql
#
# Restore (custom format):
#   Get-Content -Raw -Encoding Byte .\backups\FILE.dump | docker compose exec -T db pg_restore -U qr_app -d qr_hak_takip --clean --if-exists
#   (or in Git Bash / Linux: docker compose exec -T db pg_restore -U qr_app -d qr_hak_takip --clean --if-exists < backups/FILE.dump)

param(
    [switch]$PlainSql,
    [string]$EnvFile = ".env",
    [string]$BackupDir = "backups"
)

$ErrorActionPreference = "Stop"

# Read POSTGRES_DB and POSTGRES_USER from .env without printing secrets
$dbName = "qr_hak_takip"
$dbUser = "qr_app"

if (Test-Path $EnvFile) {
    Get-Content $EnvFile | ForEach-Object {
        if ($_ -match '^\s*POSTGRES_DB\s*=\s*(.+?)\s*$') { $dbName = $Matches[1].Trim('"').Trim("'") }
        if ($_ -match '^\s*POSTGRES_USER\s*=\s*(.+?)\s*$') { $dbUser = $Matches[1].Trim('"').Trim("'") }
    }
}

if (-not (Test-Path $BackupDir)) {
    New-Item -ItemType Directory -Path $BackupDir | Out-Null
}

$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"

if ($PlainSql) {
    $outFile = Join-Path $BackupDir "${dbName}_${timestamp}.sql"
    Write-Host "Creating plain SQL backup: $outFile"
    docker compose exec -T db pg_dump -U $dbUser -d $dbName --no-owner --no-privileges | Out-File -FilePath $outFile -Encoding utf8
} else {
    $outFile = Join-Path $BackupDir "${dbName}_${timestamp}.dump"
    Write-Host "Creating compressed custom-format backup: $outFile"
    $cmd = "docker compose exec -T db pg_dump -U $dbUser -d $dbName --format=custom --compress=9 > `"$outFile`""
    cmd /c $cmd
}

if ($LASTEXITCODE -ne 0) {
    throw "pg_dump failed with exit code $LASTEXITCODE"
}

$size = (Get-Item $outFile).Length
Write-Host "Backup completed successfully ($size bytes): $outFile"
