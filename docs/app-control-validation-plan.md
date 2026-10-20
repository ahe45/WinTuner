# AppLocker 검증 근거와 격리 시험 계획

검토일: 2026-09-09. 이 문서는 조사 결과와 시험 설계이며, 실제 차단·해제 시험의 통과 기록이 아니다. 조사 중 호스트 PC의 정책, 서비스, Windows 기능을 변경하지 않았다.

## 확인한 플랫폼 동작

| 항목 | 확인 결과 | 구현에 미치는 영향 |
| --- | --- | --- |
| Application Identity 서비스 | Windows 10 이후 보호되는 서비스이며 `sc.exe`로 시작 유형을 Manual로 돌릴 수 없다. | 차단 해제를 서비스 중지·시작 유형 원복과 묶으면 안 된다. 정책 복원과 서비스의 잔여 상태를 따로 기록한다. |
| 정책 덮어쓰기 | `Set-AppLockerPolicy`에서 `-Merge`를 생략하면 대상 GP 정책을 덮어쓴다. LDAP 미지정 시 로컬 GP가 대상이다. CSP 정책은 이 명령으로 제어하지 못한다. | 원본 백업과 소유권·동시 변경 검사가 필요하다. MDM 정책까지 지웠다고 주장하면 안 된다. |
| 빈 규칙 모음 | 해당 규칙 모음에 규칙이 전혀 없으면 그 모음의 파일은 허용된다. `NotConfigured`만 설정하고 규칙을 남기면 차단이 해제되는 것은 아니다. | 단순히 모드만 NotConfigured로 바꾸는 복원은 금지한다. 실제 원본 규칙을 복원하고 결과를 다시 조회한다. |
| 적용 시점 | Microsoft는 로컬 장치에서 Enforce rules가 즉시 적용된다고 설명한다. | 재시작이 항상 필요하다는 가정을 두지 않는다. 정책 조회 성공만으로 실행 차단·해제 완료를 표시하지 않는다. |

