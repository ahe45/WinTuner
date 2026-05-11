import ctypes
import os
import uuid

from wintuner.core.commands import run_args


POWER_MODE_GUIDS = {
    "efficiency": "961cc777-2547-4f9d-8174-7d86181b8a7a",
    "balanced": "00000000-0000-0000-0000-000000000000",
    "performance": "ded574b5-45a0-4f42-8737-46345c09c238",
}

POWERCFG_VALUES = {
    "efficiency": {
        "PROCTHROTTLEMIN": "5",
        "PROCTHROTTLEMAX": "70",
        "PERFEPP": "90",
        "PERFBOOSTMODE": "0",
        "ESBATTTHRESHOLD": "100",
    },
    "balanced": {
        "PROCTHROTTLEMIN": "5",
        "PROCTHROTTLEMAX": "100",
        "PERFEPP": "50",
        "PERFBOOSTMODE": "2",
        "ESBATTTHRESHOLD": "20",
    },
    "performance": {
        "PROCTHROTTLEMIN": "100",
        "PROCTHROTTLEMAX": "100",
        "PERFEPP": "0",
        "PERFBOOSTMODE": "2",
        "ESBATTTHRESHOLD": "0",
    },
}


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_string(cls, value: str):
        parsed = uuid.UUID(value)
        data4 = (ctypes.c_ubyte * 8).from_buffer_copy(parsed.bytes[8:])
        return cls(parsed.fields[0], parsed.fields[1], parsed.fields[2], data4)


def configure_power_mode(ac_mode: str, dc_mode: str) -> None:
    ac_mode = _normalize_mode(ac_mode)
    dc_mode = _normalize_mode(dc_mode)

    _try_set_user_configured_power_modes(ac_mode, dc_mode)
    _apply_powercfg_mode("ac", ac_mode)
    _apply_powercfg_mode("dc", dc_mode)
    run_args(["powercfg", "/setactive", "SCHEME_CURRENT"], check=False)


def _normalize_mode(mode: str) -> str:
    if mode not in POWER_MODE_GUIDS:
        raise ValueError(f"지원하지 않는 전원 모드입니다: {mode}")
    return mode


def _try_set_user_configured_power_modes(ac_mode: str, dc_mode: str) -> None:
    if os.name != "nt":
        return

    try:
        powrprof = ctypes.windll.powrprof
        set_ac = powrprof.PowerSetUserConfiguredACPowerMode
        set_dc = powrprof.PowerSetUserConfiguredDCPowerMode
    except Exception:
        return

    try:
        set_ac.argtypes = [ctypes.POINTER(GUID)]
        set_ac.restype = ctypes.c_ulong
        set_dc.argtypes = [ctypes.POINTER(GUID)]
        set_dc.restype = ctypes.c_ulong
        ac_guid = GUID.from_string(POWER_MODE_GUIDS[ac_mode])
        dc_guid = GUID.from_string(POWER_MODE_GUIDS[dc_mode])
        set_ac(ctypes.byref(ac_guid))
        set_dc(ctypes.byref(dc_guid))
    except Exception:
        pass


def _apply_powercfg_mode(source: str, mode: str) -> None:
    prefix = "/setacvalueindex" if source == "ac" else "/setdcvalueindex"
    values = POWERCFG_VALUES[mode]

    _powercfg_set(prefix, "SUB_PROCESSOR", "PROCTHROTTLEMIN", values["PROCTHROTTLEMIN"])
    _powercfg_set(prefix, "SUB_PROCESSOR", "PROCTHROTTLEMAX", values["PROCTHROTTLEMAX"])
    _powercfg_set(prefix, "SUB_PROCESSOR", "PERFEPP", values["PERFEPP"])
    _powercfg_set(prefix, "SUB_PROCESSOR", "PERFBOOSTMODE", values["PERFBOOSTMODE"])
    _powercfg_set(prefix, "SUB_ENERGYSAVER", "ESBATTTHRESHOLD", values["ESBATTTHRESHOLD"])


def _powercfg_set(prefix: str, subgroup: str, setting: str, value: str) -> None:
    run_args(["powercfg", prefix, "SCHEME_CURRENT", subgroup, setting, value], check=False)
