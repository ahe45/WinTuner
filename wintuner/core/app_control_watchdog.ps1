param(
    [Parameter(Mandatory=$true)][ValidateSet('Arm','Disarm','Recover')][string]$Action,
    [string]$OperationId,
    [switch]$ValidateOnly
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$controlled = @('Exe','Msi','Appx')

function Parse-Policy([string]$Text) {
    $settings = [Xml.XmlReaderSettings]::new()
    $settings.DtdProcessing = [Xml.DtdProcessing]::Prohibit
    $settings.XmlResolver = $null
    $reader = [Xml.XmlReader]::Create([IO.StringReader]::new($Text), $settings)
    try {
        $document = [Xml.XmlDocument]::new()
        $document.XmlResolver = $null
        $document.Load($reader)
    } finally { $reader.Dispose() }
    if ($document.DocumentElement.Name -ne 'AppLockerPolicy' -or
        $document.DocumentElement.GetAttribute('Version') -ne '1') { throw 'Invalid policy document.' }
    foreach ($kind in $controlled) {
        if (@($document.AppLockerPolicy.SelectNodes("RuleCollection[@Type='$kind']")).Count -gt 1) {
            throw 'Duplicate controlled policy collection.'
        }
    }
    return ,$document
}

function Canonical-Node([Xml.XmlNode]$Node) {
    # Length prefixes avoid ambiguities from characters inside rule names/paths.
    $parts = [Collections.Generic.List[string]]::new()
    $parts.Add($Node.get_Name())
    $attributes = @($Node.Attributes | ForEach-Object { $_.Name + ':' + $_.Value.Length + ':' + $_.Value })
    [Array]::Sort($attributes, [StringComparer]::Ordinal)
    foreach ($attribute in $attributes) { $parts.Add($attribute) }
    $children = @($Node.ChildNodes | Where-Object { $_.NodeType -eq [Xml.XmlNodeType]::Element } |
        ForEach-Object { Canonical-Node $_ })
    [Array]::Sort($children, [StringComparer]::Ordinal)
    foreach ($child in $children) { $parts.Add($child) }
    return (($parts | ForEach-Object { $_.Length.ToString() + ':' + $_ }) -join '')
}

function Policy-Signature([Xml.XmlDocument]$Document) {
    $collections = @($Document.AppLockerPolicy.ChildNodes | Where-Object {
        $_.NodeType -eq [Xml.XmlNodeType]::Element -and $_.GetAttribute('Type') -in $controlled
    } | ForEach-Object { Canonical-Node $_ })
    [Array]::Sort($collections, [StringComparer]::Ordinal)
    return ($collections -join '|')
}

function Validate-Release([Xml.XmlDocument]$Expected, [Xml.XmlDocument]$Release) {
    $expectedCopy = Parse-Policy $Expected.OuterXml
    $count = 0
    foreach ($collection in $expectedCopy.AppLockerPolicy.SelectNodes('RuleCollection')) {
        if ($collection.GetAttribute('Type') -in $controlled) {
            foreach ($rule in $collection.SelectNodes('*')) {
                if ($rule.get_Name() -notin @('FilePathRule','FileHashRule','FilePublisherRule') -or
                    -not $rule.GetAttribute('Name').StartsWith('WinTuner: ',[StringComparison]::Ordinal) -or
                    $rule.GetAttribute('Description') -cne 'Managed by WinTuner') {
                    throw 'Expected recovery collections contain a rule not owned by WinTuner.'
                }
            }
            $collection.SetAttribute('EnforcementMode', 'AuditOnly')
            $count++
        }
    }
    if ($count -eq 0 -or (Policy-Signature $expectedCopy) -cne (Policy-Signature $Release)) {
        throw 'Emergency release must contain the same owned rules, all explicitly AuditOnly.'
    }
}

function Get-Store([string]$Requested) {
    $programData = [Environment]::GetFolderPath([Environment+SpecialFolder]::CommonApplicationData)
    if (-not $programData) { throw 'System ProgramData directory is unavailable.' }
    $path = [IO.Path]::GetFullPath((Join-Path $programData 'WinTuner\AppControl'))
    if ($Requested -and -not [string]::Equals([IO.Path]::GetFullPath($Requested).TrimEnd('\'),
            $path, [StringComparison]::OrdinalIgnoreCase)) { throw 'Unexpected watchdog store directory.' }
    return $path
}

function Assert-Admin {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = [Security.Principal.WindowsPrincipal]::new($identity)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator) -and
        $identity.User.Value -ne 'S-1-5-18') { throw 'Administrator rights are required.' }
}

