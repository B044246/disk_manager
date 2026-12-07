"""
core/models.py
定義檔案資訊、掃描結果與操作動作的資料模型
"""
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional


@dataclass
class FileItem:
    """單一檔案資料模型 (消除字典鍵名錯別字帶來的屎山問題)"""
    path: Path
    size_bytes: int
    modified_time: datetime
    extension: str = ""
    is_empty: bool = False
    is_temp: bool = False
    accessed_time: Optional[datetime] = None
    category: str = "未分類"
    risk_level: str = "low"  # "low" | "medium" | "high" | "protected"
    duplicate_group: Optional[str] = None

    def __post_init__(self):
        if not self.extension and self.path.suffix:
            self.extension = self.path.suffix.lower()

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def accessed_time_display(self) -> str:
        """若無法取得最後存取時間，依規格顯示 N/A"""
        if self.accessed_time is None:
            return "N/A"
        return self.accessed_time.strftime("%Y-%m-%d %H:%M")

    @property
    def size_readable(self) -> str:
        """可讀的大小字串 (KB, MB, GB)"""
        return format_size(self.size_bytes)


def format_size(size_bytes: int | float) -> str:
    """將位元組數轉換為人類可讀格式"""
    bytes_val = float(size_bytes)
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if bytes_val < 1024.0:
            return f"{bytes_val:.1f} {unit}"
        bytes_val /= 1024.0
    return f"{bytes_val:.1f} PB"


@dataclass
class ScanError:
    """掃描過程中無法讀取的項目紀錄"""
    path: Path
    error: str


@dataclass
class ScanSummary:
    """掃描與分析後的完整統計摘要"""
    target_dirs: List[Path]
    total_files: int
    candidates: List[FileItem]
    duplicate_groups: Dict[str, List[FileItem]]
    duplicate_count: int
    reclaimable_bytes: int
    category_bytes: Dict[str, int]
    errors: List[ScanError] = field(default_factory=list)


@dataclass
class ActionLog:
    """記錄移動、刪除或備份的操作紀錄，支援還原功能"""
    action_type: str  # "MOVE", "DELETE", "BACKUP"
    source_path: Path
    target_path: Optional[Path] = None
    timestamp: datetime = field(default_factory=datetime.now)
    success: bool = True
    error_msg: str = ""

@dataclass
class DiskUsageInfo:
    '''硬碟容量資訊'''
    total_bytes: int
    used_bytes: int
    free_bytes: int

    @property
    def used_percent(self) -> float:
        if self.total_bytes == 0:
            return 0.0
        return round((self.used_bytes / self.total_bytes) * 100, 2)
