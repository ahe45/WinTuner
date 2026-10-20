param([ValidateSet('Inspect', 'Shortcut')][string]$Action)
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)

function Test-IronTarget([string]$Target) {
    if (-not $Target) { return $false }
    $Target = [Environment]::ExpandEnvironmentVariables($Target).Trim('"')
    $name = [IO.Path]::GetFileName($Target)
    if ($name -ieq 'iron.exe') { return $true }
    if ($name -ine 'chrome.exe') { return $false }
    $folder = [IO.Path]::GetFileName([IO.Path]::GetDirectoryName($Target))
    if ($folder -match '^SRWare Iron(?: \(64-Bit\))?$') { return $true }
    # Custom installation folders can also be identified by executable metadata.
    if (Test-Path -LiteralPath $Target -PathType Leaf) {
        $version = [Diagnostics.FileVersionInfo]::GetVersionInfo($Target)
        return ($version.ProductName -match '\b(?:SRWare )?Iron\b')
    }
    return $false
}

try {
    $payload = [Console]::In.ReadToEnd() | ConvertFrom-Json
    $runningIron = Get-Process -Name iron,chrome -ErrorAction SilentlyContinue | Where-Object {
        $_.ProcessName -ieq 'iron' -or (Test-IronTarget $_.Path)
    }
    if ($runningIron) {
        throw 'Iron is running. Close all Iron windows and background processes, then retry.'
    }
    $shell = New-Object -ComObject WScript.Shell
    try {
        if ($Action -eq 'Inspect') {
            $candidates = New-Object 'System.Collections.Generic.List[string]'
            # Prefer the exact 64-bit installation used by the supplied shortcut.
            $candidates.Add('C:\Program Files\SRWare Iron (64-Bit)\chrome.exe')
            foreach ($root in @($env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:LOCALAPPDATA)) {
                if (-not $root) { continue }
                foreach ($folder in @('SRWare Iron (64-Bit)', 'SRWare Iron', 'Programs\SRWare Iron (64-Bit)', 'Programs\SRWare Iron')) {
                    foreach ($executableName in @('chrome.exe', 'iron.exe')) {
                        $candidate = Join-Path $root "$folder\$executableName"
                        if (Test-IronTarget $candidate) { $candidates.Add($candidate) }
                    }
                }
            }
            foreach ($key in @('HKCU:\Software\Microsoft\Windows\CurrentVersion\App Paths\iron.exe',
                               'HKLM:\Software\Microsoft\Windows\CurrentVersion\App Paths\iron.exe',
                               'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\iron.exe')) {
                if (Test-Path -LiteralPath $key) {
                    $value = (Get-Item -LiteralPath $key).GetValue('')
                    if ($value) { $candidates.Add(([string]$value).Trim('"')) }
                }
            }
            $desktop = [string]$shell.SpecialFolders.Item('Desktop')
            $folders = @($desktop, [string]$shell.SpecialFolders.Item('AllUsersDesktop'),
                [Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('CommonPrograms'))
            foreach ($folder in $folders) {
                if (-not $folder -or -not (Test-Path -LiteralPath $folder)) { continue }
                foreach ($file in Get-ChildItem -LiteralPath $folder -Filter '*.lnk' -Recurse -ErrorAction SilentlyContinue) {
                    $link = $shell.CreateShortcut($file.FullName)
                    try {
                        $target = [Environment]::ExpandEnvironmentVariables([string]$link.TargetPath)
                        if (Test-IronTarget $target) { $candidates.Add($target) }
                    } finally { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($link) }
                }
            }
            $exe = $candidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
            if (-not $exe) { throw 'Iron installation not found. Install Iron or create a desktop shortcut to Iron first.' }
            if (-not $desktop) { throw 'Desktop folder could not be resolved.' }
            $result = @{ exe = [IO.Path]::GetFullPath($exe); desktop = $desktop;
                common_desktop = [string]$shell.SpecialFolders.Item('AllUsersDesktop') }
        } else {
            $exe = [string]$payload.exe
            if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'Iron executable is missing.' }
            $paths = @($payload.paths)
            if (-not $paths.Count) { throw 'No extension paths supplied.' }
            foreach ($path in $paths) {
                if ([string]$path -match '[,"\r\n]') { throw 'Extension path contains an unsupported character.' }
                if (-not (Test-Path -LiteralPath (Join-Path $path 'manifest.json') -PathType Leaf)) {
                    throw "Extension manifest is missing: $path"
                }
            }
            $desktop = [string]$payload.desktop
            if (-not (Test-Path -LiteralPath $desktop -PathType Container)) { throw 'Desktop folder is missing.' }
            $shortcutName = [string]$payload.shortcut_name
            if (-not $shortcutName -or [IO.Path]::GetFileName($shortcutName) -ne $shortcutName) {
                throw 'Invalid shortcut name.'
            }
            $shortcutPath = Join-Path $desktop ($shortcutName + '.lnk')
            $oldShortcuts = New-Object 'System.Collections.Generic.List[string]'
            $desktopFolders = @($desktop, [string]$payload.common_desktop) | Where-Object { $_ } | Select-Object -Unique
            foreach ($folder in $desktopFolders) {
                if (-not (Test-Path -LiteralPath $folder -PathType Container)) { continue }
                # Only visible desktop-level links; do not traverse users' folders.
                foreach ($file in Get-ChildItem -LiteralPath $folder -Filter '*.lnk' -File -Force) {
                    $existing = $shell.CreateShortcut($file.FullName)
                    try {
                        $target = [Environment]::ExpandEnvironmentVariables([string]$existing.TargetPath).Trim('"')
                        $isIron = Test-IronTarget $target
                    } finally { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($existing) }
                    if ($file.FullName -ieq $shortcutPath) {
                        if (-not $isIron) { throw 'The requested shortcut name is already used by another application.' }
                    } elseif ($isIron) {
                        $oldShortcuts.Add($file.FullName)
                    }
                }
            }
            $link = $shell.CreateShortcut($shortcutPath)
            try {
                $link.TargetPath = $exe
                $link.WorkingDirectory = Split-Path -Parent $exe
                $link.Arguments = '--profile-directory=Default --load-extension="' + ($paths -join ',') + '" --kiosk "http://192.168.0.251"'
                # Match the supplied SRWare shortcut: use the target's default icon.
                $link.IconLocation = ',0'
                $link.Description = 'Online essay grading system (Iron kiosk)'
                $link.Save()
            } finally { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($link) }
            # Save the replacement successfully before removing the old links.
            foreach ($oldShortcut in $oldShortcuts) {
                Remove-Item -LiteralPath $oldShortcut
            }
            $result = @{ shortcut = $shortcutPath; removed_shortcuts = $oldShortcuts.Count }
        }
    } finally { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($shell) }
    @{ ok = $true; result = $result } | ConvertTo-Json -Depth 8 -Compress
} catch {
    @{ ok = $false; error = $_.Exception.Message } | ConvertTo-Json -Compress
    exit 1
}
