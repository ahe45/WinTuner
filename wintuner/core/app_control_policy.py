"""Pure AppLocker policy construction. No machine changes in this module."""
import copy
import re
import uuid
import xml.etree.ElementTree as ET

COLLECTIONS = ("Exe", "Msi", "Appx")
EMPTY_POLICY = '<AppLockerPolicy Version="1" />'
PREFIX = "WinTuner: "
NAMESPACE = uuid.UUID("a59c6b32-5648-40e1-9d0e-f391b00426ed")


def parse(xml: str) -> ET.Element:
    root = ET.fromstring(xml)
    if root.tag != "AppLockerPolicy" or root.get("Version") != "1":
        raise ValueError("올바른 AppLocker 정책이 아닙니다.")
    return root


def _canonical(node):
    return (node.tag, tuple(sorted(node.attrib.items())), (node.text or "").strip(),
            tuple(sorted(_canonical(child) for child in node)))


def signature(xml: str, controlled_only=False):
    root = parse(xml)
    return tuple(sorted(_canonical(c) for c in root if
                        (not controlled_only or c.get("Type") in COLLECTIONS)
                        and (len(c) or c.get("EnforcementMode", "NotConfigured") != "NotConfigured")))


def has_policy(xml: str) -> bool:
    return bool(signature(xml))


def audit_policy(xml: str) -> str:
    """Release owned restrictions explicitly before removing their collections."""
    root = parse(xml)
    for collection in root:
        if collection.get("Type") in COLLECTIONS:
            collection.set("EnforcementMode", "AuditOnly")
    return ET.tostring(root, encoding="unicode")


def same_rules(left: str, right: str) -> bool:
    def normalized(xml):
        root = parse(xml)
        for collection in root:
            collection.set("EnforcementMode", "AuditOnly")
        return signature(ET.tostring(root, encoding="unicode"))
    return normalized(left) == normalized(right)


def _rule(collection, tag, name, sid, action):
    return ET.SubElement(collection, tag, {
        "Id": str(uuid.uuid5(NAMESPACE, f"{collection.get('Type')}:{name}:{sid}")),
        "Name": PREFIX + name, "Description": "Managed by WinTuner",
        "UserOrGroupSid": sid, "Action": action,
    })


def _path_rule(collection, name, sid, action):
    rule = _rule(collection, "FilePathRule", name, sid, action)
    ET.SubElement(ET.SubElement(rule, "Conditions"), "FilePathCondition", Path="*")
    return rule


def build_policy(sid: str, mode: str, windows_condition: str, hashes: list[str]) -> str:
    if not re.fullmatch(r"S-1-5-21-\d+-\d+-\d+-\d+", sid):
        raise ValueError("로컬 일반 사용자 계정을 선택하세요.")
    if mode not in ("AuditOnly", "Enabled"):
        raise ValueError("알 수 없는 적용 모드입니다.")
    root = ET.Element("AppLockerPolicy", Version="1")
    exe = ET.SubElement(root, "RuleCollection", Type="Exe", EnforcementMode=mode)
    # Explicit deny with exceptions restricts only the selected user. Other users
    # keep their existing access, including a separate recovery administrator.
    _path_rule(exe, "Other users retain executable access", "S-1-1-0", "Allow")
    deny = _path_rule(exe, "Unapproved executables", sid, "Deny")
    exceptions = ET.SubElement(deny, "Exceptions")
    windows = ET.fromstring(windows_condition)
    if (windows.tag != "FilePublisherCondition"
            or windows.get("PublisherName") != "O=MICROSOFT CORPORATION, L=REDMOND, S=WASHINGTON, C=US"
            or windows.get("ProductName") != "MICROSOFT® WINDOWS® OPERATING SYSTEM"):
        raise ValueError("Windows 기본 프로그램의 서명을 확인하지 못했습니다.")
    windows.set("BinaryName", "*")
    version = windows.find("BinaryVersionRange")
    if version is None:
        raise ValueError("Windows 서명 버전 정보가 없습니다.")
    version.set("LowSection", "0.0.0.0")
    version.set("HighSection", "65535.65535.65535.65535")
    exceptions.append(windows)
    seen = set()
    for xml in hashes:
        condition = ET.fromstring(xml)
        if condition.tag != "FileHashCondition" or not list(condition):
            raise ValueError("프로그램 해시 정보가 올바르지 않습니다.")
        key = _canonical(condition)
        if key not in seen:
            exceptions.append(condition)
            seen.add(key)
    msi = ET.SubElement(root, "RuleCollection", Type="Msi", EnforcementMode=mode)
    _path_rule(msi, "Other users retain installer access", "S-1-1-0", "Allow")
    _path_rule(msi, "Windows Installer packages", sid, "Deny")
    # An enforced EXE collection without Appx rules blocks packaged Windows apps.
    # Packaged apps are outside the first release's restriction scope.
    appx = ET.SubElement(root, "RuleCollection", Type="Appx", EnforcementMode="Enabled")
    rule = _rule(appx, "FilePublisherRule", "Retain packaged apps", "S-1-1-0", "Allow")
    condition = ET.SubElement(ET.SubElement(rule, "Conditions"), "FilePublisherCondition",
                              PublisherName="*", ProductName="*", BinaryName="*")
    ET.SubElement(condition, "BinaryVersionRange", LowSection="0.0.0.0", HighSection="65535.65535.65535.65535")
    return ET.tostring(root, encoding="unicode")


