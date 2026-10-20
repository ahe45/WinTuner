param([string]$OutputDirectory = "artifacts\dist")
$ErrorActionPreference = "Stop"

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Dist = [IO.Path]::GetFullPath((Join-Path $Root $OutputDirectory))
$outputPrefix = $Root.TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar
if (-not $Dist.StartsWith($outputPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Build output must be inside the project root."
}
if ((Split-Path -Parent $Dist) -ne (Join-Path $Root "artifacts") -or
    (Split-Path -Leaf $Dist) -notmatch '^(dist|release)([-_][a-zA-Z0-9_-]+)?$') {
    throw "Use an artifacts/dist or artifacts/release output folder (an optional suffix is allowed)."
}
$Work = Join-Path $Root "artifacts\build"

function Remove-TreeInsideRoot([string]$PathToRemove) {
    if (-not (Test-Path -LiteralPath $PathToRemove)) {
        return
    }

    $resolved = (Resolve-Path -LiteralPath $PathToRemove).Path
    $rootPrefix = $Root.TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar
    if (-not $resolved.StartsWith($rootPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing to remove path outside project root: $resolved"
    }

    Remove-Item -LiteralPath $resolved -Recurse -Force
}

function Copy-FolderToDist([string]$FolderName) {
    $source = Join-Path $Root $FolderName
    $target = Join-Path $Dist $FolderName

    New-Item -ItemType Directory -Force -Path $target | Out-Null
    if (-not (Test-Path -LiteralPath $source)) {
        return
    }

    robocopy $source $target /MIR /R:1 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) {
        throw "Failed to stage $FolderName into artifacts\dist"
    }
}

$pythonCandidates = @(
    (Join-Path $Root ".venv\Scripts\python.exe"),
    "python",
    "py"
)

$python = $pythonCandidates | Where-Object {
    if ($_ -eq "python" -or $_ -eq "py") {
        $null -ne (Get-Command $_ -ErrorAction SilentlyContinue)
    } else {
        Test-Path -LiteralPath $_
    }
} | Select-Object -First 1

if (-not $python) {
    throw "Python executable not found. Install dependencies or create .venv first."
}

Remove-TreeInsideRoot $Dist
Remove-TreeInsideRoot $Work
New-Item -ItemType Directory -Force -Path $Dist | Out-Null

Push-Location $Root
$previousDist = $env:WINTUNER_DIST_DIR
try {
    $env:WINTUNER_DIST_DIR = $Dist
    & $python -m PyInstaller --clean --noconfirm main.spec
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller build failed with exit code $LASTEXITCODE"
    }
    & $python (Join-Path $Root "scripts\verify_frozen_startup.py") (Join-Path $Dist "WinTuner.exe")
    if ($LASTEXITCODE -ne 0) {
        throw "Packaged executable startup check failed. Build is not ready for release."
    }
} finally {
    $env:WINTUNER_DIST_DIR = $previousDist
    Pop-Location
}

Copy-FolderToDist "copy1"
Copy-FolderToDist "copy2"
Copy-FolderToDist "data"
Remove-TreeInsideRoot $Work
Remove-TreeInsideRoot (Join-Path $Root "build")
Remove-TreeInsideRoot (Join-Path $Root "dist")

Write-Host "Build output:"
Write-Host "  $Dist\WinTuner.exe"
Write-Host "  $Dist\copy1"
Write-Host "  $Dist\copy2"
Write-Host "  $Dist\data"

exit 0