function Assert-ProtectedStore([string]$Store) {
    foreach ($path in @((Split-Path $Store -Parent), $Store)) {
        $item = Get-Item -LiteralPath $path -Force
        if (-not $item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'The protected recovery directory is missing or redirected.'
        }
        $acl = Get-Acl -LiteralPath $path
        $owner = $acl.GetOwner([Security.Principal.SecurityIdentifier]).Value
        if ($owner -notin @('S-1-5-18','S-1-5-32-544') -or -not $acl.AreAccessRulesProtected) {
            throw 'Recovery directory ownership/protection is invalid.'
        }
        $write = [Security.AccessControl.FileSystemRights]::Write -bor
            [Security.AccessControl.FileSystemRights]::Delete -bor
            [Security.AccessControl.FileSystemRights]::ChangePermissions -bor
            [Security.AccessControl.FileSystemRights]::TakeOwnership
        foreach ($rule in $acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier])) {
            if ($rule.AccessControlType -eq 'Allow' -and ($rule.FileSystemRights -band $write) -and
                $rule.IdentityReference.Value -notin @('S-1-5-18','S-1-5-32-544')) {
                throw 'Recovery directory is writable by an untrusted principal.'
            }
        }
    }
}

function Assert-SafeFile([string]$Path) {
    $item = Get-Item -LiteralPath $Path -Force
    if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Recovery file is redirected or not a regular file.'
    }
    $acl = Get-Acl -LiteralPath $Path
    if ($acl.AreAccessRulesProtected) { throw 'Recovery file must inherit the protected directory ACL.' }
    foreach ($rule in $acl.GetAccessRules($true,$false,[Security.Principal.SecurityIdentifier])) {
        if ($rule.AccessControlType -eq 'Allow' -and
            $rule.IdentityReference.Value -notin @('S-1-5-18','S-1-5-32-544')) {
            throw 'Recovery file has unexpected explicit permissions.'
        }
    }
}

function Write-Atomic([string]$Path, [string]$Text) {
    $temporary = $Path + '.' + [guid]::NewGuid().ToString('N') + '.pending'
    try {
        $bytes = [Text.UTF8Encoding]::new($false).GetBytes($Text)
        $stream = [IO.FileStream]::new($temporary, [IO.FileMode]::CreateNew,
            [IO.FileAccess]::Write, [IO.FileShare]::None)
        try { $stream.Write($bytes,0,$bytes.Length); $stream.Flush($true) } finally { $stream.Dispose() }
        if ([IO.File]::Exists($Path)) {
            Assert-SafeFile $Path
            [IO.File]::Replace($temporary,$Path,$null)
        } else { [IO.File]::Move($temporary,$Path) }
    } finally {
        if ([IO.File]::Exists($temporary)) { [IO.File]::Delete($temporary) }
    }
}

function Artifact-Paths([string]$Store, [string]$Id) {
    return @{
        lease = (Join-Path $Store "watchdog-$Id.json")
        expected = (Join-Path $Store "watchdog-$Id-expected.xml")
        release = (Join-Path $Store "watchdog-$Id-release.xml")
        script = (Join-Path $Store "watchdog-$Id.ps1")
        result = (Join-Path $Store "watchdog-$Id-result.json")
        task = "WinTuner-AppControl-Recovery-$Id"
    }
}

