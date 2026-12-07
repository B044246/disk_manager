"""
services/organizer.py
檔案分類與整理模組：
- 依副檔名自動分類（支援自訂分類與目標路徑）
- 目標檔名衝突時自動重新命名，防止覆蓋
"""
from pathlib import Path
from typing import Dict, List, Optional
from core.models import ActionLog
from services.cleaner import DiskCleaner

DEFAULT_CATEGORIES: Dict[str, set[str]] = {
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg"},
    "Videos": {".mp4", ".mkv", ".avi", ".mov", ".wmv"},
    "Documents": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".md", ".csv"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "Installers": {".exe", ".msi", ".msix"},
    "Audio": {".mp3", ".wav", ".flac", ".aac", ".ogg"},
}


class FileOrganizer:
    """負責將來源資料夾依副檔名分類整理至目標目錄"""

    def __init__(
        self,
        source_dir: Path,
        target_root: Optional[Path] = None,
        custom_categories: Optional[Dict[str, set[str]]] = None,
        dry_run: bool = True,
    ):
        self.source_dir = Path(source_dir)
        self.target_root = Path(target_root) if target_root else self.source_dir
        self.categories = (
            {cat: {ext.lower() for ext in exts} for cat, exts in custom_categories.items()}
            if custom_categories is not None
            else DEFAULT_CATEGORIES
        )
        self.cleaner = DiskCleaner(dry_run=dry_run)

    def get_category(self, file_path: Path) -> str:
        """根據副檔名回傳分類資料夾名稱，找不到則歸類為 Others"""
        ext = file_path.suffix.lower()
        for category, extensions in self.categories.items():
            if ext in extensions:
                return category
        return "Others"

    def resolve_conflict_path(self, dest_path: Path) -> Path:
        """若目標檔案已存在，自動改名為 name (1).ext、name (2).ext... 防止覆蓋"""
        if not dest_path.exists():
            return dest_path

        counter = 1
        while True:
            new_name = f"{dest_path.stem} ({counter}){dest_path.suffix}"
            candidate = dest_path.with_name(new_name)
            if not candidate.exists():
                return candidate
            counter += 1

    def organize(self) -> List[ActionLog]:
        """整理來源資料夾第一層的檔案，並回傳移動紀錄"""
        if not self.source_dir.exists() or not self.source_dir.is_dir():
            return []

        logs: List[ActionLog] = []
        for item in self.source_dir.iterdir():
            if not item.is_file():
                continue  # 略過子資料夾，避免重複掃進已分類目錄

            category = self.get_category(item)
            raw_dest = self.target_root / category / item.name
            safe_dest = self.resolve_conflict_path(raw_dest)

            log = self.cleaner.move_file_with_undo(item, safe_dest)
            logs.append(log)

        return logs
