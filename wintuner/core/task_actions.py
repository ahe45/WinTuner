import threading

from . import monitor, network, power, tweaks, wifi
from .task_registry import TaskFunc


WALLPAPER_SETTLE_SECS = 0.2


class TaskActions:
    def _apply_monitor_schedule(self, monitor_start: str, monitor_end: str, monitor_delete_at: str) -> None:
        self._set_current_task("화면 꺼짐 스케줄 적용")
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
            self._set_current_task("자동 IP 설정 (자동으로 IP 주소 받기)")
            if not adapter:
                self.log("[WARN] 자동 IP 설정: 어댑터 이름이 비어 있어 건너뜁니다.")
                return
            self._run_with_timeout("자동 IP 설정 (자동으로 IP 주소 받기)", network.configure_dhcp_ip, adapter)
            return

        self._set_current_task("수동 IP 설정")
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

    def _apply_power_mode(self, ac_mode: str, dc_mode: str) -> None:
        self._run_with_timeout(
            "배터리 성능 모드 설정",
            power.configure_power_mode,
            ac_mode,
            dc_mode,
        )

    def _apply_wallpaper(self, mode: str, color: str, image_path: str, fit: str) -> None:
        labels = {
            "solid": "단색",
            "picture": "사진",
        }
        normalized = (mode or "solid").strip().lower()
        if normalized not in labels:
            normalized = "solid"
        title = f"바탕화면 배경 설정 ({labels.get(normalized, '단색')})"
        self._set_current_task(title)
        self._run_wallpaper_nonblocking(title, normalized, color, image_path, fit)

    def _run_wallpaper_nonblocking(self, title: str, mode: str, color: str, image_path: str, fit: str) -> None:
        result = {"done": False, "exc": None}

        def target() -> None:
            try:
                tweaks.configure_wallpaper(mode, color, image_path, fit)
            except Exception as exc:
                result["exc"] = exc
            finally:
                result["done"] = True

        thread = threading.Thread(target=target, daemon=True)
        thread.start()
        thread.join(WALLPAPER_SETTLE_SECS)
        if result["exc"] is not None:
            self.log(f"[WARN] {title} 실패: {result['exc']}")
            return
        self.log(f"[OK] {title}")

    def _apply_wifi_profile(self, ssid: str, password: str) -> None:
        ssid = (ssid or "").strip()
        title = f"Wi-Fi 자동 연결 프로필 등록 ({ssid})" if ssid else "Wi-Fi 자동 연결 프로필 등록"
        self._set_current_task(title)
        if not ssid:
            self.log("[WARN] Wi-Fi 자동 연결 프로필 등록: Wi-Fi 이름(SSID)이 비어 있어 건너뜁니다.")
            return
        if not password:
            self.log("[WARN] Wi-Fi 자동 연결 프로필 등록: 비밀번호가 비어 있어 건너뜁니다.")
            return
        self._run_with_timeout(
            title,
            wifi.add_auto_connect_profile,
            ssid,
            password,
        )

    def _copy_folder(self, folder_name: str, dest_dir: str, func: TaskFunc) -> None:
        self._set_current_task(f"파일 복사하기: {folder_name}")
        if not dest_dir:
            self.log(f"[WARN] 파일 복사하기: {folder_name} 대상 경로가 선택되지 않아 건너뜁니다.")
            return
        self._run_with_timeout(f"파일 복사하기: {folder_name} -> {dest_dir}", func, dest_dir)
