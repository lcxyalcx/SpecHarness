"""Browse directory names locally when choosing a project for a conversation."""

import heapq
import os
from pathlib import Path


def browse(raw):
    home = Path.home()
    try:
        path = Path(raw).expanduser() if raw else home
    except RuntimeError as exc:
        raise ValueError("无法找到该用户的主目录。") from exc
    if not path.is_absolute():
        raise ValueError("请输入目录的绝对路径。")
    roots = [{"name": "用户目录", "path": str(home)}]
    if os.name == "nt":
        from ctypes import windll

        drives = windll.kernel32.GetLogicalDrives()
        for number in range(26):
            drive = chr(65 + number) + ":\\"
            if drives & (1 << number) and windll.kernel32.GetDriveTypeW(drive) == 3:
                roots.append({"name": drive, "path": drive})
    else:
        roots.append({"name": "/", "path": "/"})
    try:
        path = path.resolve(strict=True)
        with os.scandir(path) as entries:
            names = heapq.nsmallest(
                501,
                (e.name for e in entries if not e.name.startswith(".") and e.is_dir()),
                key=str.casefold,
            )
    except (OSError, RuntimeError) as exc:
        raise ValueError("无法读取该目录，请检查路径和访问权限。") from exc
    return {
        "path": str(path),
        "parent": str(path.parent) if path.parent != path else None,
        "roots": roots,
        "truncated": len(names) > 500,
        "dirs": [{"name": n, "path": str(path / n)} for n in names[:500]],
    }
