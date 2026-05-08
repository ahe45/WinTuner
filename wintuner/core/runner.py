from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError

from . import browser, files, monitor, network, tweaks


TaskFunc = Callable[..., object]


TASKS: dict[str, TaskFunc] = {
    "set_display_scale_100": tweaks.set_display_scale_100,
    "set_master_volume_zero": tweaks.set_master_volume_zero,
    "disable_global_toasts": tweaks.disable_global_toasts,
    "configure_power_settings": tweaks.configure_power_settings,
    "set_wallpaper_to_solid_black": tweaks.set_wallpaper_to_solid_black,
    "hide_desktop_icons": tweaks.hide_desktop_icons,
    "taskbar_tweaks": tweaks.taskbar_tweaks,
    "taskbar_unpin_all": tweaks.taskbar_unpin_all,
    "restart_explorer": tweaks.restart_explorer,
    "chromium_disable_autofill": browser.chromium_disable_autofill,
    "chrome_disable_autofill": browser.chrome_disable_autofill,
    "configure_static_ip": network.configure_static_ip,
    "configure_dhcp_ip": network.configure_dhcp_ip,
    "copy_copy_folder_to": files.copy_copy_folder_to,
    "copy_copy1_folder_to": files.copy_copy1_folder_to,
    "copy_copy2_folder_to": files.copy_copy2_folder_to,
}


class TaskRunner:
    def __init__(self, log_fn, timeout_secs: int = 10):
        self.log = log_fn
        self._stop = False
        self.timeout_secs = timeout_secs

    def stop(self) -> None:
        self._stop = True

    def _run_with_timeout(self, title: str, func: TaskFunc, *args, **kwargs) -> None:
        if self._stop:
            return

        executor = ThreadPoolExecutor(max_workers=1)
        future = executor.submit(func, *args, **kwargs)
        try:
            future.result(timeout=self.timeout_secs)
            self.log(f"[OK] {title}")
            executor.shutdown(wait=True, cancel_futures=False)
        except FuturesTimeoutError:
            future.cancel()
            executor.shutdown(wait=False, cancel_futures=True)
            self.log(f"[WARN] {title} 타임아웃({self.timeout_secs}초 초과). 다음 작업으로 넘어갑니다.")
        except Exception as exc:
            executor.shutdown(wait=True, cancel_futures=False)
            self.log(f"[WARN] {title} 실패: {exc}")

    def _call_if_exists(self, title: str, name: str) -> None:
        func = TASKS.get(name)
        if callable(func):
            self._run_with_timeout(title, func)
        else:
            self.log(f"[SKIP] {title} (함수 {name} 없음)")

    def run_selected(
        self,
        do_scale,
        do_volume,
        do_toasts,
        do_power,
        do_wallpaper,
        do_icons,
        do_chromium_autofill,
        do_chrome_autofill,
        do_taskbar,
        do_taskbar_unpin,
        do_restart_explorer,
        do_monitor_sched,
        monitor_start,
        monitor_end,
        monitor_delete_at,
        do_eth,
        ip_mode,
        adapter,
        ip,
        mask_or_prefix,
        gateway,
        dns1,
        dns2,
        do_copy1files,
        copy1_dest,
        do_copy2files,
        copy2_dest,
    ) -> None:
        if do_scale:
            self._call_if_exists("디스플레이 배율 100%", "set_display_scale_100")
        if do_volume:
            self._call_if_exists("마스터 볼륨 0(음소거)", "set_master_volume_zero")
        if do_toasts:
            self._call_if_exists("전체 알림 끄기", "disable_global_toasts")
        if do_power:
            self._call_if_exists("화면 자동 꺼짐 / 덮개 동작 끄기", "configure_power_settings")
        if do_wallpaper:
            self._call_if_exists("바탕화면 배경 설정 (단색 /검정)", "set_wallpaper_to_solid_black")
        if do_icons:
            self._call_if_exists("바탕화면 기본 아이콘 숨김, 폴더 및 파일 삭제", "hide_desktop_icons")
        if do_chromium_autofill:
            self._run_with_timeout("Iron 캐시클리어 설치 및 자동완성 끄기", browser.chromium_disable_autofill)
        if do_chrome_autofill:
            self._run_with_timeout("크롬 자동완성 끄기", browser.chrome_disable_autofill)
        if do_taskbar:
            self._call_if_exists("작업표시줄 검색 / 뉴스(위젯) / 작업 보기 숨김", "taskbar_tweaks")
        if do_taskbar_unpin:
            self._call_if_exists("작업표시줄 바로가기 전부 삭제", "taskbar_unpin_all")
        if do_restart_explorer:
            self._call_if_exists("윈도우 탐색기(Explorer) 재시작", "restart_explorer")

        if do_monitor_sched:
            self._apply_monitor_schedule(monitor_start, monitor_end, monitor_delete_at)

        if do_eth:
            self._apply_ip(ip_mode, adapter, ip, mask_or_prefix, gateway, dns1, dns2)

        if do_copy1files:
            self._copy_folder("copy1", copy1_dest, files.copy_copy1_folder_to)
        if do_copy2files:
            self._copy_folder("copy2", copy2_dest, files.copy_copy2_folder_to)

    def _apply_monitor_schedule(self, monitor_start: str, monitor_end: str, monitor_delete_at: str) -> None:
        try:
            if not (monitor_start and monitor_end):
                raise ValueError("시작/종료 시간이 비어 있습니다.")
            delete_at = monitor_delete_at or None
            monitor.create_monitor_tasks(monitor_start, monitor_end, 1, 0, delete_at)
            if delete_at:
                self.log(f"[OK] 화면 꺼짐 스케줄 적용 ({monitor_start} ~ {monitor_end}), 삭제 일시: {delete_at}")
            else:
                self.log(f"[OK] 화면 꺼짐 스케줄 적용 ({monitor_start} ~ {monitor_end})")
        except Exception as exc:
            self.log(f"[WARN] 화면 꺼짐 스케줄 적용 실패: {exc}")

    def _apply_ip(
        self,
        ip_mode: str,
        adapter: str,
        ip: str,
        mask_or_prefix: str,
        gateway: str,
        dns1: str,
        dns2: str,
    ) -> None:
        if ip_mode == "dhcp":
            if not adapter:
                self.log("[WARN] 자동 IP 설정: 어댑터 이름이 비어 있어 건너뜁니다.")
                return
            self._run_with_timeout("자동 IP 설정 (자동으로 IP 주소 받기)", network.configure_dhcp_ip, adapter)
            return

        if not (adapter and ip and mask_or_prefix):
            self.log("[WARN] 수동 IP: 필수 값(IP/서브넷/어댑터)이 비어 있어 건너뜁니다.")
            return
        self._run_with_timeout(
            "수동 IP 설정",
            network.configure_static_ip,
            adapter,
            ip,
            mask_or_prefix,
            gateway or None,
            dns1 or None,
            dns2 or None,
        )

    def _copy_folder(self, folder_name: str, dest_dir: str, func: TaskFunc) -> None:
        if not dest_dir:
            self.log(f"[WARN] 파일 복사하기: {folder_name} 대상 경로가 선택되지 않아 건너뜁니다.")
            return
        self._run_with_timeout(f"파일 복사하기: {folder_name} -> {dest_dir}", func, dest_dir)
