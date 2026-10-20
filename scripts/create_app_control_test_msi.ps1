# Creates a database fixture only. This script never installs or runs an MSI.
# Design references:
# https://learn.microsoft.com/en-us/windows/win32/msi/required-properties
# https://learn.microsoft.com/en-us/windows/win32/msi/suggested-installexecutesequence
# https://learn.microsoft.com/en-us/windows/win32/msi/word-count-summary
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$OutputPath,
    [switch]$VerifyOnly
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$destination = [IO.Path]::GetFullPath($OutputPath)
if ([IO.Path]::GetExtension($destination) -ine '.msi') {
    throw 'OutputPath must end in .msi.'
}
$parent = [IO.Path]::GetDirectoryName($destination)
if (-not [IO.Directory]::Exists($parent)) {
    throw 'Create the test bundle directory before generating its MSI fixture.'
}
if (-not $VerifyOnly -and [IO.File]::Exists($destination)) {
    throw 'An MSI already exists at OutputPath; it will not be overwritten.'
}

function Invoke-ComMethod($Object, [string]$Name, [object[]]$Arguments = @()) {
    $Object.GetType().InvokeMember($Name, [Reflection.BindingFlags]::InvokeMethod,
        $null, $Object, $Arguments)
}

function Release-Com($Object) {
    if ($null -ne $Object -and [Runtime.InteropServices.Marshal]::IsComObject($Object)) {
        [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($Object)
    }
}

function Execute-Sql($Database, [string]$Sql) {
    $view = Invoke-ComMethod $Database 'OpenView' @($Sql)
    try {
        Invoke-ComMethod $view 'Execute' | Out-Null
    } finally {
        Invoke-ComMethod $view 'Close' | Out-Null
        Release-Com $view
    }
}

function Read-Rows($Database, [string]$Sql, [int]$Fields) {
    $view = Invoke-ComMethod $Database 'OpenView' @($Sql)
    try {
        Invoke-ComMethod $view 'Execute' | Out-Null
        while ($null -ne ($record = Invoke-ComMethod $view 'Fetch')) {
            try {
                $values = @()
                for ($field = 1; $field -le $Fields; $field++) {
                    $values += $record.GetType().InvokeMember('StringData',
                        [Reflection.BindingFlags]::GetProperty, $null, $record, @($field))
                }
                ,$values
            } finally { Release-Com $record }
        }
    } finally {
        Invoke-ComMethod $view 'Close' | Out-Null
        Release-Com $view
    }
}

$actions = [ordered]@{
    CostInitialize = 800
    FileCost = 900
    CostFinalize = 1000
    InstallValidate = 1400
    InstallInitialize = 1500
    InstallFinalize = 6600
}
$installer = $null
$database = $null
$summary = $null
$staging = $null
try {
    $installer = New-Object -ComObject WindowsInstaller.Installer
    if (-not $VerifyOnly) {
        $staging = Join-Path $parent ('WinTuner-fixture-' + [Guid]::NewGuid().ToString('N') + '.msi')
        $database = Invoke-ComMethod $installer 'OpenDatabase' @([string]$staging, 3)
        $schemas = @(
            'CREATE TABLE `Property` (`Property` CHAR(72) NOT NULL, `Value` CHAR(0) LOCALIZABLE PRIMARY KEY `Property`)',
            'CREATE TABLE `Directory` (`Directory` CHAR(72) NOT NULL, `Directory_Parent` CHAR(72), `DefaultDir` CHAR(255) NOT NULL LOCALIZABLE PRIMARY KEY `Directory`)',
            'CREATE TABLE `Feature` (`Feature` CHAR(38) NOT NULL, `Feature_Parent` CHAR(38), `Title` CHAR(64) LOCALIZABLE, `Description` CHAR(255) LOCALIZABLE, `Display` SHORT, `Level` SHORT NOT NULL, `Directory_` CHAR(72), `Attributes` SHORT NOT NULL PRIMARY KEY `Feature`)',
            'CREATE TABLE `Component` (`Component` CHAR(72) NOT NULL, `ComponentId` CHAR(38), `Directory_` CHAR(72) NOT NULL, `Attributes` SHORT NOT NULL, `Condition` CHAR(255), `KeyPath` CHAR(72) PRIMARY KEY `Component`)',
            'CREATE TABLE `FeatureComponents` (`Feature_` CHAR(38) NOT NULL, `Component_` CHAR(72) NOT NULL PRIMARY KEY `Feature_`, `Component_`)',
            'CREATE TABLE `File` (`File` CHAR(72) NOT NULL, `Component_` CHAR(72) NOT NULL, `FileName` CHAR(255) NOT NULL LOCALIZABLE, `FileSize` LONG NOT NULL, `Version` CHAR(72), `Language` CHAR(20), `Attributes` SHORT, `Sequence` SHORT NOT NULL PRIMARY KEY `File`)',
            'CREATE TABLE `Media` (`DiskId` SHORT NOT NULL, `LastSequence` SHORT NOT NULL, `DiskPrompt` CHAR(64) LOCALIZABLE, `Cabinet` CHAR(255), `VolumeLabel` CHAR(32), `Source` CHAR(72) PRIMARY KEY `DiskId`)',
            'CREATE TABLE `InstallExecuteSequence` (`Action` CHAR(72) NOT NULL, `Condition` CHAR(255), `Sequence` SHORT PRIMARY KEY `Action`)'
        )
        foreach ($schema in $schemas) { Execute-Sql $database $schema }
        $properties = [ordered]@{
            ProductCode = '{' + [Guid]::NewGuid().ToString().ToUpperInvariant() + '}'
            ProductLanguage = '1033'
            Manufacturer = 'WinTuner validation'
            ProductVersion = '1.0.0'
            ProductName = 'WinTuner No-Operation Installer Probe'
            INSTALLLEVEL = '1'
        }
        foreach ($entry in $properties.GetEnumerator()) {
            Execute-Sql $database ('INSERT INTO `Property` (`Property`, `Value`) VALUES (''' + $entry.Key + ''', ''' + $entry.Value + ''')')
        }
        Execute-Sql $database 'INSERT INTO `Directory` (`Directory`, `DefaultDir`) VALUES (''TARGETDIR'', ''SourceDir'')'
        # A feature without components gives costing a valid feature graph. No
        # resources can be installed and no product registration actions exist.
        Execute-Sql $database 'INSERT INTO `Feature` (`Feature`, `Title`, `Display`, `Level`, `Directory_`, `Attributes`) VALUES (''ProbeFeature'', ''No resources'', 0, 1, ''TARGETDIR'', 0)'
        foreach ($entry in $actions.GetEnumerator()) {
            Execute-Sql $database ('INSERT INTO `InstallExecuteSequence` (`Action`, `Sequence`) VALUES (''' + $entry.Key + ''', ' + $entry.Value + ')')
        }
        $summary = $database.GetType().InvokeMember('SummaryInformation',
            [Reflection.BindingFlags]::GetProperty, $null, $database, @(20))
        $metadata = [ordered]@{
            1 = 1252
            2 = 'Installation Database'
            3 = 'WinTuner harmless MSI execution probe'
            4 = 'WinTuner validation'
            7 = 'Intel;1033'
            9 = '{' + [Guid]::NewGuid().ToString().ToUpperInvariant() + '}'
            14 = 400
            15 = 8
            18 = 'WinTuner test fixture generator'
            19 = 2
        }
        foreach ($entry in $metadata.GetEnumerator()) {
            $summary.GetType().InvokeMember('Property', [Reflection.BindingFlags]::SetProperty,
                $null, $summary, @([int]$entry.Key, $entry.Value)) | Out-Null
        }
        Invoke-ComMethod $summary 'Persist' | Out-Null
        Release-Com $summary
        $summary = $null
        Invoke-ComMethod $database 'Commit' | Out-Null
        Release-Com $database
        $database = $null
        # File.Move has no overwrite behavior on Windows PowerShell's .NET.
        [IO.File]::Move($staging, $destination)
        $staging = $null
    }

    # Inspect the persisted database in MSIDBOPEN_READONLY mode. Opening a
    # database is not MsiOpenPackage/InstallProduct and executes no actions.
    $database = Invoke-ComMethod $installer 'OpenDatabase' @($destination, 0)
    $tables = @(Read-Rows $database 'SELECT `Name` FROM `_Tables`' 1 | ForEach-Object { $_[0] })
    $allowedTables = @('Property', 'Directory', 'Feature', 'Component', 'FeatureComponents', 'File', 'Media', 'InstallExecuteSequence')
    foreach ($table in $tables) {
        if ($table -notin $allowedTables) { throw "Unexpected table in fixture: $table" }
    }
    foreach ($table in @('Component', 'FeatureComponents', 'File', 'Media')) {
        $rows = @(Read-Rows $database ('SELECT * FROM `' + $table + '`') 1)
        if ($rows.Count -ne 0) { throw "Fixture contains installable resources in $table." }
    }
    $sequence = @(Read-Rows $database 'SELECT `Action`, `Sequence`, `Condition` FROM `InstallExecuteSequence` ORDER BY `Sequence`' 3)
    if ($sequence.Count -ne $actions.Count) { throw 'Unexpected action count.' }
    foreach ($row in $sequence) {
        if (-not $actions.Contains($row[0]) -or [int]$row[1] -ne $actions[$row[0]] -or $row[2]) {
            throw 'Unexpected action or condition in fixture.'
        }
    }
    $propertyRows = @(Read-Rows $database 'SELECT `Property`, `Value` FROM `Property`' 2)
    $propertyMap = @{}
    foreach ($row in $propertyRows) { $propertyMap[$row[0]] = $row[1] }
    foreach ($required in @('ProductCode', 'ProductLanguage', 'Manufacturer', 'ProductVersion', 'ProductName')) {
        if (-not $propertyMap[$required]) { throw "Missing required property: $required" }
    }
    if ($propertyMap['ProductCode'] -notmatch '^\{[0-9A-F]{8}(-[0-9A-F]{4}){3}-[0-9A-F]{12}\}$') {
        throw 'ProductCode is not an uppercase braced GUID.'
    }
    $summary = $database.GetType().InvokeMember('SummaryInformation',
        [Reflection.BindingFlags]::GetProperty, $null, $database, @(0))
    $template = $summary.GetType().InvokeMember('Property', [Reflection.BindingFlags]::GetProperty,
        $null, $summary, @(7))
    $wordCount = $summary.GetType().InvokeMember('Property', [Reflection.BindingFlags]::GetProperty,
        $null, $summary, @(15))
    $installerVersion = $summary.GetType().InvokeMember('Property', [Reflection.BindingFlags]::GetProperty,
        $null, $summary, @(14))
    if ($template -ne 'Intel;1033' -or $wordCount -ne 8 -or $installerVersion -ne 400) {
        throw 'The fixture must use an architecture-neutral payload and require no elevation.'
    }
    [ordered]@{
        path = $destination
        sha256 = (Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash
        bytes = (Get-Item -LiteralPath $destination).Length
        product_code = $propertyMap['ProductCode']
        template = $template
        privileges_required = $false
        tables = $tables
        actions = @($sequence | ForEach-Object { $_[0] })
        installed_or_executed = $false
        runtime_baseline_verified = $false
    } | ConvertTo-Json -Depth 5
} finally {
    Release-Com $summary
    Release-Com $database
    Release-Com $installer
    if ($staging -and [IO.File]::Exists($staging)) {
        Remove-Item -LiteralPath $staging -Force
    }
}
