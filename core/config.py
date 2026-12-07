'''
core/config.py
系統規格、平台限制、不可刪白名單設定
'''
import os
import sys
import tempfile
from pathlib import Path
from typing import Dict

#先支援wimdows
SUPPORTED_PLATFORM = "win32"

def ensure_windows() ->None:
    if sys.platform != SUPPORTED_PLATFORM:
        raise RuntimeError(f"目前僅支援Windows系統，偵測到：{sys.platform}")

#不可刪除資料夾
PROTECTED_DIR_NAMES: set[str]={
    ".git",
    ".venv",
    "node_modules",
    "__pycache__",
    "$recycle.bin",
    "system volume information",
}

_RAW_SYSTEM_PATHS=[
    os.environ.get("SystemRoot", r"C:\Windows"),
    os.environ.get("ProgramFiles", r"C:\Program Files"),
    os.environ.get("ProgramFiles(x86)"),
]

PROTECTED_SYSTEM_PATHS: set[Path]={
    Path(p).resolve() for p in _RAW_SYSTEM_PATHS if p  
}

#不可刪除重要副檔名
PROTECTED_EXTENSIONS: set[str]={
    ".py", ".ps1", ".bat",
    ".exe", ".dll", ".sys",
    ".ini", ".env",
    ".db", ".sqlite",
    ".pem", ".key",
}

def is_protected_path(path: Path)->bool:
    '''判斷路徑是否為不可刪除白名單'''
    resolved=Path(path).resolve()

    #1：是否在 Windows 系統目錄下
    for sys_path in PROTECTED_SYSTEM_PATHS:
        if resolved == sys_path or resolved.is_relative_to(sys_path):
            return True

    #2：路徑每層路徑是否為不可刪除
    #resolved.parts 會把 D:\proj\.git\HEAD 拆成 ('D:\\', 'proj', '.git', 'HEAD')
    for part in resolved.parts:
        if part.lower() in PROTECTED_DIR_NAMES:
            return True

    #3：檔案名是否為不可刪
    if resolved.suffix.lower() in PROTECTED_EXTENSIONS:
        return True

    return False


def get_common_folders() -> Dict[str, Path]:
    """回傳常見可掃描位置（Downloads、Temp、Desktop）"""
    home = Path.home()
    candidates = {
        "下載資料夾 (Downloads)": home / "Downloads",
        "系統暫存 (Temp)": Path(tempfile.gettempdir()),
        "桌面 (Desktop)": home / "Desktop",
    }
    return {label: p for label, p in candidates.items() if p.exists() and p.is_dir()}