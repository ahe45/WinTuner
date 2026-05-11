import os
import shutil


def store_wallpaper_image(source_path: str, app_dir: str) -> str:
    source = os.path.abspath(source_path)
    if not os.path.isfile(source):
        raise FileNotFoundError("사진 파일을 찾을 수 없습니다.")

    ext = os.path.splitext(source)[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".bmp"):
        raise ValueError("지원되는 이미지 형식은 JPG, PNG, BMP입니다.")

    target_dir = os.path.join(app_dir, "data", "settings")
    os.makedirs(target_dir, exist_ok=True)
    target = os.path.join(target_dir, f"wallpaper_custom{ext}")
    if os.path.abspath(target).lower() != source.lower():
        for name in os.listdir(target_dir):
            if name.startswith("wallpaper_custom."):
                try:
                    os.remove(os.path.join(target_dir, name))
                except Exception:
                    pass
        shutil.copy2(source, target)
    return target