def replace_owned(current: str, expected: str, replacement: str) -> str:
    """Refuse edits to our collections; retain unrelated policy collections."""
    if signature(current, True) != signature(expected, True):
        raise ValueError("실행 제한 정책이 외부에서 변경되었습니다. 기존 정책을 보존하며 작업을 중단합니다.")
    root = parse(current)
    for collection in list(root):
        if collection.get("Type") in COLLECTIONS:
            root.remove(collection)
    for collection in parse(replacement):
        if collection.get("Type") in COLLECTIONS:
            root.append(copy.deepcopy(collection))
    return ET.tostring(root, encoding="unicode")


def build_machine_policy(hashes: list[str]) -> str:
    """A single PC-wide policy, with no administrator/account bypass rule."""
    if not hashes:
        raise ValueError("WinTuner 복원용 실행파일을 확인하지 못했습니다.")
    root = ET.Element("AppLockerPolicy", Version="1")
    exe = ET.SubElement(root, "RuleCollection", Type="Exe", EnforcementMode="Enabled")
    for name, path in (("Windows programs", "%WINDIR%\\*"),
                       ("Installed programs", "%PROGRAMFILES%\\*")):
        rule = _path_rule(exe, name, "S-1-1-0", "Allow")
        rule.find("Conditions/FilePathCondition").set("Path", path)
        if path.startswith("%WINDIR%"):
            exceptions = ET.SubElement(rule, "Exceptions")
            for folder in ("Temp", "Tasks", "tracing"):
                ET.SubElement(exceptions, "FilePathCondition", Path=f"%WINDIR%\\{folder}\\*")
    recovery = _rule(exe, "FileHashRule", "WinTuner recovery tools", "S-1-1-0", "Allow")
    condition = ET.SubElement(ET.SubElement(recovery, "Conditions"), "FileHashCondition")
    seen = set()
    for xml in hashes:
        source = ET.fromstring(xml)
        if source.tag != "FileHashCondition" or not list(source):
            raise ValueError("복원 도구 해시가 올바르지 않습니다.")
        for file_hash in source:
            if file_hash.tag != "FileHash" or not file_hash.get("Data"):
                raise ValueError("복원 도구 해시가 올바르지 않습니다.")
            key = (file_hash.get("Type"), file_hash.get("Data"))
            if key not in seen:
                condition.append(copy.deepcopy(file_hash))
                seen.add(key)
    msi = ET.SubElement(root, "RuleCollection", Type="Msi", EnforcementMode="Enabled")
    _path_rule(msi, "Block installer packages for all accounts", "S-1-1-0", "Deny")
    # Preserve packaged Windows apps when enabling the executable collection.
    appx = ET.SubElement(root, "RuleCollection", Type="Appx", EnforcementMode="Enabled")
    rule = _rule(appx, "FilePublisherRule", "Retain packaged apps", "S-1-1-0", "Allow")
    publisher = ET.SubElement(ET.SubElement(rule, "Conditions"), "FilePublisherCondition",
                              PublisherName="*", ProductName="*", BinaryName="*")
    ET.SubElement(publisher, "BinaryVersionRange", LowSection="0.0.0.0", HighSection="65535.65535.65535.65535")
    return ET.tostring(root, encoding="unicode")
