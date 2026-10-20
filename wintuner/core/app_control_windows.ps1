param([Parameter(Mandatory=$true)][string]$Action)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$inputText = [Console]::In.ReadToEnd()
$request = if ($inputText) { $inputText | ConvertFrom-Json } else { @{} }

function Assert-Admin {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    if (-not ([Security.Principal.WindowsPrincipal]::new($identity)).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)) { throw '관리자 권한이 필요합니다.' }
}
function Get-Users {
    $admins = @(Get-LocalGroupMember -SID 'S-1-5-32-544' | ForEach-Object { $_.SID.Value })
    @(Get-LocalUser | Where-Object { $_.Enabled -and $_.SID.Value -notin $admins -and
        $_.SID.Value -notmatch '-(500|501|503|504)$' } | ForEach-Object {
        @{name="$env:COMPUTERNAME\$($_.Name)"; sid=$_.SID.Value}
    })
}
function Get-Snapshot {
    $os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
    $build = [int]$os.CurrentBuildNumber
    $ubr = [int]$os.UBR
    $supported = ($os.InstallationType -eq 'Client') -and (($build -ge 22621) -or
        ($build -eq 22000 -and $ubr -ge 1281) -or
        ($build -in @(19044,19045) -and $ubr -ge 2193))
    $required = @('Get-AppLockerPolicy','Set-AppLockerPolicy','Test-AppLockerPolicy',
        'Get-AppLockerFileInformation','New-AppLockerPolicy')
    foreach ($name in $required) { if (-not (Get-Command $name -ErrorAction SilentlyContinue)) { $supported=$false } }
    $service = Get-Service AppIDSvc -ErrorAction SilentlyContinue
    $serviceConfig = Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Services\AppIDSvc' -ErrorAction SilentlyContinue
    $domain = (Get-CimInstance Win32_ComputerSystem).PartOfDomain
    try { $mdm = @(Get-ChildItem 'HKLM:\SOFTWARE\Microsoft\Provisioning\OMADM\Accounts' -ErrorAction Stop).Count -gt 0 }
    catch [System.Management.Automation.ItemNotFoundException] { $mdm = $false }
    catch { $mdm = $true } # Unknown management state must not permit activation.
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $admin = ([Security.Principal.WindowsPrincipal]::new($identity)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    $local = '<AppLockerPolicy Version="1" />'
    $effective = $local
    $users = @()
    if (Get-Command 'Get-AppLockerPolicy' -ErrorAction SilentlyContinue) {
        $local = [string](Get-AppLockerPolicy -Local -Xml)
        $effective = [string](Get-AppLockerPolicy -Effective -Xml)
        # Account enumeration is only for legacy diagnostics; failure must not
        # prevent reading/removing an all-users policy.
        try { $users = @(Get-Users) } catch { $users = @() }
    }
    @{
        supported=([bool]($supported -and $service)); build="$build.$ubr"; admin=$admin
        operator_sid=$identity.User.Value
        managed=([bool]($domain -or $mdm)); users=$users; local=$local; effective=$effective
        machine=(Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Cryptography').MachineGuid
        service_status=[string]$service.Status; service_start=[int]$serviceConfig.Start
        service_delayed=([int]$serviceConfig.DelayedAutoStart -eq 1)
    }
}
function With-PolicyFile([string]$Xml, [scriptblock]$Body) {
    $file = [IO.Path]::GetTempFileName()
    try {
        [IO.File]::WriteAllText($file, $Xml, [Text.UTF8Encoding]::new($false))
        & $Body $file
    } finally { Remove-Item -LiteralPath $file -Force -ErrorAction SilentlyContinue }
}

function Get-ExistingPrograms {
    $session = (Get-Process -Id $PID).SessionId
    $paths = @()
    foreach ($process in @(Get-CimInstance Win32_Process -Filter "SessionId=$session")) {
        if ($process.ExecutablePath) { $paths += [string]$process.ExecutablePath }
    } else { throw '현재 AppLocker 정책을 읽을 수 없어 해제 여부를 판단할 수 없습니다.' }
    $shell = New-Object -ComObject WScript.Shell
    try {
        foreach ($root in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('CommonPrograms'))) {
            if ($root -and (Test-Path -LiteralPath $root)) {
                foreach ($link in @(Get-ChildItem -LiteralPath $root -Filter '*.lnk' -Recurse -File -ErrorAction Stop)) {
                    $shortcut = $shell.CreateShortcut($link.FullName)
                    try {
                        $target = [Environment]::ExpandEnvironmentVariables([string]$shortcut.TargetPath)
                        if ([IO.Path]::GetExtension($target) -in @('.exe','.com') -and (Test-Path -LiteralPath $target -PathType Leaf)) {
                            $paths += $target
                        }
                    } finally { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($shortcut) }
                }
            }
        }
    } finally { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($shell) }
    @($paths | Sort-Object -Unique)
}

function Normalize-EventPath([string]$Path) {
    $Path = $Path.Replace('%OSDRIVE%', $env:SystemDrive).Replace('%WINDIR%', $env:windir)
    [Environment]::ExpandEnvironmentVariables($Path).Replace('/', '\').ToUpperInvariant()
}

try {
    $result = switch ($Action) {
        'snapshot' { Get-Snapshot }
        'preflight' {
            $paths = @($request.paths) + @(
                (Join-Path $env:windir 'explorer.exe'),
                (Join-Path $env:windir 'System32\WindowsPowerShell\v1.0\powershell.exe'),
                (Join-Path $env:windir 'System32\sc.exe')
            )
            $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
            With-PolicyFile $request.xml {
                param($file)
                foreach ($path in $paths) {
                    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "복원에 필요한 실행파일이 없습니다: $path" }
                    $decisions = @(Test-AppLockerPolicy -XmlPolicy $file -Path $path -User $sid)
                    if ($decisions.Count -ne 1 -or [string]$decisions[0].PolicyDecision -ne 'Allowed') {
                        throw "복원 도구 또는 Windows 실행이 제한될 수 있어 적용하지 않았습니다: $path"
                    }
                }
                if ($request.check_existing -ne $false) {
                    $affected = @()
                    foreach ($path in @(Get-ExistingPrograms)) {
                        if ($path.IndexOfAny([char[]]'*?[]') -ge 0) { throw "기존 프로그램 경로를 안전하게 검사할 수 없습니다: $path" }
                        try {
                            $decision = @(Test-AppLockerPolicy -XmlPolicy $file -Path $path -User $sid)
                            if ($decision.Count -ne 1 -or [string]$decision[0].PolicyDecision -ne 'Allowed') { $affected += $path }
                        } catch { $affected += "$path (실행파일 정보 확인 불가)" }
                    }
                    if ($affected.Count -gt 0) {
                        throw ("현재 사용하는 프로그램도 차단될 수 있어 적용하지 않았습니다.`n" + (($affected | Select-Object -First 5) -join "`n"))
                    }
                }
                @{ok=$true}
            }
        }
        'windows' {
            $path = Join-Path $env:windir 'explorer.exe'
            [xml]$policy = Get-AppLockerFileInformation -Path $path | New-AppLockerPolicy -RuleType Publisher -User 'S-1-1-0' -Xml
            @{condition=$policy.AppLockerPolicy.RuleCollection.FilePublisherRule.Conditions.FilePublisherCondition.OuterXml}
        }
        'hashes' {
            $items = @()
            foreach ($path in $request.paths) {
                if ([IO.Path]::GetExtension($path).ToLowerInvariant() -notin @('.exe','.com')) { throw 'EXE 또는 COM 파일만 허용 목록에 등록할 수 있습니다.' }
                if ($path.IndexOfAny([char[]]'*?[]') -ge 0) { throw '와일드카드 문자가 포함된 파일 경로는 지원하지 않습니다.' }
                $file = Get-Item -LiteralPath $path
                if ($file.PSIsContainer) { throw '프로그램 파일을 선택하세요.' }
                [xml]$policy = Get-AppLockerFileInformation -Path $file.FullName | New-AppLockerPolicy -RuleType Hash -User 'S-1-1-0' -Xml
                $condition = $policy.AppLockerPolicy.RuleCollection.FileHashRule.Conditions.FileHashCondition
                if (-not $condition) { throw "프로그램 정보를 읽을 수 없습니다: $path" }
                $items += @{path=$file.FullName; condition=$condition.OuterXml}
            }
            @{files=$items}
        }
        'evaluate' {
            if ([IO.Path]::GetExtension($request.path).ToLowerInvariant() -notin @('.exe','.com','.msi','.msp','.mst')) { throw 'EXE, COM, MSI, MSP 또는 MST 파일을 선택하세요.' }
            if ($request.path.IndexOfAny([char[]]'*?[]') -ge 0) { throw '와일드카드 문자가 포함된 경로는 지원하지 않습니다.' }
            With-PolicyFile $request.xml {
                param($file)
                $decisions = @(Test-AppLockerPolicy -XmlPolicy $file -Path $request.path -User $request.sid)
                if ($decisions.Count -ne 1) { throw '파일 하나에 대한 정책 판정을 얻지 못했습니다.' }
                @{decision=[string]$decisions[0].PolicyDecision; rule=[string]$decisions[0].MatchingRule; path=$request.path}
            }
        }
        'events' {
            $items = @()
            foreach ($log in @('Microsoft-Windows-AppLocker/EXE and DLL','Microsoft-Windows-AppLocker/MSI and Script')) {
                $eventErrors = @()
                $events = @(Get-WinEvent -FilterHashtable @{LogName=$log; Id=@(8003,8004,8006,8007); StartTime=[datetime]$request.since} -MaxEvents 200 -ErrorAction SilentlyContinue -ErrorVariable eventErrors)
                foreach ($err in $eventErrors) {
                    if ($err.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') { throw $err }
                }
                foreach ($event in $events) {
                    [xml]$eventXml = $event.ToXml()
                    $target = @($eventXml.Event.EventData.Data | Where-Object { $_.Name -eq 'TargetUser' })
                    $targetSid = if ($target.Count -gt 0) { $target[0].'#text' } else {
                        $node = $eventXml.SelectSingleNode('//*[local-name()="TargetUser"]')
                        if ($node) { $node.InnerText } else { '' }
                    }
                    if (-not $request.sid -or $targetSid -eq $request.sid) {
                        $items += @{time=$event.TimeCreated.ToString('s'); id=$event.Id; message=$event.Message}
                    }
                }
            }
            @{events=@($items | Sort-Object time -Descending | Select-Object -First 100)}
        }
        'probe_event' {
            $match = $null
            $eventErrors = @()
            $msiProbe = [IO.Path]::GetExtension($request.path) -eq '.msi'
            $log = if ($msiProbe) { 'Microsoft-Windows-AppLocker/MSI and Script' } else { 'Microsoft-Windows-AppLocker/EXE and DLL' }
            $ids = if ($msiProbe) { @(8005,8007) } else { @(8002,8004) }
            $events = @(Get-WinEvent -FilterHashtable @{LogName=$log;
                Id=$ids; StartTime=([datetime]$request.since).ToUniversalTime()} -MaxEvents 200 -ErrorAction SilentlyContinue -ErrorVariable eventErrors)
            foreach ($err in $eventErrors) {
                if ($err.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') { throw $err }
            }
            foreach ($event in $events) {
                [xml]$eventXml = $event.ToXml()
                $target = $eventXml.SelectSingleNode('//*[local-name()="TargetUser"] | //*[local-name()="Data"][@Name="TargetUser"]')
                $path = $eventXml.SelectSingleNode('//*[local-name()="FullFilePath"] | //*[local-name()="Data"][@Name="FullFilePath"]')
                if (-not $path) { $path = $eventXml.SelectSingleNode('//*[local-name()="FilePath"] | //*[local-name()="Data"][@Name="FilePath"]') }
                if ($target -and $path -and $target.InnerText -eq $request.sid -and
                    (Normalize-EventPath $path.InnerText) -eq (Normalize-EventPath $request.path)) {
                    $match = $event; break
                }
            }
            if ($match) { @{matched=$true; event_id=$match.Id; record_id=$match.RecordId; time=$match.TimeCreated.ToUniversalTime().ToString('o')} }
            else { @{matched=$false; event_id=$null; record_id=$null; time=$null} }
        }
        'prepare_store' {
            Assert-Admin
            $base = Join-Path $env:ProgramData 'WinTuner'
            $store = Join-Path $base 'AppControl'
            $trustedOwners = @('S-1-5-18','S-1-5-32-544') + @(Get-LocalGroupMember -SID 'S-1-5-32-544' | ForEach-Object { $_.SID.Value })
            foreach ($dir in @($base,$store)) {
                if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir | Out-Null }
                if ((Get-Item -LiteralPath $dir -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw '백업 폴더에 연결 경로를 사용할 수 없습니다.' }
                $owner = (Get-Acl -LiteralPath $dir).GetOwner([Security.Principal.SecurityIdentifier]).Value
                if ($owner -notin $trustedOwners) { throw '기존 백업 폴더의 소유자가 관리자 또는 SYSTEM이 아닙니다. 이 폴더의 기록은 신뢰할 수 없습니다.' }
            }
            foreach ($item in @(Get-ChildItem -LiteralPath $store -Force)) {
                if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw '백업 폴더에 예상하지 않은 하위 폴더 또는 연결 파일이 있습니다.' }
                $owner = (Get-Acl -LiteralPath $item.FullName).GetOwner([Security.Principal.SecurityIdentifier]).Value
                if ($owner -notin $trustedOwners) { throw '백업 파일의 소유자를 신뢰할 수 없습니다.' }
            }
            $acl = [Security.AccessControl.DirectorySecurity]::new()
            $acl.SetAccessRuleProtection($true,$false)
            $acl.SetOwner([Security.Principal.SecurityIdentifier]::new('S-1-5-32-544'))
            foreach ($sid in @('S-1-5-18','S-1-5-32-544')) {
                $rule = [Security.AccessControl.FileSystemAccessRule]::new([Security.Principal.SecurityIdentifier]::new($sid),'FullControl','ContainerInherit,ObjectInherit','None','Allow')
                $acl.AddAccessRule($rule)
            }
            Set-Acl -LiteralPath $base -AclObject $acl
            Set-Acl -LiteralPath $store -AclObject $acl
            @{path=$store}
        }
        'set_policy' {
            Assert-Admin
            # Exact compare immediately before the write prevents an intervening
            # local or domain policy refresh from silently being overwritten.
            if ([string](Get-AppLockerPolicy -Local -Xml) -cne [string]$request.expected_local -or
                [string](Get-AppLockerPolicy -Effective -Xml) -cne [string]$request.expected_effective) {
                throw '작업 도중 정책이 변경되었습니다. 상태를 새로고침하세요.'
            }
            With-PolicyFile $request.xml {
                param($file)
                if ($request.expected_operation) {
                    $id = [string]$request.expected_operation
                    if ($id -cnotmatch '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') { throw '잘못된 작업 식별자입니다.' }
                    $store = Join-Path ([Environment]::GetFolderPath('CommonApplicationData')) 'WinTuner\AppControl'
                    $journal = Get-Content -LiteralPath (Join-Path $store 'state.json') -Raw -Encoding UTF8 | ConvertFrom-Json
                    $lease = Get-Content -LiteralPath (Join-Path $store "watchdog-$id.json") -Raw -Encoding UTF8 | ConvertFrom-Json
                    if ($journal.operation_id -cne $id -or $journal.phase -ne 'applying' -or
                        $lease.operation_id -cne $id -or $lease.phase -ne 'armed' -or
                        (Test-Path -LiteralPath (Join-Path $store "watchdog-$id-result.json")) -or
                        [datetimeoffset]::Parse($lease.deadline_utc) -lt [datetimeoffset]::UtcNow.AddSeconds(10)) {
                        throw '자동 복구 기한 또는 작업 기록이 변경되어 차단을 적용하지 않았습니다.'
                    }
                }
                if ([string](Get-AppLockerPolicy -Local -Xml) -cne [string]$request.expected_local -or
                    [string](Get-AppLockerPolicy -Effective -Xml) -cne [string]$request.expected_effective) {
                    throw '정책 쓰기 직전에 외부 변경이 감지되었습니다.'
                }
                Set-AppLockerPolicy -XmlPolicy $file
            }
            @{ok=$true}
        }
        'service' {
            Assert-Admin
            if ([int]$request.start -ne 2) { throw '보호 서비스는 자동 시작 준비만 지원합니다. 차단 해제에는 서비스 설정을 변경하지 않습니다.' }
            $config = Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Services\AppIDSvc'
            if ([int]$config.Start -ne 2) {
                $output = & "$env:windir\System32\sc.exe" config AppIDSvc start= auto 2>&1
                if ($LASTEXITCODE -ne 0) { throw ($output -join "`n") }
            }
            if ($request.run) { Start-Service AppIDSvc }
            @{ok=$true}
        }
        default { throw '지원하지 않는 작업입니다.' }
    }
    @{ok=$true; result=$result} | ConvertTo-Json -Depth 12 -Compress
} catch {
    @{ok=$false; error=$_.Exception.Message} | ConvertTo-Json -Depth 5 -Compress
    exit 1
}
