# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

[CmdletBinding()]
param(
    [string]$Dist = '',
    [string]$PythonVersion = '3.12'
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot

if ([string]::IsNullOrWhiteSpace($Dist)) {
    $Dist = Join-Path -Path $repo -ChildPath 'desktop\dist-python'
} elseif (-not [System.IO.Path]::IsPathRooted($Dist)) {
    $Dist = Join-Path -Path (Get-Location).Path -ChildPath $Dist
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    [Console]::Error.WriteLine('Missing uv; install it before building the Python sidecar.')
    exit 2
}

New-Item -ItemType Directory -Force -Path $Dist | Out-Null
$env:UV_PYTHON_INSTALL_DIR = $Dist
& uv python install $PythonVersion
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$pyDir = Get-ChildItem -LiteralPath $Dist -Directory -Force |
    Where-Object { $_.Name -like "cpython-$PythonVersion.*" } |
    Select-Object -First 1
if ($null -eq $pyDir) {
    [Console]::Error.WriteLine("Standalone Python $PythonVersion not found under $Dist")
    exit 2
}

$runtime = Join-Path -Path $Dist -ChildPath 'runtime'
if (Test-Path -LiteralPath $runtime) {
    Remove-Item -LiteralPath $runtime -Recurse -Force
}
Move-Item -LiteralPath $pyDir.FullName -Destination $runtime

# Remove uv's absolute alias links, if any.
Get-ChildItem -LiteralPath $Dist -Force -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -like "cpython-$PythonVersion-*" } |
    ForEach-Object {
        if ($_.LinkType) {
            Remove-Item -LiteralPath $_.FullName -Force -ErrorAction SilentlyContinue
        } else {
            Remove-Item -LiteralPath $_.FullName -Recurse -Force -ErrorAction SilentlyContinue
        }
    }

$runtimePy = Join-Path -Path $runtime -ChildPath 'python.exe'
if (-not (Test-Path -LiteralPath $runtimePy -PathType Leaf)) {
    [Console]::Error.WriteLine("Standalone Python runtime not found at $runtimePy")
    exit 2
}

# This is a dedicated sidecar runtime, not a system Python.
Get-ChildItem -LiteralPath $runtime -Recurse -Force -File -Filter 'EXTERNALLY-MANAGED' -ErrorAction SilentlyContinue |
    Remove-Item -Force

& $runtimePy -m pip --version *> $null
if ($LASTEXITCODE -ne 0) {
    & $runtimePy -m ensurepip --default-pip
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

& uv pip install --python $runtimePy --break-system-packages $repo
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$scriptsDir = Join-Path -Path $runtime -ChildPath 'Scripts'
foreach ($scriptName in @('paperrader.exe', 'rader.exe')) {
    $scriptPath = Join-Path -Path $scriptsDir -ChildPath $scriptName
    if (Test-Path -LiteralPath $scriptPath) {
        Remove-Item -LiteralPath $scriptPath -Force
    }
}

$launcher = Join-Path -Path $Dist -ChildPath 'paperrader.cmd'
$launcherContent = "@echo off`r`n`"%~dp0runtime\python.exe`" -m paperrader.interface.bridge %*`r`n"
Set-Content -LiteralPath $launcher -Value $launcherContent -Encoding ASCII -NoNewline

Write-Host "Built $launcher (standalone CPython via uv/python-build-standalone)"
exit 0
