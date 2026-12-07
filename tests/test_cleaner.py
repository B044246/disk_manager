"""
tests/test_cleaner.py
硬碟管家單元測試
"""
import pytest
from pathlib import Path
from core.models import FileItem
from services.cleaner import DiskCleaner
from services.scanner import DiskScanner
from datetime import datetime


def test_file_item_size_readable():
    item = FileItem(
        path=Path("sample.txt"),
        size_bytes=1024 * 1024 * 5,  # 5 MB
        modified_time=datetime.now()
    )
    assert "5.0 MB" in item.size_readable


def test_cleaner_dry_run_safety():
    cleaner = DiskCleaner(dry_run=True)
    item = FileItem(
        path=Path("non_existent.tmp"),
        size_bytes=2048,
        modified_time=datetime.now()
    )
    log = cleaner.clean_temp_file(item)
    assert log.action_type == "DELETE_PREVIEW"
    assert log.success is True


def test_scanner_basic(tmp_path):
    # 建立臨時測試檔案
    temp_file = tmp_path / "test.tmp"
    temp_file.write_text("dummy")

    scanner = DiskScanner(tmp_path)
    files = scanner.scan_all_files()
    assert len(files) == 1
    assert files[0].is_temp is True
