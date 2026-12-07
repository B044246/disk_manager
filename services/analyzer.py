"""
services/analyzer.py
檔案分析模組：
- 整合多資料夾掃描與錯誤蒐集
- 判定重複檔案（先比對大小，再計算 SHA-256）
- 判定暫存檔、下載資料夾舊檔、久未使用檔案
- 結合白名單標記風險程度並產出統計摘要
"""
import hashlib
import tempfile
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from core.config import is_protected_path
from core.models import FileItem, ScanError, ScanSummary
from services.scanner import DiskScanner


class DiskAnalyzer:
    """負責分析掃描結果並產生建議清理清單與空間統計"""

    def __init__(
        self,
        unused_days: int = 180,
        download_days: int = 30,
        temp_root: Optional[Path] = None,
        downloads_root: Optional[Path] = None,
    ):
        self.unused_days = unused_days
        self.download_days = download_days
        self._temp_root = (temp_root or Path(tempfile.gettempdir())).resolve()
        self._downloads_root = (downloads_root or (Path.home() / "Downloads")).resolve()

    @staticmethod
    def _compute_sha256(file_path: Path, chunk_size: int = 65536) -> str:
        hasher = hashlib.sha256()
        with open(file_path, "rb") as f:
            while chunk := f.read(chunk_size):
                hasher.update(chunk)
        return hasher.hexdigest()

    @staticmethod
    def _last_active_time(item: FileItem) -> datetime:
        if item.accessed_time is None:
            return item.modified_time
        return max(item.modified_time, item.accessed_time)

    def _is_in_dir(self, file_path: Path, root_dir: Path) -> bool:
        try:
            resolved = file_path.resolve()
            return resolved == root_dir or resolved.is_relative_to(root_dir)
        except OSError:
            return False

    def _find_duplicates(
        self, files: List[FileItem], errors: List[ScanError]
    ) -> Dict[str, List[FileItem]]:
        size_groups: Dict[int, List[FileItem]] = defaultdict(list)
        for item in files:
            if item.size_bytes > 0:
                size_groups[item.size_bytes].append(item)

        hash_groups: Dict[str, List[FileItem]] = defaultdict(list)
        for items in size_groups.values():
            if len(items) < 2:
                continue
            for item in items:
                try:
                    digest = self._compute_sha256(item.path)
                    hash_groups[digest].append(item)
                except PermissionError:
                    errors.append(ScanError(path=item.path, error="計算雜湊時權限不足"))
                except OSError as err:
                    errors.append(ScanError(path=item.path, error=str(err)))

        return {h: grp for h, grp in hash_groups.items() if len(grp) >= 2}

    def analyze_folders(
        self,
        folders: Iterable[Path],
        now: Optional[datetime] = None,
    ) -> ScanSummary:
        """
        掃描並分析一或多個資料夾，回傳完整 ScanSummary。
        若任何指定資料夾不存在或非資料夾，將拋出 FileNotFoundError / NotADirectoryError。
        """
        target_dirs = [Path(p) for p in folders]
        all_files: List[FileItem] = []
        errors: List[ScanError] = []
        seen_paths: set[Path] = set()

        for folder in target_dirs:
            scanner = DiskScanner(folder)
            scanned, scan_errors = scanner.scan_with_errors()
            errors.extend(scan_errors)
            for item in scanned:
                resolved = item.path.resolve()
                if resolved not in seen_paths:
                    seen_paths.add(resolved)
                    all_files.append(item)

        return self.analyze_files(all_files, target_dirs=target_dirs, errors=errors, now=now)

    def analyze_files(
        self,
        files: List[FileItem],
        target_dirs: Optional[List[Path]] = None,
        errors: Optional[List[ScanError]] = None,
        now: Optional[datetime] = None,
    ) -> ScanSummary:
        """對已掃描的檔案清單執行分類與統計"""
        ref_now = now or datetime.now()
        unused_deadline = ref_now - timedelta(days=self.unused_days)
        download_deadline = ref_now - timedelta(days=self.download_days)
        all_errors = list(errors) if errors else []

        duplicate_groups = self._find_duplicates(files, all_errors)
        duplicate_map: Dict[Path, str] = {}
        duplicate_redundant_count = 0
        duplicate_reclaimable = 0

        for digest, group in duplicate_groups.items():
            short_id = digest[:8]
            # 依修改時間排序，保留最舊的一份作為參考，其餘計入重複可釋放空間
            group.sort(key=lambda f: f.modified_time)
            duplicate_redundant_count += len(group) - 1
            duplicate_reclaimable += sum(f.size_bytes for f in group[1:])
            for item in group:
                duplicate_map[item.path.resolve()] = short_id

        candidates: List[FileItem] = []
        category_bytes: Dict[str, int] = defaultdict(int)
        non_dup_reclaimable = 0

        for item in files:
            resolved = item.path.resolve()
            is_dup = resolved in duplicate_map
            in_temp = item.is_temp or self._is_in_dir(resolved, self._temp_root)
            in_downloads = self._is_in_dir(resolved, self._downloads_root)
            last_active = self._last_active_time(item)

            if is_dup:
                item.category = "重複檔案"
                item.risk_level = "medium"
                item.duplicate_group = duplicate_map[resolved]
            elif in_temp:
                item.category = "暫存檔"
                item.risk_level = "low"
            elif in_downloads and last_active < download_deadline:
                item.category = "下載舊檔"
                item.risk_level = "medium"
            elif last_active < unused_deadline:
                item.category = "久未使用"
                item.risk_level = "high"
            else:
                continue  # 正常使用中的檔案不列入建議清理清單

            if is_protected_path(resolved):
                item.risk_level = "protected"

            candidates.append(item)
            category_bytes[item.category] += item.size_bytes
            if not is_dup and item.risk_level != "protected":
                non_dup_reclaimable += item.size_bytes

        # 依檔案大小由大到小排序，方便優先檢視大檔案
        candidates.sort(key=lambda f: f.size_bytes, reverse=True)

        return ScanSummary(
            target_dirs=target_dirs or [],
            total_files=len(files),
            candidates=candidates,
            duplicate_groups=duplicate_groups,
            duplicate_count=duplicate_redundant_count,
            reclaimable_bytes=duplicate_reclaimable + non_dup_reclaimable,
            category_bytes=dict(category_bytes),
            errors=all_errors,
        )
