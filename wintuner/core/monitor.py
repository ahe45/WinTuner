import datetime
import re

from wintuner.core.commands import run


TASK_MONITOR_ON_NAME = "WinTuner_Monitor_1min"
TASK_MONITOR_WAKE_NAME = "WinTuner_Monitor_Wake"
TASK_MONITOR_OFF_NAME = "WinTuner_Monitor_Reset"
TASK_MONITOR_CLEAN_NAME = "WinTuner_Monitor_Cleanup"


def create_monitor_tasks(
    start_hhmm: str,
    end_hhmm: str,
    night_timeout: int = 1,
    day_timeout: int = 0,
    delete_at: str | None = None,
) -> None:
    start_hhmm = _normalize_hhmm(start_hhmm)
    end_hhmm = _normalize_hhmm(end_hhmm)

    cmd_sleep = (
        f'schtasks /Create /F /TN "{TASK_MONITOR_ON_NAME}" '
        f'/SC DAILY /ST {start_hhmm} /RL HIGHEST '
        f'/TR "powercfg /x /monitor-timeout-ac {int(night_timeout)}"'
    )
    ps_wake_cmd = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "[System.Windows.Forms.SendKeys]::SendWait('{F15}'); "
        "Start-Sleep -Seconds 5; "
        "[System.Windows.Forms.SendKeys]::SendWait('{F15}');"
    )
    cmd_wake = (
        f'schtasks /Create /F /TN "{TASK_MONITOR_WAKE_NAME}" '
        f'/SC DAILY /ST {end_hhmm} /RL HIGHEST '
        f'/TR "powershell -NoProfile -WindowStyle Hidden -Command \\"{ps_wake_cmd}\\""'
    )
    cmd_off = (
        f'schtasks /Create /F /TN "{TASK_MONITOR_OFF_NAME}" '
        f'/SC DAILY /ST {end_hhmm} /RL HIGHEST '
        f'/TR "powercfg /x /monitor-timeout-ac {int(day_timeout)}"'
    )

    run(cmd_sleep, check=True)
    run(cmd_wake, check=True)
    run(cmd_off, check=True)
    _enable_task_wake_to_run(TASK_MONITOR_WAKE_NAME)

    if delete_at:
        schedule_monitor_tasks_auto_delete(delete_at)


def delete_monitor_tasks() -> None:
    for task_name in (
        TASK_MONITOR_ON_NAME,
        TASK_MONITOR_WAKE_NAME,
        TASK_MONITOR_OFF_NAME,
        TASK_MONITOR_CLEAN_NAME,
    ):
        run(f'schtasks /Delete /TN "{task_name}" /F', check=False)


def is_monitor_tasks_enabled() -> bool:
    return all(
        run(f'schtasks /Query /TN "{task_name}"', check=False).returncode == 0
        for task_name in (TASK_MONITOR_ON_NAME, TASK_MONITOR_WAKE_NAME, TASK_MONITOR_OFF_NAME)
    )


def schedule_monitor_tasks_auto_delete(delete_at: str) -> None:
    if not delete_at:
        return

    try:
        dt = datetime.datetime.strptime(delete_at.strip(), "%Y-%m-%d %H:%M")
    except ValueError as exc:
        raise ValueError("delete_at 형식은 'YYYY-MM-DD HH:MM' 이어야 합니다.") from exc

    delete_cmd = (
        "cmd.exe /c "
        f'schtasks /Delete /TN "{TASK_MONITOR_ON_NAME}" /F & '
        f'schtasks /Delete /TN "{TASK_MONITOR_WAKE_NAME}" /F & '
        f'schtasks /Delete /TN "{TASK_MONITOR_OFF_NAME}" /F & '
        f'schtasks /Delete /TN "{TASK_MONITOR_CLEAN_NAME}" /F'
    )
    cmd_cleanup = (
        f'schtasks /Create /F /TN "{TASK_MONITOR_CLEAN_NAME}" '
        f'/SC ONLOGON /RL HIGHEST /TR "{delete_cmd}"'
    )

    run(cmd_cleanup, check=True)
    _enable_task_start(TASK_MONITOR_CLEAN_NAME, dt.strftime("%Y-%m-%dT%H:%M:%S"))


def _normalize_hhmm(value: str) -> str:
    match = re.match(r"^(\d{1,2}):(\d{2})$", value.strip())
    if not match:
        raise ValueError(f"시간 형식이 잘못되었습니다: {value} (예: 23:00)")
    hour = int(match.group(1))
    minute = int(match.group(2))
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"시간 범위가 잘못되었습니다: {value}")
    return f"{hour:02d}:{minute:02d}"


def _enable_task_wake_to_run(task_name: str) -> None:
    ps_cmd = (
        f"$t = Get-ScheduledTask -TaskName '{task_name}' -ErrorAction SilentlyContinue; "
        "if ($t -ne $null) { "
        "  $t.Settings.WakeToRun = $true; "
        "  Set-ScheduledTask -InputObject $t "
        "}"
    )
    run(f'powershell -NoProfile -WindowStyle Hidden -Command "{ps_cmd}"', check=False)


def _enable_task_start(task_name: str, start_at: str | None = None) -> None:
    start_snippet = (
        f"  $tr.StartBoundary = '{start_at}';   $start = [datetime]'{start_at}'; "
        if start_at
        else "  $start = [datetime]$tr.StartBoundary; "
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
    run(f'powershell -NoProfile -WindowStyle Hidden -Command "{ps_cmd}"', check=False)
