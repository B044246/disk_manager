"""
services/scanner.py
掃描與分析模組：
- 掃描指定目錄
- 分析無用檔案、暫存檔、空資料夾
- 衛語句避免巢狀 if-else
"""
import os
import hashlib
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from collections import defaultdict
from typing import Dict, List, Tuple
from core.models import DiskUsageInfo, FileItem, ScanError

TEMP_EXTENSIONS = {".tmp", ".temp", ".bak", ".log", ".crdownload", ".part", ".old", ".cache"}


class DiskScanner:
    """負責掃描與歸類檔案"""

    def __init__(self, target_dir: Path, ignore_dirs: Tuple[str, ...] = (".git", ".venv", "node_modules", "$RECYCLE.BIN")):
        self.target_dir = Path(target_dir)
        self.ignore_dirs = set(ignore_dirs)

    def scan_all_files(self) -> List[FileItem]:
        """遞迴掃描所有有效檔案（遇無法存取的檔案自動略過）"""
        if not self.target_dir.exists() or not self.target_dir.is_dir():
            return []
        files, _ = self.scan_with_errors()
        return files

    def scan_with_errors(self) -> Tuple[List[FileItem], List[ScanError]]:
        """
        遞迴掃描指定資料夾，先完成所有可讀取檔案，並彙整錯誤清單。
        若目標路徑不存在或非資料夾，立即拋出對應例外。
        """
        if not self.target_dir.exists():
            raise FileNotFoundError(f"找不到資料夾：{self.target_dir}")
        if not self.target_dir.is_dir():
            raise NotADirectoryError(f"指定的路徑不是資料夾：{self.target_dir}")

        file_items: List[FileItem] = []
        errors: List[ScanError] = []

        def _on_walk_error(err: OSError) -> None:
            err_path = Path(err.filename) if err.filename else self.target_dir
            errors.append(ScanError(path=err_path, error=str(err)))

        for root, dirs, files in os.walk(self.target_dir, onerror=_on_walk_error):
            # 排除特定系統目錄 (原地過濾以避免無謂遞迴)
            dirs[:] = [d for d in dirs if d not in self.ignore_dirs]

            for file_name in files:
                file_path = Path(root) / file_name
                try:
                    stat = file_path.stat()
                    accessed = datetime.fromtimestamp(stat.st_atime) if stat.st_atime else None
                    item = FileItem(
                        path=file_path,
                        size_bytes=stat.st_size,
                        modified_time=datetime.fromtimestamp(stat.st_mtime),
                        accessed_time=accessed,
                        is_empty=(stat.st_size == 0),
                        is_temp=self._is_temp_name(file_path),
                    )
                    file_items.append(item)
                except PermissionError:
                    errors.append(ScanError(path=file_path, error="沒有權限讀取"))
                except OSError as err:
                    errors.append(ScanError(path=file_path, error=str(err)))

        return file_items, errors

    @staticmethod
    def _is_temp_name(file_path: Path) -> bool:
        name_lower = file_path.name.lower()
        return (
            file_path.suffix.lower() in TEMP_EXTENSIONS
            or "temp" in name_lower
            or "cache" in name_lower
        )

    def find_old_unused_files(self, days_unused: int = 60) -> List[FileItem]:
        """找出超過指定天數未曾修改或開啟的檔案"""
        all_files = self.scan_all_files()
        threshold_date = datetime.now() - timedelta(days=days_unused)
        result: List[FileItem] = []
        for f in all_files:
            last_active = max(f.modified_time, f.accessed_time) if f.accessed_time else f.modified_time
            if last_active < threshold_date:
                result.append(f)
        return result

    def find_empty_folders(self) -> List[Path]:
        """找出所有空資料夾"""
        empty_dirs = []
        for root, dirs, files in os.walk(self.target_dir, topdown=False):
            current_dir = Path(root)
            if any(part in self.ignore_dirs for part in current_dir.parts):
                continue
            # 如果裡面沒有檔案也沒有子目錄，即為空資料夾
            if not any(current_dir.iterdir()):
                empty_dirs.append(current_dir)
        return empty_dirs

    def get_disk_usage(self) -> DiskUsageInfo:
        """讀取目標目錄所在磁碟的總容量、已用與剩餘空間"""
        usage = shutil.disk_usage(self.target_dir)
        return DiskUsageInfo(
            total_bytes=usage.total,
            used_bytes=usage.used,
            free_bytes=usage.free,
        )

    def find_large_files(self, min_size_mb: float = 100.0) -> List[FileItem]:
        """找出大於指定 MB 數的檔案，並依大小由大到小排序"""
        min_bytes = min_size_mb * 1024 * 1024
        large_files = [f for f in self.scan_all_files() if f.size_bytes >= min_bytes]
        return sorted(large_files, key=lambda f: f.size_bytes, reverse=True)

    def _compute_sha256(self, file_path: Path, chunk_size: int = 8192) -> str:
        """分塊讀取檔案並計算 SHA-256 雜湊值"""
        hasher = hashlib.sha256()
        with open(file_path, "rb") as f:
            while chunk := f.read(chunk_size):
                hasher.update(chunk)
        return hasher.hexdigest()

    def find_duplicate_files(self) -> Dict[str, List[FileItem]]:
        """先依檔案大小分組，再以 SHA-256 找出真正重複的檔案"""
        size_groups: Dict[int, List[FileItem]] = defaultdict(list)
        for item in self.scan_all_files():
            if item.size_bytes > 0:  # 排除 0 bytes 空檔
                size_groups[item.size_bytes].append(item)

        hash_groups: Dict[str, List[FileItem]] = defaultdict(list)
        for items in size_groups.values():
            if len(items) < 2:
                continue  # 大小獨一無二的檔案，不可能重複，直接跳過！
            for item in items:
                try:
                    file_hash = self._compute_sha256(item.path)
                    hash_groups[file_hash].append(item)
                except (PermissionError, FileNotFoundError):
                    continue

        # 只保留真正有 2 份以上的群組
        return {h: files for h, files in hash_groups.items() if len(files) >= 2}
