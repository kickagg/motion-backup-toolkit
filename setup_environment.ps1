$ErrorActionPreference = "Stop"

function Write-Title($msg) {
    Write-Host ""
    Write-Host ("=" * 55) -ForegroundColor Cyan
    Write-Host "  $msg" -ForegroundColor Cyan
    Write-Host ("=" * 55) -ForegroundColor Cyan
}

function Write-Step($msg) {
    Write-Host ""
    Write-Host "> $msg" -ForegroundColor Yellow
}

function Write-OK($msg) {
    Write-Host "  [OK] $msg" -ForegroundColor Green
}

function Write-Warn($msg) {
    Write-Host "  [!!] $msg" -ForegroundColor Magenta
}

function Write-Err($msg) {
    Write-Host "  [XX] $msg" -ForegroundColor Red
}

Write-Title "MOTION DESIGN BACKUP TOOLKIT - Environment Setup"

# --- WINGET ---
Write-Step "Checking winget..."
$winget = Get-Command winget -ErrorAction SilentlyContinue
if (-not $winget) {
    Write-Warn "winget not found."
    Write-Host "  Install App Installer from the Microsoft Store:" -ForegroundColor Gray
    Write-Host "  https://apps.microsoft.com/detail/9NBLGGH4NNS1" -ForegroundColor Cyan
    exit 1
} else {
    $wingetVersion = (winget --version) 2>&1
    Write-OK "winget found: $wingetVersion"
}

# --- PYTHON ---
Write-Step "Checking Python..."
$pythonOk = $false
$python = Get-Command python -ErrorAction SilentlyContinue

if ($python) {
    $pyVersion = (python --version 2>&1).ToString().Trim()
    if ($pyVersion -match "Python (\d+)\.(\d+)") {
        $major = [int]$Matches[1]
        $minor = [int]$Matches[2]
        if ($major -ge 3 -and $minor -ge 8) {
            Write-OK "Python OK: $pyVersion"
            $pythonOk = $true
        } else {
            Write-Warn "Python version too old: $pyVersion (minimum 3.8)"
        }
    }
} else {
    Write-Warn "Python not found."
}

if (-not $pythonOk) {
    Write-Host "  Installing Python 3.12 via winget..." -ForegroundColor Yellow
    try {
        winget install Python.Python.3.12 --silent --accept-source-agreements --accept-package-agreements
        $env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")
        $pyVersion = (python --version 2>&1).ToString().Trim()
        Write-OK "Python installed: $pyVersion"
    } catch {
        Write-Err "Failed to install Python automatically."
        Write-Host "  Download manually at: https://python.org/downloads" -ForegroundColor Cyan
        Write-Host "  IMPORTANT: check 'Add Python to PATH' during installation!" -ForegroundColor Cyan
    }
}

# --- PIP ---
Write-Step "Updating pip..."
try {
    python -m pip install --upgrade pip --quiet
    $pipVersion = (python -m pip --version 2>&1).ToString().Trim()
    Write-OK "pip OK: $pipVersion"
} catch {
    Write-Warn "Could not update pip."
}

# --- LIBRARIES ---
Write-Step "Installing Python libraries..."
$libs = @("tqdm", "rich", "send2trash", "pillow", "mutagen")

foreach ($lib in $libs) {
    try {
        $check = python -m pip show $lib 2>&1
        if ($check -match "Name:") {
            Write-OK "$lib already installed"
        } else {
            python -m pip install $lib --quiet
            Write-OK "$lib installed"
        }
    } catch {
        Write-Warn "Failed to install $lib"
    }
}

# --- WORK FOLDER ---
Write-Step "Creating work folder C:\BackupScan..."
$scanDir = "C:\BackupScan"
if (-not (Test-Path $scanDir)) {
    New-Item -ItemType Directory -Path $scanDir | Out-Null
    Write-OK "Folder created: $scanDir"
} else {
    Write-OK "Folder already exists: $scanDir"
}

# --- DISK SPACE ---
Write-Step "Checking disk space..."
$disk = Get-PSDrive C
$freeGB = [math]::Round($disk.Free / 1GB, 1)
$usedGB = [math]::Round($disk.Used / 1GB, 1)
if ($freeGB -lt 10) {
    Write-Warn "Low free space on C: ($freeGB GB). Consider using another drive as destination."
} else {
    Write-OK "C: - $freeGB GB free / $usedGB GB used"
}

# --- FINAL TEST ---
Write-Step "Testing Python environment..."
$testScript = "import os, sys, json, hashlib, shutil, re, time; from pathlib import Path; from collections import defaultdict; from datetime import datetime; print('OK - all required modules are available')"
$result = python -c $testScript 2>&1
if ($result -match "OK") {
    Write-OK $result
} else {
    Write-Err "Test failed: $result"
}

# --- SUMMARY ---
Write-Title "SETUP COMPLETE"
Write-Host ""
Write-Host "  Environment ready! Next steps:" -ForegroundColor White
Write-Host ""
Write-Host "  IMPORTANT: install libraries manually one by one:" -ForegroundColor Yellow
Write-Host "  python -m pip install tqdm" -ForegroundColor Gray
Write-Host "  python -m pip install rich" -ForegroundColor Gray
Write-Host "  python -m pip install send2trash" -ForegroundColor Gray
Write-Host "  python -m pip install pillow" -ForegroundColor Gray
Write-Host "  python -m pip install mutagen" -ForegroundColor Gray
Write-Host ""
Write-Host "  Then run the scripts in order:" -ForegroundColor White
Write-Host "  1. Edit 1_scan_duplicates.py with your drives" -ForegroundColor Cyan
Write-Host "  2. python 1_scan_duplicates.py" -ForegroundColor Gray
Write-Host "  3. python 2_consolidate_projects.py" -ForegroundColor Gray
Write-Host "  4. python 3_generate_report.py" -ForegroundColor Gray
Write-Host "  5. python 4_delete_duplicates.py" -ForegroundColor Gray
Write-Host ""
Write-Host "  Work folder: C:\BackupScan\" -ForegroundColor Yellow
Write-Host ""
