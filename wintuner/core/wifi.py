import tempfile
import xml.etree.ElementTree as ET

from wintuner.core.commands import run_args


WLAN_NS = "http://www.microsoft.com/networking/WLAN/profile/v1"


def delete_all_known_networks() -> None:
    cp = run_args(["netsh", "wlan", "delete", "profile", "name=*"], check=False)
    if cp.returncode != 0:
        raise RuntimeError(_format_command_error(cp))


def add_auto_connect_profile(ssid: str, password: str, hidden: bool = False) -> None:
    ssid = (ssid or "").strip()
    password = password or ""
    _validate_wpa2_personal(ssid, password)

    xml_text = _build_wpa2_profile_xml(ssid, password, hidden)
    with tempfile.TemporaryDirectory(prefix="wintuner_wifi_") as tmpdir:
        profile_path = f"{tmpdir}\\{_safe_profile_filename(ssid)}.xml"
        with open(profile_path, "w", encoding="utf-8", newline="\r\n") as fp:
            fp.write(xml_text)

        cp = run_args(["netsh", "wlan", "add", "profile", f"filename={profile_path}", "user=all"], check=False)
        if cp.returncode != 0:
            raise RuntimeError(_format_command_error(cp))


def _validate_wpa2_personal(ssid: str, password: str) -> None:
    if not ssid:
        raise ValueError("Wi-Fi 이름(SSID)이 비어 있습니다.")
    if len(ssid.encode("utf-8")) > 32:
        raise ValueError("Wi-Fi 이름(SSID)은 UTF-8 기준 32바이트 이하여야 합니다.")
    if not 8 <= len(password) <= 63:
        raise ValueError("Wi-Fi 비밀번호는 WPA2-Personal 기준 8~63자여야 합니다.")


def _build_wpa2_profile_xml(ssid: str, password: str, hidden: bool) -> str:
    ET.register_namespace("", WLAN_NS)
    root = ET.Element(_tag("WLANProfile"))
    ET.SubElement(root, _tag("name")).text = ssid

    ssid_config = ET.SubElement(root, _tag("SSIDConfig"))
    ssid_node = ET.SubElement(ssid_config, _tag("SSID"))
    ET.SubElement(ssid_node, _tag("hex")).text = ssid.encode("utf-8").hex().upper()
    ET.SubElement(ssid_node, _tag("name")).text = ssid
    ET.SubElement(ssid_config, _tag("nonBroadcast")).text = "true" if hidden else "false"

    ET.SubElement(root, _tag("connectionType")).text = "ESS"
    ET.SubElement(root, _tag("connectionMode")).text = "auto"
    ET.SubElement(root, _tag("autoSwitch")).text = "false"

    msm = ET.SubElement(root, _tag("MSM"))
    security = ET.SubElement(msm, _tag("security"))
    auth_encryption = ET.SubElement(security, _tag("authEncryption"))
    ET.SubElement(auth_encryption, _tag("authentication")).text = "WPA2PSK"
    ET.SubElement(auth_encryption, _tag("encryption")).text = "AES"
    ET.SubElement(auth_encryption, _tag("useOneX")).text = "false"

    shared_key = ET.SubElement(security, _tag("sharedKey"))
    ET.SubElement(shared_key, _tag("keyType")).text = "passPhrase"
    ET.SubElement(shared_key, _tag("protected")).text = "false"
    ET.SubElement(shared_key, _tag("keyMaterial")).text = password

    return "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n" + ET.tostring(root, encoding="unicode")


def _tag(name: str) -> str:
    return f"{{{WLAN_NS}}}{name}"


def _safe_profile_filename(ssid: str) -> str:
    keep = []
    for ch in ssid:
        if ch.isalnum() or ch in ("-", "_"):
            keep.append(ch)
        else:
            keep.append("_")
    name = "".join(keep).strip("_")
    return name[:40] or "wifi_profile"


def _format_command_error(cp) -> str:
    output = "\n".join(part.strip() for part in (cp.stdout, cp.stderr) if part and part.strip())
    return output or f"명령이 실패했습니다. 종료 코드: {cp.returncode}"
