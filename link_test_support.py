"""Windows真实链接测试辅助；仅限临时目录，不调整token权限。"""

import os
from pathlib import Path
import stat
import struct


CAPABILITIES = {}


class LinkUnavailable(Exception):
    pass


def is_elevated():
    if os.name != "nt":
        return False
    import ctypes
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def _bounded(path, base):
    # 不resolve链接，避免把清理位置变成其目标。所有操作限于独立测试根目录。
    absolute = Path(os.path.abspath(path))
    root = Path(os.path.abspath(base))
    absolute.relative_to(root)
    if absolute == root:
        raise ValueError("不能操作整个测试根目录")
    return absolute


def remove_link(path, base):
    path = _bounded(path, base)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if not (stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400):
        raise ValueError("只允许删除链接本身")
    if getattr(info, "st_file_attributes", 0) & 0x10:
        os.rmdir(path)  # Windows移除目录链接本身，不递归删除目标。
    else:
        path.unlink()


def _junction(target, link):
    # 不调用_winapi.CreateJunction：CPython3.9实现会AdjustTokenPrivileges。
    # 这里直接设置mount-point reparse data，不申请或启用任何额外token权限。
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                       wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    create.restype = wintypes.HANDLE
    control = kernel.DeviceIoControl
    control.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    control.restype = wintypes.BOOL
    close = kernel.CloseHandle
    close.argtypes = [wintypes.HANDLE]
    close.restype = wintypes.BOOL

    substitute = ("\\??\\" + str(target)).encode("utf-16-le")
    printed = str(target).encode("utf-16-le")
    paths = substitute + b"\x00\x00" + printed + b"\x00\x00"
    data = struct.pack("<IHHHHHH", 0xA0000003, 8 + len(paths), 0,
                       0, len(substitute), len(substitute) + 2, len(printed)) + paths
    link.mkdir()
    handle = create(str(link), 0x40000000, 7, None, 3, 0x02200000, None)
    if handle == ctypes.c_void_p(-1).value:
        error = ctypes.WinError(ctypes.get_last_error())
        link.rmdir()  # 只移除刚创建且为空的占位目录。
        raise error
    try:
        buffer = ctypes.create_string_buffer(data)
        returned = wintypes.DWORD()
        if not control(handle, 0x000900A4, buffer, len(data), None, 0, ctypes.byref(returned), None):
            raise ctypes.WinError(ctypes.get_last_error())
    except OSError:
        close(handle)
        link.rmdir()
        raise
    else:
        close(handle)


def create_link(kind, target, link, base):
    target, link = _bounded(target, base), _bounded(link, base)
    record = CAPABILITIES.setdefault(kind, {"attempted": 0, "created": 0, "unavailable": []})
    record["attempted"] += 1
    if is_elevated():
        reason = kind + ": REFUSE_ELEVATED_LINK_TEST"
        record["unavailable"].append(reason)
        raise LinkUnavailable(reason)
    try:
        if kind == "junction":
            _junction(target, link)
        else:
            link.symlink_to(target, target_is_directory=kind == "directory_symlink")
    except NotImplementedError:
        reason = kind + ": API_NOT_IMPLEMENTED"
        record["unavailable"].append(reason)
        raise LinkUnavailable(reason)
    except OSError as exc:
        code = getattr(exc, "winerror", None)
        if code not in (1, 5, 50, 1314):
            raise
        reason = kind + ": WinError " + str(code)
        record["unavailable"].append(reason)
        raise LinkUnavailable(reason)
    record["created"] += 1
    return link
