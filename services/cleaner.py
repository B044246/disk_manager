"""
services/cleaner.py
清理與整理模組：
- 整理預覽 (Dry-run)
- 白名單保護檢查（避免誤刪系統與程式碼檔案）
- 支援移至 Windows 資源回收筒（防呆優先）與永久刪除
- 封裝還原備份紀錄
"""
import ctypes
from ctypes import wintypes
import shutil
import sys
from pathlib import Path
from typing import List

from core.config import is_protected_path
from core.models import ActionLog, FileItem


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", wintypes.UINT),
        ("pFrom", wintypes.LPCWSTR),
        ("pTo", wintypes.LPCWSTR),
        ("fFlags", ctypes.c_uint16),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", wintypes.LPVOID),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]


def _send_to_windows_recycle_bin(path: Path) -> None:
    """使用 Windows Shell API 將檔案移至資源回收筒（可復原）"""
    if sys.platform != "win32":
        raise RuntimeError("資源回收筒功能僅支援 Windows")

    fo_delete = 3
    fof_silent = 0x0004
    fof_noconfirmation = 0x0010
    fof_allowundo = 0x0040
    fof_noerrorui = 0x0400

    op = _SHFILEOPSTRUCTW()
    op.hwnd = None
    op.wFunc = fo_delete
    op.pFrom = f"{path.resolve()}\0\0"
    op.pTo = None
    op.fFlags = fof_allowundo | fof_noconfirmation | fof_silent | fof_noerrorui

    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if result != 0 or op.fAnyOperationsAborted:
        raise OSError(f"移至資源回收筒失敗（錯誤碼：{result}）")


class DiskCleaner:
    """負責執行清理、整理分類與復原"""

    def __init__(self, dry_run: bool = True):
        self.dry_run = dry_run
        self.history_logs: List[ActionLog] = []

    def preview_clean_temp_files(self, temp_files: List[FileItem]) -> int:
        """整理預覽：回傳可節省的總容量 (bytes)"""
        return sum(f.size_bytes for f in temp_files)

    def clean_file(self, item: FileItem, use_recycle_bin: bool = True) -> ActionLog:
        """
        清理單一檔案：
        - dry_run=True 時僅模擬不異動磁碟
        - 命中白名單時拒絕刪除並記錄錯誤
        - 預設移至資源回收筒，確保可復原
        """
        if is_protected_path(item.path):
            log = ActionLog(
                action_type="SKIP_PROTECTED",
                source_path=item.path,
                success=False,
                error_msg="受白名單保護的檔案，禁止刪除",
            )
            self.history_logs.append(log)
            return log

        if self.dry_run:
            log = ActionLog(action_type="DELETE_PREVIEW", source_path=item.path, success=True)
            self.history_logs.append(log)
            return log

        try:
            if not item.path.exists():
                raise FileNotFoundError(f"檔案不存在：{item.path}")

            if use_recycle_bin and sys.platform == "win32":
                _send_to_windows_recycle_bin(item.path)
                action = "RECYCLE"
            else:
                item.path.unlink()
                action = "DELETE"

            log = ActionLog(action_type=action, source_path=item.path, success=True)
        except Exception as e:
            log = ActionLog(
                action_type="RECYCLE" if use_recycle_bin else "DELETE",
                source_path=item.path,
                success=False,
                error_msg=str(e),
            )

        self.history_logs.append(log)
        return log

    def clean_selected_files(
        self, items: List[FileItem], use_recycle_bin: bool = True
    ) -> List[ActionLog]:
        """批次清理使用者勾選的檔案清單"""
        return [self.clean_file(item, use_recycle_bin=use_recycle_bin) for item in items]

    def clean_temp_file(self, item: FileItem) -> ActionLog:
        """刪除單一暫存檔 (保留既有介面相容性，預設永久刪除或 dry_run)"""
        if self.dry_run:
            return ActionLog(action_type="DELETE_PREVIEW", source_path=item.path, success=True)

        try:
            item.path.unlink(missing_ok=True)
            log = ActionLog(action_type="DELETE", source_path=item.path, success=True)
        except Exception as e:
            log = ActionLog(action_type="DELETE", source_path=item.path, success=False, error_msg=str(e))

        self.history_logs.append(log)
        return log

    def move_file_with_undo(self, source: Path, destination: Path) -> ActionLog:
        """移動檔案至目標分類資料夾，並寫入還原紀錄"""
        if self.dry_run:
            return ActionLog(action_type="MOVE_PREVIEW", source_path=source, target_path=destination, success=True)

        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source), str(destination))
            log = ActionLog(action_type="MOVE", source_path=source, target_path=destination, success=True)
        except Exception as e:
            log = ActionLog(action_type="MOVE", source_path=source, target_path=destination, success=False, error_msg=str(e))

        self.history_logs.append(log)
        return log
