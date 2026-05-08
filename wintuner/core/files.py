import os
import shutil
from pathlib import Path

from wintuner.core.paths import get_app_dir


def copy_copy_folder_to(dest_dir: str) -> bool:
    return copy_named_folder_to("copy", dest_dir)


def copy_copy1_folder_to(dest_dir: str) -> bool:
    return copy_named_folder_to("copy1", dest_dir)


def copy_copy2_folder_to(dest_dir: str) -> bool:
    return copy_named_folder_to("copy2", dest_dir)


def copy_named_folder_to(folder_name: str, dest_dir: str) -> bool:
    src_root = Path(get_app_dir()) / folder_name
    if not src_root.is_dir():
        raise FileNotFoundError(f"'{folder_name}' 폴더를 찾을 수 없습니다: {src_root}")
    if not dest_dir:
        raise ValueError("복사 대상 경로가 선택되지 않았습니다.")

    dst_root = Path(dest_dir)
    dst_root.mkdir(parents=True, exist_ok=True)
    failures: list[str] = []

    for root, dirs, files in os.walk(src_root):
        rel = Path(root).relative_to(src_root)
        target = dst_root if str(rel) == "." else dst_root / rel
        target.mkdir(parents=True, exist_ok=True)
        for dirname in dirs:
            (target / dirname).mkdir(exist_ok=True)
        for filename in files:
            try:
                shutil.copy2(Path(root) / filename, target / filename)
            except Exception as exc:
                failures.append(f"{Path(root) / filename}: {exc}")

    if failures:
        detail = "; ".join(failures[:3])
        more = f" 외 {len(failures) - 3}건" if len(failures) > 3 else ""
        raise RuntimeError(f"{folder_name} 파일 복사 실패: {detail}{more}")

    return True