function Read-Lease($Paths, [string]$Id) {
    Assert-SafeFile $Paths.lease
    $lease = [IO.File]::ReadAllText($Paths.lease,[Text.Encoding]::UTF8) | ConvertFrom-Json
    if ($lease.version -ne 1 -or $lease.operation_id -cne $Id -or
        $lease.task_name -cne $Paths.task -or $lease.phase -notin @('armed','disarmed') -or
        -not $lease.deadline_utc -or -not $lease.machine) { throw 'Invalid recovery lease.' }
    [void][datetimeoffset]::Parse($lease.deadline_utc)
    return $lease
}

function Classify-Generation($State, [string]$Id, [string]$Machine, [string]$ActualMachine) {
    if ($null -eq $State) { return @{status='superseded'; state=$null} }
    if ($state.version -ne 1 -or -not $state.machine -or $state.machine -cne $actualMachine -or
        ($Machine -and $state.machine -cne $Machine)) { throw 'Recovery journal belongs to another machine or is invalid.' }
    if ($state.operation_id -cne $Id) { return @{status='superseded'; state=$state} }
    if ($state.phase -notin @('applying','active','restoring','restored')) { throw 'Recovery journal phase is invalid.' }
    return @{status='current'; state=$state}
}

function Read-Generation([string]$Store, [string]$Id, [string]$Machine) {
    $file = Join-Path $Store 'state.json'
    if (-not [IO.File]::Exists($file)) { return Classify-Generation $null $Id $Machine '' }
    Assert-SafeFile $file
    $state = [IO.File]::ReadAllText($file,[Text.Encoding]::UTF8) | ConvertFrom-Json
    $actualMachine = [string](Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Cryptography').MachineGuid
    return Classify-Generation $state $Id $Machine $actualMachine
}

function Finish-Superseded($Paths, [string]$Id, [bool]$Bypassed=$false) {
    $result = Write-Result $Paths $Id 'superseded' 'A different journal generation owns this PC; no policy was changed.' $Bypassed
    $result.cleanup_warning = Remove-OwnTask $Paths.task
    return $result
}

function Try-OperationLock([string]$Store) {
    $until = [datetime]::UtcNow.AddSeconds(5)
    do {
        $stream = $null
        try {
            $stream = [IO.FileStream]::new((Join-Path $Store 'operation.lock'), [IO.FileMode]::OpenOrCreate,
                [IO.FileAccess]::ReadWrite, [IO.FileShare]::ReadWrite)
            if ($stream.Length -eq 0) { $stream.WriteByte(0); $stream.Flush($true) }
            $stream.Lock(0,1)
            return $stream
        } catch [IO.IOException] {
            if ($stream) { $stream.Dispose() }
            Start-Sleep -Milliseconds 100
        }
    } while ([datetime]::UtcNow -lt $until)
    # A hung controller cannot prevent release indefinitely by holding its lock.
    return $null
}

function Write-Result($Paths, [string]$Id, [string]$Status, [string]$Message, [bool]$Bypassed=$false) {
    $result = @{version=1; operation_id=$Id; status=$Status; message=$Message;
        completed_utc=[datetimeoffset]::UtcNow.ToString('o'); lock_bypassed=$Bypassed}
    Write-Atomic $Paths.result ($result | ConvertTo-Json -Compress)
    return $result
}

function Remove-OwnTask([string]$Name) {
    try { Unregister-ScheduledTask -TaskName $Name -Confirm:$false -ErrorAction Stop; return '' }
    catch { return $_.Exception.Message }
}

function Arm-Watchdog($Request, $Paths, [string]$Id) {
    $store = Split-Path $Paths.lease -Parent
    $generation = Read-Generation $store $Id ''
    if ($generation.status -ne 'current' -or $generation.state.phase -ne 'applying') {
        throw 'A durable applying journal for this operation is required before arming.'
    }
    if ((Policy-Signature (Parse-Policy $generation.state.last_policy)) -cne
        (Policy-Signature (Parse-Policy $Request.expected_xml))) { throw 'Journal candidate differs from the recovery candidate.' }
    foreach ($key in @('lease','expected','release','script','result')) {
        if (Test-Path -LiteralPath $Paths[$key]) { throw 'Recovery operation id already exists.' }
    }
    if (Get-ScheduledTask -TaskName $Paths.task -ErrorAction SilentlyContinue) { throw 'Recovery task already exists.' }
    $deadline = [datetimeoffset]::UtcNow.AddSeconds([int]$Request.deadline_seconds)
    $lease = @{version=1; operation_id=$Id; machine=$generation.state.machine; phase='armed'; task_name=$Paths.task;
        created_utc=[datetimeoffset]::UtcNow.ToString('o'); deadline_utc=$deadline.ToString('o')}
    # Persist everything before registering; even a controller crash cannot leave
    # a registered recovery task depending on the original EXE or its temp files.
    Write-Atomic $Paths.expected ([string]$Request.expected_xml)
    Write-Atomic $Paths.release ([string]$Request.release_xml)
    # Windows PowerShell 5.1 needs a BOM for non-ASCII source. This script is ASCII.
    $source = [IO.File]::ReadAllText($PSCommandPath,[Text.Encoding]::UTF8)
    Write-Atomic $Paths.script $source
    if ([IO.File]::ReadAllText($Paths.script,[Text.Encoding]::UTF8) -cne $source) { throw 'Recovery script copy verification failed.' }
    Write-Atomic $Paths.lease ($lease | ConvertTo-Json -Compress)
    $windows = [Environment]::GetFolderPath([Environment+SpecialFolder]::Windows)
    $powershell = Join-Path $windows 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $arguments = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $Paths.script +
        '" -Action Recover -OperationId ' + $Id
    $action = New-ScheduledTaskAction -Execute $powershell -Argument $arguments
    $triggers = @(
        (New-ScheduledTaskTrigger -Once -At $deadline.LocalDateTime -RepetitionInterval ([timespan]::FromMinutes(1)) -RepetitionDuration ([timespan]::FromMinutes(15))),
        (New-ScheduledTaskTrigger -AtStartup)
    )
    $principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -MultipleInstances IgnoreNew -ExecutionTimeLimit ([timespan]::FromMinutes(5))
    Register-ScheduledTask -TaskName $Paths.task -Action $action -Trigger $triggers -Principal $principal -Settings $settings | Out-Null
    $task = Get-ScheduledTask -TaskName $Paths.task -ErrorAction Stop
    $taskSid = $task.Principal.UserId
    if ($taskSid -ne 'S-1-5-18') { $taskSid = ([Security.Principal.NTAccount]::new($taskSid)).Translate([Security.Principal.SecurityIdentifier]).Value }
    $time = @($task.Triggers | Where-Object { $_.CimClass.CimClassName -eq 'MSFT_TaskTimeTrigger' })
    $boot = @($task.Triggers | Where-Object { $_.CimClass.CimClassName -eq 'MSFT_TaskBootTrigger' })
    if (@($task.Actions).Count -ne 1 -or $task.Actions[0].Execute -cne $powershell -or
        $task.Actions[0].Arguments -cne $arguments -or $taskSid -ne 'S-1-5-18' -or
        [string]$task.Principal.RunLevel -ne 'Highest' -or [string]$task.Principal.LogonType -ne 'ServiceAccount' -or
        $time.Count -ne 1 -or $boot.Count -ne 1 -or @($task.Triggers).Count -ne 2 -or
        -not $time[0].Enabled -or -not $boot[0].Enabled -or
        [math]::Abs(([datetimeoffset]::Parse($time[0].StartBoundary) - $deadline).TotalSeconds) -gt 2 -or
        -not $task.Settings.StartWhenAvailable -or [string]$task.State -eq 'Disabled') {
        throw 'Scheduled recovery readback verification failed. Blocking must not be enabled.'
    }
    if ([datetimeoffset]::UtcNow -ge $deadline -or (Test-Path -LiteralPath $Paths.result)) {
        throw 'Recovery lease expired while arming. Blocking must not be enabled.'
    }
    return @{armed=$true; operation_id=$Id; task_name=$Paths.task; deadline_utc=$lease.deadline_utc;
        lease_path=$Paths.lease; result_path=$Paths.result}
}

function Disarm-Watchdog($Paths, [string]$Id) {
    $lease = Read-Lease $Paths $Id
    $generation = Read-Generation (Split-Path $Paths.lease -Parent) $Id $lease.machine
    if ($generation.status -ne 'current') { throw 'The recovery lease no longer owns this journal generation.' }
    if ($lease.phase -ne 'armed' -or (Test-Path -LiteralPath $Paths.result) -or
        [datetimeoffset]::UtcNow -ge [datetimeoffset]::Parse($lease.deadline_utc)) {
        throw 'Recovery lease expired or recovery already ran. Do not report blocking as enabled.'
    }
    $lease.phase = 'disarmed'
    Write-Atomic $Paths.lease ($lease | ConvertTo-Json -Compress)
    $warning = Remove-OwnTask $Paths.task
    $result = Write-Result $Paths $Id 'disarmed' 'Controller verified execution and disarmed recovery.'
    $result.cleanup_warning = $warning
    return $result
}

function Recover-Watchdog($Paths, [string]$Id, [string]$Store) {
    $lock = $null
    $bypassed = $false
    try {
        $lease = Read-Lease $Paths $Id
        if ($lease.phase -eq 'disarmed') { return @{status='disarmed'; operation_id=$Id} }
        $generation = Read-Generation $Store $Id $lease.machine
        if ($generation.status -ne 'current') { return Finish-Superseded $Paths $Id $bypassed }
        $lock = Try-OperationLock $Store
        $bypassed = $null -eq $lock
        $lease = Read-Lease $Paths $Id
        if ($lease.phase -eq 'disarmed') { return @{status='disarmed'; operation_id=$Id} }
        $generation = Read-Generation $Store $Id $lease.machine
        if ($generation.status -ne 'current') { return Finish-Superseded $Paths $Id $bypassed }
        Assert-SafeFile $Paths.expected
        Assert-SafeFile $Paths.release
        $expected = Parse-Policy ([IO.File]::ReadAllText($Paths.expected,[Text.Encoding]::UTF8))
        $release = Parse-Policy ([IO.File]::ReadAllText($Paths.release,[Text.Encoding]::UTF8))
        Validate-Release $expected $release
        Import-Module AppLocker -ErrorAction Stop
        $currentText = [string](Get-AppLockerPolicy -Local -Xml)
        $current = Parse-Policy $currentText
        if ($generation.state.phase -eq 'restored') {
            $baseline = Parse-Policy ([string]$generation.state.baseline.local)
            if ((Policy-Signature $current) -ceq (Policy-Signature $baseline) -or
                (Policy-Signature $current) -ceq (Policy-Signature $release)) {
                $result = Write-Result $Paths $Id 'already_released' 'The matching journal generation was restored; no policy was changed.' $bypassed
                $result.cleanup_warning = Remove-OwnTask $Paths.task
                return $result
            }
            return Write-Result $Paths $Id 'conflict' 'Restored journal differs from current collections; no policy was changed.' $bypassed
        }
        if ((Policy-Signature $current) -ceq (Policy-Signature $release)) {
            return Write-Result $Paths $Id 'already_released' 'Owned rules are already explicitly AuditOnly.' $bypassed
        }
        if ((Policy-Signature $current) -cne (Policy-Signature $expected)) {
            return Write-Result $Paths $Id 'conflict' 'Current owned collections differ; no policy was overwritten.' $bypassed
        }
        foreach ($collection in @($current.AppLockerPolicy.SelectNodes('RuleCollection'))) {
            if ($collection.GetAttribute('Type') -in $controlled) { [void]$current.AppLockerPolicy.RemoveChild($collection) }
        }
        foreach ($collection in $release.AppLockerPolicy.SelectNodes('RuleCollection')) {
            if ($collection.GetAttribute('Type') -in $controlled) {
                [void]$current.AppLockerPolicy.AppendChild($current.ImportNode($collection,$true))
            }
        }
        $replacement = Join-Path $Store "watchdog-$Id-merged-release.xml"
        Write-Atomic $replacement $current.OuterXml
        # The lock can be bypassed only for emergency release. Recheck the lease
        # and complete local policy immediately before writing; retain other types.
        if ((Read-Lease $Paths $Id).phase -eq 'disarmed') { return @{status='disarmed'; operation_id=$Id} }
        $generation = Read-Generation $Store $Id $lease.machine
        if ($generation.status -ne 'current') { return Finish-Superseded $Paths $Id $bypassed }
        if ($generation.state.phase -eq 'restored') {
            return Write-Result $Paths $Id 'conflict' 'The controller finished restoration before recovery; no policy was changed.' $bypassed
        }
        if ([string](Get-AppLockerPolicy -Local -Xml) -cne $currentText) {
            return Write-Result $Paths $Id 'conflict' 'Policy changed immediately before recovery.' $bypassed
        }
        Set-AppLockerPolicy -XmlPolicy $replacement -ErrorAction Stop
        $check = Parse-Policy ([string](Get-AppLockerPolicy -Local -Xml))
        if ((Policy-Signature $check) -cne (Policy-Signature $release)) { throw 'Emergency release readback failed.' }
        # Do not claim actual runtime restoration from XML readback alone.
        return Write-Result $Paths $Id 'recovered' 'Owned rules changed to AuditOnly; runtime verification is still required.' $bypassed
    } catch {
        return Write-Result $Paths $Id 'failed' $_.Exception.Message $bypassed
    } finally {
        if ($lock) { $lock.Unlock(0,1); $lock.Dispose() }
    }
}

try {
    $request = @{}
    if ($Action -ne 'Recover' -or -not $OperationId) {
        $inputText = [Console]::In.ReadToEnd()
        if ($inputText) { $request = $inputText | ConvertFrom-Json }
    }
    $id = if ($OperationId) { $OperationId } else { [string]$request.operation_id }
    if ($id -cnotmatch '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') { throw 'Invalid operation id.' }
    if ($OperationId -and $request.operation_id -and $OperationId -cne $request.operation_id) { throw 'Operation id mismatch.' }
    $store = Get-Store ([string]$request.store_path)
    $paths = Artifact-Paths $store $id
    if ($Action -eq 'Arm') {
        $expected = Parse-Policy ([string]$request.expected_xml)
        $release = Parse-Policy ([string]$request.release_xml)
        Validate-Release $expected $release
        if (-not $request.deadline_seconds) { $request | Add-Member -NotePropertyName deadline_seconds -NotePropertyValue 120 -Force }
        if ([int]$request.deadline_seconds -lt 30 -or [int]$request.deadline_seconds -gt 300) { throw 'Recovery deadline must be between 30 and 300 seconds.' }
    }
    if ($ValidateOnly) {
        $result = @{valid=$true; action=$Action; operation_id=$id; store_path=$store}
    } else {
        Assert-Admin
        Assert-ProtectedStore $store
        $result = switch ($Action) {
            'Arm' { Arm-Watchdog $request $paths $id }
            'Disarm' { Disarm-Watchdog $paths $id }
            'Recover' { Recover-Watchdog $paths $id $store }
        }
    }
    @{ok=$true; result=$result} | ConvertTo-Json -Depth 8 -Compress
} catch {
    @{ok=$false; error=$_.Exception.Message} | ConvertTo-Json -Depth 5 -Compress
    exit 1
}
