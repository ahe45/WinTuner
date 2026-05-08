def set_reg_dword(hive, path, name, value, force_64: bool = False) -> None:
    import winreg

    access = winreg.KEY_WRITE
    try:
        if force_64:
            access |= 0x0100
    except Exception:
        pass

    key = winreg.CreateKeyEx(hive, path, 0, access)
    try:
        winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, int(value))
    finally:
        winreg.CloseKey(key)