근거: [서비스 설정](https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/applocker/configure-the-application-identity-service), [Set-AppLockerPolicy](https://learn.microsoft.com/en-us/powershell/module/applocker/set-applockerpolicy?view=windowsserver2025-ps), [규칙과 적용 모드](https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/applocker/working-with-applocker-rules), [규칙 적용](https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/applocker/enforce-applocker-rules).

Windows EXE 규칙은 확장자가 아니라 실제 PE 파일에 적용된다. 기본 규칙에 포함되는 관리자 전체 허용은 명시적인 허용 규칙이며, 모든 사용자 제한 정책에 그대로 넣으면 안 된다. 다만 관리자에게는 정책을 변경할 권한이 있고, AppLocker는 Microsoft가 강한 보안 경계로 보장하는 기능이 아니다. 설치 EXE와 일반 EXE를 완벽하게 구별한다는 보장도 할 수 없다. [EXE 규칙](https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/applocker/executable-rules-in-applocker), [AppLocker 개요](https://learn.microsoft.com/en-us/windows/configuration/lock-down-windows-10-applocker).

기본 적용 범위는 사용자 컨텍스트에서 실행되는 코드다. SYSTEM·서비스 프로세스까지 적용하려면 별도 확장이 필요하며, 이를 무심코 켜면 시스템 동작도 제한할 수 있다. 따라서 서비스에서 실행한 시험 하나로 사용자 실행을 검증했다고 할 수 없다. [규칙 모음 확장](https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/applocker/rule-collection-extensions).

최신 Windows 10/11의 적용 가능 여부는 에디션 이름만으로 판단하면 안 된다. Microsoft는 KB5024351 이후 Windows 10 2004 이상과 Windows 11에서 특정 에디션 제한이 제거됐다고 명시한다. 실제 OS 빌드, API 가용성, 이벤트 및 실행 결과를 함께 확인해야 한다. [지원 조건](https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/applocker/requirements-to-use-applocker).

## 실제 실행 검증 설계

`Test-AppLockerPolicy`는 제공된 정책으로 특정 사용자의 파일 실행 허용 여부를 계산한다. 실제 프로세스를 실행하지 않으므로 서비스·정책 적용 지연·다른 차단 계층까지 검증하는 기능으로 취급하지 않는다. [Test-AppLockerPolicy](https://learn.microsoft.com/en-us/powershell/module/applocker/test-applockerpolicy?view=windowsserver2025-ps).

다음은 검증 설계이며, 실제 차단 경로는 별도 시험 PC 또는 격리 Windows에서 검증해야 한다.

1. 구현한 `app_control_probe.py`는 Windows의 `GetSystemDirectoryW`로 찾은 원본 `whoami.exe`만 복사해 인자 없이 실행한다. PATH에서 프로그램을 찾거나 실제 설치 파일을 실행하지 않는다. 이 명령은 현재 사용자 정보를 출력하고 종료하며 출력 내용은 보고서에 보관하지 않는다. WinTuner 자체 파일을 복사해 쓰면 복구용 허용 해시에 걸리므로 적합하지 않다.
2. 매 시험마다 허용 경로 밖의 새 임시 폴더에 시험 파일을 배치한다. 파일 해시, 정규화 경로, 사용자 SID, 세션, 토큰 상승 상태, 시험 시작 시간 및 직전 이벤트 RecordId를 기록한다. 실행할 파일과 승인한 파일이 같은지 재확인한다.
3. 적용 전에 같은 파일이 정상 생성·실행되고 약속한 코드로 종료되는지 확인한다. 이 단계가 실패하면 새 정책을 적용하지 않는다.
4. 정책 적용 후 파일에 대한 예상 판정이 Denied인지 확인하고 실제 프로세스 생성을 시도한다. Win32 오류 1260은 정책으로 실행을 막았다는 뜻이지만, 다른 정책의 영향일 수 있다. 해당 경로·SID와 시험 이후 RecordId가 일치하는 AppLocker 8004 이벤트를 함께 확인한다. 일반 Access denied, 파일 부재, DLL 로드 오류, 백신 차단, 시간 초과를 성공으로 처리하지 않는다.
5. 허용 대상도 실행해 본다. WinTuner 재실행과 Windows 복원 도구 실행이 가능해야 한다. 한 번 실행 중인 프로세스가 살아 있다는 사실은 재실행 가능성의 증거가 아니다.
6. 해제 시 같은 파일의 프로세스가 다시 생성되고 약속한 코드로 종료되는지 확인한다. 이미 실행 중인 파일만 관찰해서는 안 된다. 정책 복원 성공과 실행 복원 성공을 구분해 기록한다.
7. 상태 확인 때 증거를 갱신한다. 이전 성공 결과를 영구히 재사용하지 않는다. 오류·지연·권한 부족 상태에서는 '검증되지 않음'으로 표시하고 복원 기능을 사용할 수 있게 유지한다.

구현은 `.exe`와 `.com` 모두 검사하며 실제 허용은 종료 코드 0, 실제 차단은 Win32 1260과 대응 8004 이벤트를 요구한다. 이벤트 도착이 늦으면 같은 파일·시작 시각에 한해 최대 3회 확인한다. 허용 해제 검증에는 차단 이벤트를 요구하지 않는다. AuditOnly 정책의 예상 판정은 Denied일 수 있으므로 이때는 실제 실행 성공으로 판단한다. 예상 정책이 Windows 서명 프로그램을 경로와 무관하게 허용하는 등 시험 파일을 허용하면 차단 검증은 성공할 수 없다. 이것은 안전한 미확인 결과이며, 정책에 맞는 다른 무해한 시험 파일이 필요하다.

임시 디렉터리는 Python 3.13 이상의 `mkdtemp`가 사용한다. Windows에서 생성 모드 `0o700`은 현재 사용자와 관리자만 접근하는 ACL을 적용한다. 이전 Python 버전에서는 이 검증을 수행하지 않는다. [Python 디렉터리 생성](https://docs.python.org/3.14/library/os.html#os.mkdir).

1260의 정의: [Win32 오류 코드](https://learn.microsoft.com/en-us/windows/win32/debug/system-error-codes--1000-1299-). AppLocker 이벤트: 8000은 정책 변환 오류, 8001은 정책 적용, 8004는 EXE/DLL 차단, 8007은 MSI/스크립트 차단, 8008은 구성 요소 미지원, 8027은 EXE 적용 중 Appx 규칙 부재를 뜻한다. 8001만으로 개별 EXE의 실제 차단을 증명하지 않는다. [이벤트 설명](https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/applocker/using-event-viewer-with-applocker).

MSI는 별도 규칙 모음이므로 EXE 시험으로 MSI 실행 차단까지 검증했다고 표시하면 안 된다. 격리 VM에서 알려진 최소 MSI fixture를 만들고, 정상 경로에서는 고유한 조기 종료 조건에 도달하며, 차단 경로에서는 해당 파일의 8007 이벤트가 생기는지 확인한다. 이 MSI가 설치 트랜잭션·파일·서비스·제품 등록을 남기지 않는 것도 먼저 검증한다. 호스트에서 출처가 불명확한 실제 설치 파일을 실행해 검증하지 않는다.

## 이 호스트에서 가능한 격리 시험

읽기 전용 조사 결과:

- `WindowsSandbox.exe`, `vmcompute.exe`, `Get-VM`, VirtualBox 및 VMware 실행 도구를 찾지 못했다.
- `Containers-DisposableClientVM`, `Microsoft-Hyper-V-All`, `VirtualMachinePlatform`은 `Win32_OptionalFeature.InstallState = 2`였다.
- `HypervisorPresent = True`였으나, 이것만으로 조작 가능한 시험 VM이 있다는 뜻은 아니다.
- 따라서 이 조사에서 사용할 수 있는 로컬 격리 Windows 시험 환경은 확인되지 않았다. 기능 활성화, 가상화 소프트웨어 설치, 재부팅은 수행하지 않았다.

현재는 순수 정책 생성/복원 오류 주입 시험, 네이티브 정책 예상 판정, UI 동작, 빌드된 EXE 시작 검증을 호스트 정책 변경 없이 수행할 수 있다. 이것은 실제 차단 ON/OFF와 재부팅 후 복구 검증을 대체하지 않는다.

추가로 현재 호스트의 기존 정책을 그대로 둔 실제 허용 검증은 수행했다. 복사된 `whoami.exe`와 `.com`이 모두 종료 코드 0으로 완료됐고, 전후 로컬·유효 정책 및 서비스 상태/시작 유형/지연 시작 값이 같았다. `test_app_control_probe.py`의 17개 시험은 일반 접근 거부, 이벤트 부재·지연, AuditOnly 예상 판정, 실행 성공, 시간 초과, 일부 확장자만 차단, SYSTEM 컨텍스트, 파일 부재 등의 거짓 성공을 검사한다. 차단 정책을 이 호스트에 새로 적용하지 않았으므로 이 결과를 실제 차단·복원 통과로 표현하지 않는다.

2026-09-09 19:12 KST 무렵 원래 신고된 `ALZip1237.exe`도 실행하지 않고 로그만 조사했다. 최근 24시간의 EXE/DLL 8002·8003·8004 이벤트를 최대 10,000개로 조회했으며 실제 993개가 반환됐다. 일치 기록은 없었고 보관된 기록은 약 19:08 이후에 한정됐다. 로그는 약 1MiB의 순환 보관 설정이었다. 따라서 원래 실행 시점의 기록으로 원인을 확정할 수 없으며, 관리자 권한·캐시·특정 허용 규칙이 원인이었다고 단정하지 않는다.

격리 환경이 제공되면 우선 원복 스냅샷이 있는 Windows VM을 사용한다. 호스트 원본 폴더는 읽기 전용으로 전달하고, 시험 대상과 정책은 게스트 내부 복사본만 사용한다. 결과를 추출할 별도 빈 폴더 외에는 쓰기 공유를 만들지 않는다. Windows Sandbox는 일회성 연속 적용·해제 시험에 사용할 수 있지만, 계정·재부팅·장기 잔류 상태를 검사하려면 스냅샷 가능한 VM이 더 적합하다. Sandbox에서는 네트워크와 불필요한 공유를 끄는 구성이 가능하다. [Sandbox 구성](https://learn.microsoft.com/en-us/windows/security/application-security/application-isolation/windows-sandbox/windows-sandbox-configure-using-wsb-file).

## 격리 VM 필수 시험표

| 시나리오 | 통과 조건 |
| --- | --- |
| 관리자만 있는 PC | 관리자 일반 토큰·상승 토큰으로 Downloads의 시험 EXE 실행이 제한된다. |
| 일반 사용자 및 이후 만든 사용자 | 계정별로 같은 차단 결과가 나온다. 신규 계정에 별도 수동 등록이 필요하지 않다. |
| 위치 및 이름 변경 | Downloads, Desktop, Temp, 새 폴더, 별도 드라이브와 `.com` 변경을 시험한다. 제품이 명시한 범위대로 판정된다. |
| 정상 프로그램 | Windows 셸, 기본 앱, 사용 중인 프로그램, WinTuner와 복원 도구를 새 프로세스로 실행할 수 있다. |
| 켜기→끄기 반복 | 최소 5회 같은 결과, 잔류 차단 없음, 이전 정책 보존, 서비스 Manual 복원 시도 없음. |
| WinTuner 비정상 종료 | 정책 쓰기 전/직후/상태 파일 기록 직전 종료를 각각 주입한다. 복구 경로가 유지되고 재진입 복원이 가능하다. |
| 파일·권한 문제 | 백업 쓰기 실패, 상태 파일 손상, 복원 도구 소실, 해시 변경에서 거짓 성공이 없어야 한다. |
| 외부 정책 변경 | 다른 관리자가 만든 규칙을 조용히 덮어쓰지 않고 소유 정책만 다룬다. |
| 지연 및 실패 | 서비스 시작 실패, 예상 판정 성공 후 실제 실행 허용, 이벤트 조회 실패, 복원 실행 실패를 각각 구분한다. |
| 재부팅 | 켠 상태 재부팅 후 제한·복구 도구 실행, 끈 상태 재부팅 후 제한 부재를 확인한다. |
| 배포 파일 | 소스 실행뿐 아니라 배포할 최종 EXE 해시 그대로 동일 시험을 통과한다. |

완료 기록에는 OS 빌드, 실행 파일 해시, 사용자·토큰 유형, 로컬/유효 정책 전후 사본, 실행 종료 코드/Win32 오류, 대응 이벤트와 복원 결과를 남긴다. '다운로드 폴더의 특정 시험 파일 차단을 확인했다'와 '임의 설치를 모든 방법으로 방지한다'는 서로 다른 주장이다. 이 기능의 보장은 시험한 정책 범위와 실행 방식까지만 표시한다.
