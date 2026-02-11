# -*- coding: utf-8 -*-
"""
WinTuner_single.py
- 파트 구분: [유틸] [기능] [GUI] [로그]
- 이미지의 기능 라벨과 1:1로 매칭되는 주석 헤더를 각 기능에 부여
- '적용 실행' 시 체크박스 상태값 저장/불러오기 (ui_prefs.json)
- [NEW] 프로그램 실행 시 현재 실행 파일/프로세스를 Windows Defender 예외에 자동 등록
"""

import os, sys, subprocess, ctypes, traceback, threading, queue, ipaddress, re, json
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
import datetime

# ============================================================================
# [유틸] 공용 함수 / 관리자 권한 / 외부 도구 실행
# ============================================================================

def get_app_dir():
    """실행 파일(동결 상태)이면 exe 폴더, 아니면 .py 파일 폴더 반환"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

def resource_path(rel_path: str) -> str:
    """
    PyInstaller onefile/onedir + 소스 실행 모두 호환되는 리소스 경로.
    우선순위: sys._MEIPASS → 실행 폴더(get_app_dir)
    """
    base = getattr(sys, "_MEIPASS", None)
    if base:
        cand = os.path.join(base, rel_path)
        if os.path.exists(cand):
            return cand
    return os.path.join(get_app_dir(), rel_path)

def run_wub_exe(log_fn=None):
    """
    [유틸] 윈도우 업데이트 설정 도구 실행 (GUI의 '설정 도구 실행' 버튼과 매칭)
    """
    try:
        app_dir = get_app_dir()
        wub_path = os.path.join(app_dir, 'data', 'Wub', 'Wub_x64.exe')

        if not os.path.exists(wub_path):
            msg = f'Wub_x64.exe를 찾을 수 없습니다: {wub_path}'
            if log_fn:
                try:
                    log_fn(f'[WARN] {msg}')
                except Exception:
                    pass
            return False, msg

        subprocess.Popen([wub_path], shell=False)
        if log_fn:
            try:
                log_fn(f'[OK] Wub 실행: {wub_path}')
            except Exception:
                pass
        return True, wub_path
    except Exception as e:
        msg = f'Wub 실행 실패: {e}'
        if log_fn:
            try:
                log_fn(f'[WARN] {msg}')
            except Exception:
                pass
        return False, msg


# -------------------------- 권한 상승 --------------------------
def _is_windows_admin() -> bool:
    try:
        return (os.name == "nt") and bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _app_base_dir() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _should_elevate() -> bool:
    return (os.environ.get("WINTUNER_ADMIN", "0").strip() == "1") or ("--admin" in sys.argv)


def ensure_admin_or_relaunch() -> None:
    """
    Windows에서만 관리자 권한이 아니면 UAC(run as admin)로 재실행 후 현재 프로세스 종료.
    - 사용자 UAC 취소 시 현재 권한으로 계속 진행.
    - 무한 재실행 방지 플래그: --elevated
    """
    if os.name != "nt":
        return
    if _is_windows_admin():
        return
    if "--elevated" in sys.argv:
        return

    try:
        if getattr(sys, "frozen", False):
            exe = os.path.abspath(sys.executable)
            args = [a for a in sys.argv[1:] if a != "--elevated"] + ["--elevated"]
            params = subprocess.list2cmdline(args)
        else:
            exe = os.path.abspath(sys.executable)
            script = os.path.join(_app_base_dir(), "main.py")
            args = [script] + [a for a in sys.argv[1:] if a != "--elevated"] + ["--elevated"]
            params = subprocess.list2cmdline(args)

        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1)
        if rc <= 32:
            return

        raise SystemExit(0)
    except SystemExit:
        raise
    except Exception:
        return


# -------------------------- 공용 실행/레지스트리 헬퍼 --------------------------
def run(cmd: str, check: bool = True):
    cp = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if check and cp.returncode != 0:
        raise subprocess.CalledProcessError(cp.returncode, cmd, cp.stdout, cp.stderr)
    return cp


def _set_reg_dword(hive, path, name, value, force_64=False):
    import winreg
    access = winreg.KEY_WRITE
    try:
        KEY_WOW64_64KEY = 0x0100
        if force_64:
            access |= KEY_WOW64_64KEY
    except Exception:
        pass
    key = winreg.CreateKeyEx(hive, path, 0, access)
    try:
        winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, int(value))
    finally:
        winreg.CloseKey(key)


# -------------------------- [NEW] Defender 예외 등록 --------------------------
def ensure_defender_exclusions(exe_path: str, app_dir: str, include_folder: bool = False) -> (bool, str):
    """
    PowerShell을 호출해 Defender 예외를 추가한다.
    - 파일 경로(ExclusionPath) + 프로세스(ExclusionProcess)를 기본 적용
    - include_folder=True면 앱 폴더 전체도 ExclusionPath로 추가
    반환: (성공여부, 메시지)
    """
    try:
        if not exe_path or not os.path.exists(exe_path):
            return False, f"대상 실행 파일을 찾을 수 없음: {exe_path}"

        ps_parts = [
            "Try {",
            f"  if (Test-Path -LiteralPath '{exe_path}') {{",
            f"    Add-MpPreference -ExclusionPath '{exe_path}' -ErrorAction SilentlyContinue;",
            f"    Add-MpPreference -ExclusionProcess '{exe_path}' -ErrorAction SilentlyContinue;",
            "  }"
        ]
        if include_folder and app_dir and os.path.isdir(app_dir):
            ps_parts.append(
                f"  Add-MpPreference -ExclusionPath '{app_dir}' -ErrorAction SilentlyContinue;"
            )
        ps_parts.append("  Write-Host '[OK] Defender exclusions ensured.'; exit 0 }")
        ps_parts.append("Catch { Write-Error $_; exit 1 }")

        # PowerShell 창 숨기기 설정
        creationflags = 0
        startupinfo = None
        if os.name == "nt":
            # 콘솔창 숨김
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            if hasattr(subprocess, "CREATE_NO_WINDOW"):
                creationflags |= subprocess.CREATE_NO_WINDOW

        cp = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", " ".join(ps_parts)],
            shell=False,
            capture_output=True,
            text=True,
            startupinfo=startupinfo,
            creationflags=creationflags,
        )

        if cp.returncode == 0:
            return True, (cp.stdout or "[OK]").strip()

        msg = (cp.stderr or cp.stdout or "").strip()
        if not msg:
            msg = "Unknown error"
        return False, msg

    except Exception as e:
        return False, f"예외 처리 중 오류: {e}"

# ============================================================================
# [기능] 실제 시스템 변경 로직 (체크박스와 1:1 매칭)
# ============================================================================

# --- 기능: 윈도우 탐색기(Explorer) 재시작 -----------------------------------
def restart_explorer():
    """[기능] '윈도우 탐색기(Explorer) 재시작'"""
    try:
        run("taskkill /f /im explorer.exe", check=False)
    finally:
        run("start explorer", check=False)


# --- 기능: 마스터 볼륨 0 (음소거) -------------------------------------------
def set_master_volume_zero():
    """[기능] '마스터 볼륨 0 (음소거)' - APPCOMMAND로 볼륨 다운 20회"""
    HWND_BROADCAST = 0xFFFF
    WM_APPCOMMAND = 0x0319
    APPCOMMAND_VOLUME_DOWN = 0x0009
    SMTO_NORMAL = 0x0000

    def _send(cmd):
        lparam = (cmd << 16)
        ctypes.windll.user32.SendMessageTimeoutW(
            HWND_BROADCAST, WM_APPCOMMAND, 0, lparam, SMTO_NORMAL, 1, None
        )

    for _ in range(20):
        _send(APPCOMMAND_VOLUME_DOWN)


# --- 기능: 전체 알림 끄기 ----------------------------------------------------
def disable_global_toasts():
    """[기능] '전체 알림 끄기' - PushNotifications/ToastEnabled = 0"""
    import winreg
    try:
        _set_reg_dword(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\PushNotifications",
            "ToastEnabled",
            0,
        )
    except Exception:
        pass


# --- 기능: 화면 자동 꺼짐 / 덮개 동작 끄기 -----------------------------------
def configure_power_settings():
    """[기능] '화면 자동 꺼짐 / 덮개 동작 끄기' - powercfg 일괄 적용"""
    run("powercfg /change monitor-timeout-ac 0", check=False)
    run("powercfg /change monitor-timeout-dc 0", check=False)
    run("powercfg /change standby-timeout-ac 0", check=False)
    run("powercfg /change standby-timeout-dc 0", check=False)
    run("powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS SBUTTONACTION 0", check=False)
    run("powercfg /setdcvalueindex SCHEME_CURRENT SUB_BUTTONS SBUTTONACTION 0", check=False)
    run("powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0", check=False)
    run("powercfg /setdcvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0", check=False)
    run("powercfg /setactive SCHEME_CURRENT", check=False)

# --- 기능: 화면 꺼짐 스케줄 (작업 스케줄러 기반) -------------------------
TASK_MONITOR_ON_NAME = "WinTuner_Monitor_1min"
TASK_MONITOR_WAKE_NAME = "WinTuner_Monitor_Wake"
TASK_MONITOR_OFF_NAME = "WinTuner_Monitor_Reset"
TASK_MONITOR_CLEAN_NAME = "WinTuner_Monitor_Cleanup"

def _normalize_hhmm(s: str) -> str:
    """
    '23:00' 같은 HH:MM 문자열을 검증/정규화해서 'HH:MM' 형태로 반환
    """
    m = re.match(r"^(\d{1,2}):(\d{2})$", s.strip())
    if not m:
        raise ValueError(f"시간 형식이 잘못되었습니다: {s} (예: 23:00)")
    h = int(m.group(1))
    mi = int(m.group(2))
    if not (0 <= h <= 23 and 0 <= mi <= 59):
        raise ValueError(f"시간 범위가 잘못되었습니다: {s}")
    return f"{h:02d}:{mi:02d}"


def create_monitor_tasks(start_hhmm: str, end_hhmm: str,
                         night_timeout: int = 1,
                         day_timeout: int = 0,
                         delete_at: str | None = None):

    """
    모니터 타임아웃:
    - start_hhmm 시각에 PC의 모니터 자동꺼짐 시간을 1분으로 설정하고,
    - end_hhmm 시각에 자동으로 모니터 자동꺼짐 시간을 없애면서 화면을 깨어나게 하는 작업 스케줄러에 2개 작업을 등록.
    - delete_at 일시에 등록된 스케줄러 3개를 모두 삭제
    """
    start_hhmm = _normalize_hhmm(start_hhmm)
    end_hhmm = _normalize_hhmm(end_hhmm)

    # 1) 화면 꺼짐 시간 1분으로 설정
    cmd_sleep = (
        f'schtasks /Create /F '
        f'/TN "{TASK_MONITOR_ON_NAME}" '
        f'/SC DAILY /ST {start_hhmm} /RL HIGHEST '
        f'/TR "powercfg /x /monitor-timeout-ac {night_timeout}"'
    )

    # 2) 깨우기 작업 (end_hhmm에 실행 → WakeToRun 으로 절전에서 깨움)
    ps_wake_cmd = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "[System.Windows.Forms.SendKeys]::SendWait('{F15}'); "
        "Start-Sleep -Seconds 5; "
        "[System.Windows.Forms.SendKeys]::SendWait('{F15}');"
    )
    cmd_wake = (
        f'schtasks /Create /F '
        f'/TN "{TASK_MONITOR_WAKE_NAME}" '
        f'/SC DAILY /ST {end_hhmm} /RL HIGHEST '
        f'/TR "powershell -NoProfile -WindowStyle Hidden -Command \\"{ps_wake_cmd}\\""'
    )

    # 3) 화면 꺼짐 시간 0분(해제)으로 설정
    cmd_off = (
        f'schtasks /Create /F '
        f'/TN "{TASK_MONITOR_OFF_NAME}" '
        f'/SC DAILY /ST {end_hhmm} /RL HIGHEST '
        f'/TR "powercfg /x /monitor-timeout-ac {day_timeout}"'
    )

    run(cmd_sleep, check=True)
    run(cmd_wake, check=True)
    run(cmd_off, check=True)

    # 깨우기 작업에 '이 작업을 실행하기 위해 절전 모드 종료' 옵션 활성화
    _enable_task_wake_to_run(TASK_MONITOR_WAKE_NAME)

    if delete_at:
        schedule_monitor_tasks_auto_delete(delete_at)

def delete_monitor_tasks():
    """
    화면 꺼짐 스케줄 작업 삭제 (있으면 삭제, 없어도 조용히 넘어감)
    """
    run(f'schtasks /Delete /TN "{TASK_MONITOR_ON_NAME}" /F', check=False)
    run(f'schtasks /Delete /TN "{TASK_MONITOR_WAKE_NAME}" /F', check=False)
    run(f'schtasks /Delete /TN "{TASK_MONITOR_OFF_NAME}" /F', check=False)
    run(f'schtasks /Delete /TN "{TASK_MONITOR_CLEAN_NAME}" /F', check=False)

def is_monitor_tasks_enabled() -> bool:
    """
    현재 PC에서 이 기능이 켜져 있는지 (두 작업이 모두 존재하는지)
    """
    cp1 = run(f'schtasks /Query /TN "{TASK_MONITOR_ON_NAME}"', check=False)
    if cp1.returncode != 0:
        return False
    cp2 = run(f'schtasks /Query /TN "{TASK_MONITOR_WAKE_NAME}"', check=False)
    if cp2.returncode != 0:
        return False
    cp3 = run(f'schtasks /Query /TN "{TASK_MONITOR_OFF_NAME}"', check=False)
    return cp3.returncode == 0

def _enable_task_wake_to_run(task_name: str):
    """
    지정한 작업(TaskName)에 대해 'Wake the computer to run this task'
    (= 이 작업을 실행하기 위해 절전 모드 종료) 옵션을 켜준다.
    PowerShell ScheduledTasks 모듈을 사용.
    """
    ps_cmd = (
        f"$t = Get-ScheduledTask -TaskName '{task_name}' -ErrorAction SilentlyContinue; "
        "if ($t -ne $null) { "
        "  $t.Settings.WakeToRun = $true; "
        "  Set-ScheduledTask -InputObject $t "
        "}"
    )
    # 실패해도 앱이 죽지는 않게 check=False
    run(f'powershell -NoProfile -Command "{ps_cmd}"', check=False)

def _enable_task_start(task_name: str, start_at: str | None = None):
    if start_at:
        # start_at 을 그대로 StartBoundary 로 덮어쓰고, 그 값을 DateTime으로 사용
        start_snippet = (
            f"  $tr.StartBoundary = '{start_at}'; "
            f"  $start = [datetime]'{start_at}'; "
        )
    else:
        # 기존 트리거의 StartBoundary 를 기준으로 EndBoundary 계산
        start_snippet = (
            "  $start = [datetime]$tr.StartBoundary; "
        )

    ps_cmd = (
        f"$t = Get-ScheduledTask -TaskName '{task_name}' -ErrorAction SilentlyContinue; "
        "if ($t -ne $null -and $t.Triggers.Count -gt 0) { "
        "  $tr = $t.Triggers[0]; "
        f"{start_snippet}"
        "  $tr.EndBoundary = $start.AddYears(1).ToString('s'); "
        "  $t.Triggers[0] = $tr; "
        "  $t.Settings.StartWhenAvailable = $true; "
        "  $t.Settings.DisallowStartIfOnBatteries = $false; "
        "  $t.Settings.StopIfGoingOnBatteries = $false; "
        "  Set-ScheduledTask -InputObject $t "
        "}"
    )

    # 실패해도 프로그램이 죽지는 않게 check=False
    run(f'powershell -NoProfile -Command "{ps_cmd}"', check=False)

def schedule_monitor_tasks_auto_delete(delete_at: str):
    """
    [기능] 화면 꺼짐 스케줄러 3개를 지정된 일시에 자동 삭제하는
    '청소용' 스케줄러(TASK_MONITOR_CLEAN_NAME)를 생성한다.
    """
    if not delete_at:
        return

    try:
        dt = datetime.datetime.strptime(delete_at.strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        # 형식이 잘못되면 그냥 예외를 던져서 상위에서 [WARN] 로그 찍히게 함
        raise ValueError("delete_at 형식은 'YYYY-MM-DD HH:MM' 이어야 합니다.")

    delete_cmd = (
        "cmd.exe /c "
        f"schtasks /Delete /TN {TASK_MONITOR_ON_NAME} /F & "
        f"schtasks /Delete /TN {TASK_MONITOR_WAKE_NAME} /F & "
        f"schtasks /Delete /TN {TASK_MONITOR_OFF_NAME} /F & "
        f"schtasks /Delete /TN {TASK_MONITOR_CLEAN_NAME} /F"
    )

    cmd_cleanup = (
        f'schtasks /Create /F '
        f'/TN "{TASK_MONITOR_CLEAN_NAME}" '
        f'/SC ONLOGON /RL HIGHEST '
        f'/TR "{delete_cmd}"'
    )

    # 실제 스케줄러 등록
    run(cmd_cleanup, check=True)

    dt = datetime.datetime.strptime(delete_at.strip(), "%Y-%m-%d %H:%M")
    start_iso = dt.strftime("%Y-%m-%dT%H:%M:%S")
    
    # cleanup 트리거에 활성화/만료 시간 등록
    _enable_task_start(TASK_MONITOR_CLEAN_NAME, start_iso)

# --- 기능: 디스플레이 배율 100% ----------------------------------------------
def set_display_scale_100():
    """
    [기능] '디스플레이 배율 100%'
    - 현재 사용자 계정의 DPI를 96(LogPixels=96)으로 강제
    - 대부분 로그오프/로그온 또는 재부팅 후 반영 (GUI에서 재부팅 팝업 조건으로 사용)
    """
    import winreg
    try:
        desk_path = r"Control Panel\Desktop"
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, desk_path, 0, winreg.KEY_SET_VALUE)
        winreg.SetValueEx(key, "Win8DpiScaling", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, "LogPixels", 0, winreg.REG_DWORD, 96)
        try:
            winreg.SetValueEx(key, "DesktopDPIOverride", 0, winreg.REG_DWORD, 0)
        except Exception:
            pass
        winreg.CloseKey(key)
    except Exception as e:
        raise e


# --- 기능: 바탕화면 배경 설정 (단색 / 검정) -----------------------------------
def set_wallpaper_to_solid_black():
    """[기능] '바탕화면 배경 설정 (단색 / 검정)'"""
    import winreg
    import ctypes

    # 배경색 (RGB → "0 0 0")
    key_path = r"Control Panel\Colors"
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE)
        winreg.SetValueEx(key, "Background", 0, winreg.REG_SZ, "0 0 0")
        winreg.CloseKey(key)
    except Exception:
        pass

    # 단색 스타일
    try:
        desk_path = r"Control Panel\Desktop"
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, desk_path, 0, winreg.KEY_SET_VALUE)
        winreg.SetValueEx(key, "Wallpaper", 0, winreg.REG_SZ, "")
        winreg.SetValueEx(key, "WallpaperStyle", 0, winreg.REG_SZ, "0")
        winreg.SetValueEx(key, "TileWallpaper", 0, winreg.REG_SZ, "0")
        winreg.CloseKey(key)
    except Exception:
        pass

    # 바탕화면 새로고침
    ctypes.windll.user32.SystemParametersInfoW(20, 0, "", 3)


# --- 기능: 바탕화면 기본 아이콘 숨김, 파일 및 폴더 삭제 ------------------------------------------
def hide_desktop_icons():
    """[기능] '바탕화면 기본 아이콘 숨김' + 바탕화면 파일/폴더 전체 삭제"""
    import winreg
    import os
    from pathlib import Path
    import shutil

    # 1) 기본 아이콘 숨김
    base = r"Software\Microsoft\Windows\CurrentVersion\Explorer\HideDesktopIcons"
    subkeys = ("ClassicStartMenu", "NewStartPanel")
    clsids = (
        "{20D04FE0-3AEA-1069-A2D8-08002B30309D}",  # 내 PC
        "{59031a47-3f72-44a7-89c5-5595fe6b30ee}",  # 사용자 폴더
        "{F02C1A0D-BE21-4350-88B0-7367FC96EF3C}",  # 네트워크
        "{645FF040-5081-101B-9F08-00AA002F954E}",  # 휴지통
        "{5399E694-6CE5-4D6C-8FCE-1D8870FDCBA0}",  # 제어판
    )
    for sk in subkeys:
        key_path = base + "\\" + sk
        key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path)
        try:
            for cid in clsids:
                _set_reg_dword(winreg.HKEY_CURRENT_USER, key_path, cid, 1)
        finally:
            winreg.CloseKey(key)

    # 2) 바탕화면 실제 파일/폴더 전체 삭제 (user + public)
    try:
        desktop_dirs = []

        # 현재 사용자 바탕화면
        user_desktop = Path(os.path.join(os.path.expanduser("~"), "Desktop"))
        desktop_dirs.append(user_desktop)

        # 공용(모든 사용자) 바탕화면
        public_root = os.environ.get("PUBLIC")
        if public_root:
            public_desktop = Path(os.path.join(public_root, "Desktop"))
            desktop_dirs.append(public_desktop)

        for d in desktop_dirs:
            if not d.exists():
                continue

            for entry in d.iterdir():
                try:
                    if entry.is_dir():
                        # 폴더 통째로 삭제
                        shutil.rmtree(entry, ignore_errors=True)
                    else:
                        # 파일(바로가기, 문서, 이미지 등 포함) 삭제
                        entry.unlink()
                except Exception:
                    # 개별 항목 삭제 실패는 무시
                    pass
    except Exception:
        # 전체 과정 실패해도 프로그램이 죽지 않도록 방어
        pass

    # 3) 즉시 반영 시도 (기존 코드)
    try:
        HWND_BROADCAST = 0xFFFF
        WM_SETTINGCHANGE = 0x1A
        SMTO_NORMAL = 0x0000
        ctypes.windll.user32.SendMessageTimeoutW(
            HWND_BROADCAST, WM_SETTINGCHANGE, 0, "ShellState", SMTO_NORMAL, 2000, None
        )
        SHCNE_ASSOCCHANGED = 0x08000000
        SHCNF_IDLIST = 0x0000
        ctypes.windll.shell32.SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, None, None)
    except Exception:
        pass

# --- 기능: 작업표시줄 검색/뉴스(위젯)/작업 보기 숨김 ---------------------------
def taskbar_hide_search_news_widgets_taskview_enforced():
    """[기능] '작업표시줄 검색 / 뉴스(위젯) / 작업 보기 숨김'"""
    import winreg

    def safe_set(hive, path, name, value, force_64=False):
        try:
            _set_reg_dword(hive, path, name, value, force_64=force_64)
        except Exception:
            pass

    safe_set(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
        "ShowTaskViewButton",
        0,
    )
    sp = r"Software\Microsoft\Windows\CurrentVersion\Search"
    safe_set(winreg.HKEY_CURRENT_USER, sp, "SearchboxTaskbarMode", 0)
    safe_set(winreg.HKEY_CURRENT_USER, sp, "SearchOnTaskbarMode", 0)
    safe_set(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
        "TaskbarDa",
        0,
    )
    safe_set(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Feeds",
        "ShellFeedsTaskbarViewMode",
        2,
    )
    safe_set(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Feeds",
        "ShellFeedsTaskbarOpenOnHover",
        0,
    )
    safe_set(
        winreg.HKEY_CURRENT_USER,
        r"Software\Policies\Microsoft\Windows\Windows Feeds",
        "EnableFeeds",
        0,
    )
    safe_set(
        winreg.HKEY_LOCAL_MACHINE,
        r"SOFTWARE\Policies\Microsoft\Windows\Windows Feeds",
        "EnableFeeds",
        0,
        force_64=True,
    )

    try:
        HWND_BROADCAST = 0xFFFF
        WM_SETTINGCHANGE = 0x1A
        SMTO_NORMAL = 0x0000
        for param in ("TraySettings", "Policy", "ShellState"):
            ctypes.windll.user32.SendMessageTimeoutW(
                HWND_BROADCAST, WM_SETTINGCHANGE, 0, param, SMTO_NORMAL, 2000, None
            )
        SHCNE_ASSOCCHANGED = 0x08000000
        SHCNF_IDLIST = 0x0000
        ctypes.windll.shell32.SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, None, None)
    except Exception:
        pass


def taskbar_tweaks():
    """[기능] 작업표시줄 관련 통합 호출 (현재 1개 기능만 래핑)"""
    taskbar_hide_search_news_widgets_taskview_enforced()



def get_chromium_default_dir() -> str:
    """현재 사용자 Chromium Default 프로필 경로 반환"""
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        home = os.path.expanduser("~")
        local = os.path.join(home, "AppData", "Local")
    return os.path.join(local, "Chromium", "User Data", "Default")

def chromium_disable_autofill():
    """
    WinTuner.exe 폴더의 data\sub\chromium 폴더 전체(하위 폴더 포함)를
    Chromium Default 폴더로 복사/덮어쓰기 (기존 파일 백업 없음)
    """
    import os
    import shutil

    app_dir = get_app_dir()
    src_root = os.path.join(app_dir, "data", "sub", "chromium")

    if not os.path.isdir(src_root):
        raise FileNotFoundError(f"원본 폴더가 없습니다: {src_root}")

    dst_root = get_chromium_default_dir()
    os.makedirs(dst_root, exist_ok=True)

    # data\sub\chromium 폴더 전체를 순회
    for root, dirs, files in os.walk(src_root):
        # src_root 기준 상대 경로
        rel_path = os.path.relpath(root, src_root)
        if rel_path == ".":
            dst_dir = dst_root
        else:
            dst_dir = os.path.join(dst_root, rel_path)

        os.makedirs(dst_dir, exist_ok=True)

        for name in files:
            src_file = os.path.join(root, name)
            dst_file = os.path.join(dst_dir, name)
            shutil.copy2(src_file, dst_file)

    return True

def get_chrome_default_dir() -> str:
    """현재 사용자 Chrome Default 프로필 경로 반환"""
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        home = os.path.expanduser("~")
        local = os.path.join(home, "AppData", "Local")
    # 예: C:\Users\user\AppData\Local\Google\Chrome\User Data\Default
    return os.path.join(local, "Google", "Chrome", "User Data", "Default")

def chrome_disable_autofill():
    """
    WinTuner.exe 폴더의 data\sub\chrome 폴더 전체(하위 폴더 포함)를
    Chrome Default 폴더로 복사/덮어쓰기 (기존 파일 백업 없음)
    """
    import os
    import shutil

    app_dir = get_app_dir()
    # 새 구조: <실행 폴더>\data\sub\chrome\
    src_root = os.path.join(app_dir, "data", "sub", "chrome")

    if not os.path.isdir(src_root):
        raise FileNotFoundError(f"원본 폴더가 없습니다: {src_root}")

    dst_root = get_chrome_default_dir()
    os.makedirs(dst_root, exist_ok=True)

    # data\sub\chrome 폴더 전체를 순회
    for root, dirs, files in os.walk(src_root):
        # src_root 기준 상대 경로
        rel_path = os.path.relpath(root, src_root)
        if rel_path == ".":
            dst_dir = dst_root
        else:
            dst_dir = os.path.join(dst_root, rel_path)

        os.makedirs(dst_dir, exist_ok=True)

        for name in files:
            src_file = os.path.join(root, name)
            dst_file = os.path.join(dst_dir, name)
            # 기존 있으면 그냥 덮어쓰기
            shutil.copy2(src_file, dst_file)

    return True

def taskbar_unpin_all():
    """
    작업표시줄 핀 고정 아이콘 전체 삭제
    """
    import shutil, winreg
    appdata = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
    pinned_root = os.path.join(appdata, "Microsoft", "Internet Explorer", "Quick Launch", "User Pinned")
    taskbar_dir = os.path.join(pinned_root, "TaskBar")
    implicit_dir = os.path.join(pinned_root, "ImplicitAppShortcuts")

    # explorer 종료
    run("taskkill /f /im explorer.exe", check=False)

    # 폴더 정리
    for d in (taskbar_dir, implicit_dir):
        if os.path.isdir(d):
            for name in os.listdir(d):
                pth = os.path.join(d, name)
                try:
                    if os.path.isfile(pth):
                        os.remove(pth)
                    else:
                        shutil.rmtree(pth, ignore_errors=True)
                except Exception:
                    pass

    # 레지스트리 삭제
    try:
        base = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Taskband"
        def delete_tree(hive, subkey):
            try:
                with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ | 0x0100) as k:
                    i = 0
                    while True:
                        try:
                            child = winreg.EnumKey(k, i)
                            i += 1
                            delete_tree(hive, subkey + "\\" + child)
                        except OSError:
                            break
            except OSError:
                return
            try:
                winreg.DeleteKey(hive, subkey)
            except OSError:
                pass
        delete_tree(winreg.HKEY_CURRENT_USER, base)
    except Exception:
        pass

    # explorer 재시작
    run("start explorer", check=False)

def copy_copy_folder_to(dest_dir: str):
    """
    WinTuner.exe 폴더의 'copy' 폴더 내용을 선택한 경로로 덮어쓰기 복사
    """
    import shutil
    app_dir = get_app_dir()
    src_root = os.path.join(app_dir, "copy")
    if not os.path.isdir(src_root):
        raise FileNotFoundError(f"'copy' 폴더를 찾을 수 없습니다: {src_root}")
    if not dest_dir:
        raise ValueError("복사 대상 경로가 선택되지 않았습니다.")
    os.makedirs(dest_dir, exist_ok=True)

    for root, dirs, files in os.walk(src_root):
        rel = os.path.relpath(root, src_root)
        target = dest_dir if rel == "." else os.path.join(dest_dir, rel)
        os.makedirs(target, exist_ok=True)
        for d in dirs:
            os.makedirs(os.path.join(target, d), exist_ok=True)
        for f in files:
            s = os.path.join(root, f)
            t = os.path.join(target, f)
            try:
                shutil.copy2(s, t)
            except Exception:
                pass
    return True
# --- 기능: 네트워크 어댑터 설정 -----------------------------------------------
def _prefix_to_mask(prefix: int) -> str:
    bits = (0xFFFFFFFF << (32 - prefix)) & 0xFFFFFFFF if 0 <= prefix <= 32 else None
    if bits is None:
        raise ValueError("잘못된 프리픽스 길이")
    return ".".join(str((bits >> (8 * i)) & 0xFF) for i in [3, 2, 1, 0])


def configure_static_ip(
    adapter_name: str, ip: str, netmask_or_prefix: str, gateway: str = None, dns1: str = None, dns2: str = None
):
    """[기능] '네트워크 어댑터에 수동 IP 적용'"""
    ipaddress.IPv4Address(ip)
    mask = netmask_or_prefix.strip()
    if mask.isdigit():
        mask = _prefix_to_mask(int(mask))
    ipaddress.IPv4Network(f"{ip}/{mask}", strict=False)

    gw_part = f"gateway={gateway}" if gateway else "gateway=none"
    run(
        f'netsh interface ipv4 set address name="{adapter_name}" source=static address={ip} mask={mask} {gw_part} store=persistent',
        check=False,
    )
    if dns1:
        run(f'netsh interface ipv4 set dnsservers name="{adapter_name}" static address={dns1} primary', check=False)
        if dns2:
            run(f'netsh interface ipv4 add dnsservers name="{adapter_name}" address={dns2} index=2', check=False)
    else:
        run(f'netsh interface ipv4 set dnsservers name="{adapter_name}" source=dhcp', check=False)

def configure_dhcp_ip(adapter_name: str):
    """[기능] '자동으로 IP 주소 받기(DHCP)'"""
    # IP 자동
    run(f'netsh interface ipv4 set address name="{adapter_name}" source=dhcp', check=False)
    # DNS 자동
    run(f'netsh interface ipv4 set dnsservers name="{adapter_name}" source=dhcp', check=False)



# --- 기능: 어댑터 나열 (선택 목록 구성) ---------------------------------------
def enumerate_net_adapters():
    """
    [기능] '어댑터 이름' 콤보박스를 위한 후보 수집
    - PowerShell Get-NetAdapter 기반, WMIC 제거
    """
    import subprocess, winreg

    names = []
    exclude = re.compile(
        r"(bluetooth|teredo|isatap|6to4|ip[- ]?https|tunnel|pseudo|virtual|vethernet|hyper-?v|vmware|tap|wintun|debugger|커널)",
        re.I,
    )
    try:
        ps_cmd = (
            "Get-NetAdapter | "
            "Where-Object { $_.Status -ne 'Disabled' -and $_.InterfaceDescription -ne $null } | "
            "Select-Object -ExpandProperty Name"
        )
        cp = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            shell=False,
        )
        if cp.returncode == 0 and cp.stdout:
            for line in cp.stdout.splitlines():
                name = line.strip()
                if name and not exclude.search(name):
                    if name not in names:
                        names.append(name)
    except Exception:
        pass

    if not names:
        allow = re.compile(r"^(이더넷(\s*\d+)?|ethernet(\s*\d+)?|wi-?fi(\s*\d+)?|wlan(\s*\d+)?)$", re.I)
        try:
            base = r"SYSTEM\CurrentControlSet\Control\Network\{4D36E972-E325-11CE-BFC1-08002BE10318}"
            access = 0x20019 | 0x0100  # KEY_READ | KEY_WOW64_64KEY
            root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base, 0, access)
            i = 0
            while True:
                try:
                    guid = winreg.EnumKey(root, i)
                    i += 1
                except OSError:
                    break
                try:
                    conn = winreg.OpenKey(root, guid + r"\Connection", 0, access)
                    name, _ = winreg.QueryValueEx(conn, "Name")
                    winreg.CloseKey(conn)
                    if name and allow.match(name) and not exclude.search(name):
                        if name not in names:
                            names.append(name)
                except OSError:
                    pass
            winreg.CloseKey(root)
        except Exception:
            pass

    def key(n):
        nl = n.lower()
        if nl.startswith(("ethernet", "이더넷")):
            return (0, n)
        if nl.startswith(("wi-fi", "wifi", "wlan", "무선")):
            return (1, n)
        return (2, n)

    names.sort(key=key)
    return names


# --- 기능: 설정 저장/불러오기 (수동 IP 프리셋, UI 체크박스 상태) -------------
def _prefs_dir():
    """
    설정 파일(ip_prefs.json, ui_prefs.json)을 저장할 기본 폴더 경로.

    구조:
        <실행 폴더>\data\settings\
    """
    d = os.path.join(get_app_dir(), "data", "settings")
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return d

def _get_ip_prefs_path():
    return os.path.join(_prefs_dir(), "ip_prefs.json")

def _get_ui_prefs_path():
    return os.path.join(_prefs_dir(), "ui_prefs.json")



def save_ip_prefs(adapter, ip, mask, gw, dns1, dns2):
    data = {
        "adapter": adapter or "",
        "ip": ip or "",
        "mask": mask or "",
        "gateway": gw or "",
        "dns1": dns1 or "",
        "dns2": dns2 or "",
    }
    try:
        with open(_get_ip_prefs_path(), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def load_ip_prefs():
    new_p = _get_ip_prefs_path()
    if os.path.exists(new_p):
        try:
            with open(new_p, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None


def save_ui_prefs(checks: dict):
    try:
        with open(_get_ui_prefs_path(), "w", encoding="utf-8") as f:
            json.dump(checks, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def load_ui_prefs():
    new_p = _get_ui_prefs_path()
    if os.path.exists(new_p):
        try:
            with open(new_p, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None


# ============================================================================
# [GUI] 위젯 구성 / 이벤트 / 버튼 핸들러
# ============================================================================

class TaskRunner:
    """
    [로그] 각 기능 호출 후 결과를 log_fn으로 넘김
    - GUI의 체크 상태를 인자로 받아 순서대로 실행
    """
    def __init__(self, log_fn, timeout_secs: int = 10):
        self.log = log_fn
        self._stop = False
        self.timeout_secs = timeout_secs
        # 각 작업을 타임아웃으로 감싸기 위한 실행기
        self._executor = ThreadPoolExecutor(max_workers=1)

    def stop(self):
        self._stop = True

    def _run_with_timeout(self, title, func, *args, **kwargs):
        """단일 작업을 타임아웃(기본 10초)과 함께 실행"""
        if self._stop:
            return
        try:
            future = self._executor.submit(func, *args, **kwargs)
            # 10초(또는 self.timeout_secs)까지만 기다림
            future.result(timeout=self.timeout_secs)
            self.log(f"[OK] {title}")
        except FuturesTimeoutError:
            self.log(
                f"[WARN] {title} 타임아웃({self.timeout_secs}초 초과). 다음 작업으로 넘어갑니다."
            )
        except Exception as e:
            self.log(f"[WARN] {title} 실패: {e}")

    def _call_if_exists(self, title, name):
        """기존에 쓰던 공용 호출을 타임아웃 버전으로 변경"""
        if self._stop:
            return
        func = globals().get(name)
        if callable(func):
            self._run_with_timeout(title, func)
        else:
            self.log(f"[SKIP] {title} (함수 {name} 없음)")

    def run_selected(
        self,
        # 1~6: 기본 Windows 튜닝
        do_scale,
        do_volume,
        do_toasts,
        do_power,
        do_wallpaper,
        do_icons,
        # 7~8: 브라우저 자동완성 관련
        do_chromium_autofill,
        do_chrome_autofill,
        # 9~11: 작업표시줄/Explorer
        do_taskbar,
        do_taskbar_unpin,
        do_restart_explorer,
        # 12: 화면 꺼짐 스케줄
        do_monitor_sched,
        monitor_start,
        monitor_end,
        monitor_delete_at,
        # 13: 네트워크 어댑터(IP 설정)
        do_eth,
        ip_mode,
        adapter,
        ip,
        mask_or_prefix,
        gateway,
        dns1,
        dns2,
        # 14: 파일 복사
        do_copyfiles,
        copy_dest,
    ):

        # 순서대로 기능 실행
        # 1. 디스플레이 배율 100%
        if do_scale:
            self._call_if_exists("디스플레이 배율 100%", "set_display_scale_100")

        # 2. 마스터 볼륨 0(음소거)
        if do_volume:
            self._call_if_exists("마스터 볼륨 0(음소거)", "set_master_volume_zero")

        # 3. 전체 알림 끄기
        if do_toasts:
            self._call_if_exists("전체 알림 끄기", "disable_global_toasts")

        # 4. 화면 자동 꺼짐 / 덮개 동작 끄기
        if do_power:
            self._call_if_exists("화면 자동 꺼짐 / 덮개 동작 끄기", "configure_power_settings")

        # 5. 바탕화면 배경 설정 (단색 /검정)
        if do_wallpaper:
            self._call_if_exists("바탕화면 배경 설정 (단색 /검정)", "set_wallpaper_to_solid_black")

        # 6. 바탕화면 기본 아이콘 숨김
        if do_icons:
            self._call_if_exists("바탕화면 기본 아이콘 숨김, 폴더 및 파일 삭제", "hide_desktop_icons")

        # 7. Iron 캐시클리어 설치 및 자동완성 끄기 (Chromium)
        if do_chromium_autofill:
            self._run_with_timeout(
                "Iron 캐시클리어 설치 및 자동완성 끄기",
                chromium_disable_autofill,
            )

        # 8. 크롬 자동완성 끄기
        if do_chrome_autofill:
            self._run_with_timeout(
                "크롬 자동완성 끄기",
                chrome_disable_autofill,
            )

        # 9. 작업표시줄 검색 / 뉴스(위젯) / 작업 보기 숨김
        if do_taskbar:
            self._call_if_exists("작업표시줄 검색 / 뉴스(위젯) / 작업 보기 숨김", "taskbar_tweaks")

        # 10. 작업표시줄 바로가기 전부 삭제
        if do_taskbar_unpin:
            self._call_if_exists("작업표시줄 바로가기 전부 삭제", "taskbar_unpin_all")

        # 11. 윈도우 탐색기(Explorer) 재시작
        if do_restart_explorer:
            self._call_if_exists("윈도우 탐색기(Explorer) 재시작", "restart_explorer")

        # 12. 화면 꺼짐 설정 (작업 스케줄러)
        if do_monitor_sched:
            # 체크박스 ON 상태 → 스케줄 생성/갱신 (+ 자동 삭제 예약)
            try:
                if not (monitor_start and monitor_end):
                    raise ValueError("시작/종료 시간이 비어 있습니다.")
                # 삭제 일시가 비어 있으면 None으로 전달 → 자동 삭제 스케줄 생성 안 함
                delete_at = monitor_delete_at or None
                create_monitor_tasks(monitor_start, monitor_end, 1, 0, delete_at)
                if delete_at:
                    self.log(
                        f"[OK] 화면 꺼짐 스케줄 적용 ({monitor_start} ~ {monitor_end}), "
                        f"삭제 일시: {delete_at}"
                    )
                else:
                    self.log(
                        f"[OK] 화면 꺼짐 스케줄 적용 ({monitor_start} ~ {monitor_end})"
                    )
            except Exception as e:
                self.log(f"[WARN] 화면 꺼짐 스케줄 적용 실패: {e}")

        # 13. 네트워크 어댑터 설정 (IP 설정)
        if do_eth:
            # 라디오버튼에서 넘어온 모드 값 기준으로 분기
            if ip_mode == "dhcp":
                if not adapter:
                    self.log("[WARN] 자동 IP 설정: 어댑터 이름이 비어 있어 건너뜁니다.")
                else:
                    try:
                        self._run_with_timeout(
                            "자동 IP 설정 (자동으로 IP 주소 받기)",
                            configure_dhcp_ip,
                            adapter,
                        )
                    except AttributeError:
                        try:
                            configure_dhcp_ip(adapter)
                            self.log("[OK] 자동 IP 설정 (자동으로 IP 주소 받기)")
                        except Exception as e:
                            self.log(f"[WARN] 자동 IP 설정 실패: {e}")
            else:
                # 기본은 수동 IP로 처리 (ip_mode == 'static' 또는 기타)
                if not (adapter and ip and (mask_or_prefix)):
                    self.log("[WARN] 수동 IP: 필수 값(IP/서브넷/어댑터)이 비어 있어 건너뜁니다.")
                else:
                    try:
                        self._run_with_timeout(
                            "수동 IP 설정",
                            configure_static_ip,
                            adapter,
                            ip,
                            mask_or_prefix,
                            gateway or None,
                            dns1 or None,
                            dns2 or None,
                        )
                    except AttributeError:
                        try:
                            configure_static_ip(
                                adapter,
                                ip,
                                mask_or_prefix,
                                gateway or None,
                                dns1 or None,
                                dns2 or None,
                            )
                            self.log("[OK] 수동 IP 설정")
                        except Exception as e:
                            self.log(f"[WARN] 수동 IP 설정 실패: {e}")

        # 14. 파일 복사하기 (copy 폴더 → 선택 경로)
        if do_copyfiles:
            if not copy_dest:
                self.log("[WARN] 파일 복사하기: 대상 경로가 선택되지 않아 건너뜁니다.")
            else:
                try:
                    self._run_with_timeout(
                        f"파일 복사하기: copy → {copy_dest}",
                        copy_copy_folder_to,
                        copy_dest,
                    )
                except AttributeError:
                    try:
                        copy_copy_folder_to(copy_dest)
                        self.log(f"[OK] 파일 복사하기: copy → {copy_dest}")
                    except Exception as e:
                        self.log(f"[WARN] 파일 복사하기 실패: {e}")

# -------------------------- [GUI] 메인 앱 -------------------------------------
