$ErrorActionPreference = "Stop"

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Dist = Join-Path $Root "artifacts\dist"
$Work = Join-Path $Root "artifacts\build"

function Remove-TreeInsideRoot([string]$PathToRemove) {
    if (-not (Test-Path -LiteralPath $PathToRemove)) {
        return
    }

    $resolved = (Resolve-Path -LiteralPath $PathToRemove).Path
    if (-not $resolved.StartsWith($Root, [System.StringComparison]::OrdinalIgnoreCase)) {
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
try {
    & $python -m PyInstaller --clean --noconfirm main.spec
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller build failed with exit code $LASTEXITCODE"
    }
} finally {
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
