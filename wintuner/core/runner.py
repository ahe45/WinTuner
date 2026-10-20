from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError

from .task_actions import TaskActions
from .task_registry import TASKS, TaskFunc
from .task_selection import TaskSelection


class TaskRunner(TaskActions):
    def __init__(self, log_fn, timeout_secs: int = 10, current_task_fn=None):
        self.log = log_fn
        self.current_task = current_task_fn or (lambda text: None)
        self._stop = False
        self.timeout_secs = timeout_secs

    def stop(self) -> None:
        self._stop = True

    def _set_current_task(self, title: str) -> None:
        try:
            self.current_task(title)
        except Exception:
            pass

    def _run_with_timeout(self, title: str, func: TaskFunc, *args, **kwargs) -> None:
        if self._stop:
            return

        self._set_current_task(title)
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
            self._set_current_task(title)
            self.log(f"[SKIP] {title} (함수 {name} 없음)")

    def run_selected(
        self,
        selection: TaskSelection,
        *legacy_args,
    ) -> None:
        if not isinstance(selection, TaskSelection):
            selection = TaskSelection.from_legacy_args(selection, *legacy_args)
        elif legacy_args:
            raise TypeError("run_selected() accepts either TaskSelection or legacy positional arguments.")

        if selection.do_scale:
            self._call_if_exists("디스플레이 배율 100%", "set_display_scale_100")
        if selection.do_volume:
            self._call_if_exists("마스터 볼륨 0(음소거)", "set_master_volume_zero")
        if selection.do_toasts:
            self._call_if_exists("전체 알림 끄기", "disable_global_toasts")
        if selection.do_power:
            self._call_if_exists("화면 자동 꺼짐 / 덮개 동작 끄기", "configure_power_settings")
        if selection.do_wallpaper:
            self._apply_wallpaper(
                selection.wallpaper_mode,
                selection.wallpaper_color,
                selection.wallpaper_image_path,
                selection.wallpaper_fit,
            )
        if selection.do_icons:
            self._call_if_exists("바탕화면 기본 아이콘 숨김, 폴더 및 파일 삭제", "hide_desktop_icons")
        if selection.do_taskbar:
            self._call_if_exists("작업표시줄 검색 / 뉴스(위젯) / 작업 보기 숨김", "taskbar_tweaks")
        if selection.do_taskbar_unpin:
            self._call_if_exists("작업표시줄 바로가기 전부 삭제", "taskbar_unpin_all")
        if selection.do_restart_explorer:
            self._call_if_exists("윈도우 탐색기(Explorer) 재시작", "restart_explorer")

        if selection.do_power_mode:
            self._apply_power_mode(selection.power_ac_mode, selection.power_dc_mode)

        if selection.do_copy1files:
            self._copy_folder("copy1", selection.copy1_dest, TASKS["copy_copy1_folder_to"])
        if selection.do_copy2files:
            self._copy_folder("copy2", selection.copy2_dest, TASKS["copy_copy2_folder_to"])

        if selection.do_eth:
            self._apply_ip(
                selection.ip_mode,
                selection.adapter,
                selection.ip,
                selection.mask_or_prefix,
                selection.gateway,
                selection.dns1,
                selection.dns2,
            )

        if selection.do_wifi_forget:
            self._run_with_timeout("Wi-Fi 알려진 네트워크 모두 삭제", TASKS["delete_all_known_networks"])
        if selection.do_wifi_profile:
            self._apply_wifi_profile(selection.wifi_ssid, selection.wifi_password)

        if selection.do_chromium_autofill:
            # Browser configuration must finish before subsequent tasks can run.
            if not self._stop:
                title = "Iron 설정 반영 및 확장 자동 로드 설정"
                self._set_current_task(title)
                try:
                    TASKS["chromium_disable_autofill"](log_fn=self.log)
                    self.log(f"[OK] {title}")
                except Exception as exc:
                    self.log(f"[WARN] {title} 실패: {exc}")
        if selection.do_chrome_autofill:
            self._run_with_timeout("크롬 자동완성 끄기", TASKS["chrome_disable_autofill"])

        if selection.do_monitor_sched:
            self._apply_monitor_schedule(selection.monitor_start, selection.monitor_end, selection.monitor_delete_at)
