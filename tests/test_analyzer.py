"""
tests/test_analyzer.py
驗證掃描錯誤處理、重複/暫存/久未使用分析、N/A 顯示與白名單防護
"""
from datetime import datetime, timedelta
from pathlib import Path
import pytest

from core.models import FileItem
from services.analyzer import DiskAnalyzer
from services.cleaner import DiskCleaner
from services.scanner import DiskScanner


def test_scan_with_errors_invalid_paths(tmp_path: Path):
    missing = tmp_path / "does_not_exist"
    with pytest.raises(FileNotFoundError):
        DiskScanner(missing).scan_with_errors()

    single_file = tmp_path / "note.txt"
    single_file.write_text("hello", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        DiskScanner(single_file).scan_with_errors()


def test_analyzer_duplicates_temp_and_old_files(tmp_path: Path):
    now = datetime(2026, 12, 1, 12, 0, 0)

    # 1. 重複檔案（內容相同、檔名不同）
    dup1 = tmp_path / "report.txt"
    dup2 = tmp_path / "report_copy.txt"
    dup1.write_text("duplicate content 12345", encoding="utf-8")
    dup2.write_text("duplicate content 12345", encoding="utf-8")

    # 2. 暫存檔
    tmp_file = tmp_path / "cache_data.tmp"
    tmp_file.write_text("temp bytes", encoding="utf-8")

    # 3. 久未使用檔案（200 天前）
    old_file = tmp_path / "archive.zip"
    old_file.write_bytes(b"0" * 1024)

    # 4. 正常使用中檔案（不應列入清理清單）
    fresh_file = tmp_path / "active.txt"
    fresh_file.write_text("fresh", encoding="utf-8")

    items = [
        FileItem(path=dup1, size_bytes=dup1.stat().st_size, modified_time=now - timedelta(days=5), accessed_time=now - timedelta(days=2)),
        FileItem(path=dup2, size_bytes=dup2.stat().st_size, modified_time=now - timedelta(days=1), accessed_time=now - timedelta(days=1)),
        FileItem(path=tmp_file, size_bytes=tmp_file.stat().st_size, modified_time=now, accessed_time=now, is_temp=True),
        FileItem(path=old_file, size_bytes=1024, modified_time=now - timedelta(days=200), accessed_time=None),
        FileItem(path=fresh_file, size_bytes=fresh_file.stat().st_size, modified_time=now, accessed_time=now),
    ]

    summary = DiskAnalyzer(
        unused_days=180,
        temp_root=tmp_path / "_isolated_temp",
        downloads_root=tmp_path / "_isolated_downloads",
    ).analyze_files(items, now=now)

    assert summary.total_files == 5
    assert summary.duplicate_count == 1
    categories = {c.name: c for c in summary.candidates}
    assert "report.txt" in categories and categories["report.txt"].category == "重複檔案"
    assert "report_copy.txt" in categories and categories["report_copy.txt"].category == "重複檔案"
    assert "cache_data.tmp" in categories and categories["cache_data.tmp"].category == "暫存檔"
    assert "archive.zip" in categories and categories["archive.zip"].category == "久未使用"
    assert categories["archive.zip"].accessed_time_display == "N/A"
    assert "active.txt" not in categories


def test_cleaner_blocks_protected_files(tmp_path: Path):
    py_file = tmp_path / "important_script.py"
    py_file.write_text("print('keep me')", encoding="utf-8")

    item = FileItem(path=py_file, size_bytes=py_file.stat().st_size, modified_time=datetime.now())
    cleaner = DiskCleaner(dry_run=False)
    log = cleaner.clean_file(item, use_recycle_bin=False)

    assert not log.success
    assert log.action_type == "SKIP_PROTECTED"
    assert py_file.exists()
