"""
tests/test_scanner.py
掃描與分析模組單元測試（Day 1 驗收）
"""
from datetime import datetime
from pathlib import Path
from core.config import ensure_windows, is_protected_path
from services.scanner import DiskScanner


def test_config_windows_and_whitelist(tmp_path):
    ensure_windows()
    assert is_protected_path(Path(r"C:\Windows\System32\cmd.exe")) is True
    assert is_protected_path(tmp_path / ".git" / "config") is True
    assert is_protected_path(tmp_path / "script.py") is True
    assert is_protected_path(tmp_path / "script.ps1") is True
    assert is_protected_path(tmp_path / "my.git_backup" / "junk.tmp") is False


def test_scanner_accessed_time_and_disk_usage(tmp_path):
    sample = tmp_path / "hello.txt"
    sample.write_text("hello", encoding="utf-8")

    scanner = DiskScanner(tmp_path)
    files = scanner.scan_all_files()
    assert len(files) == 1
    assert isinstance(files[0].accessed_time, datetime)

    usage = scanner.get_disk_usage()
    assert usage.total_bytes > 0
    assert usage.used_bytes >= 0
    assert usage.free_bytes >= 0
    assert usage.free_bytes <= usage.total_bytes
    assert 0.0 <= usage.used_percent <= 100.0


def test_scanner_find_large_files(tmp_path):
    small = tmp_path / "small.bin"
    large = tmp_path / "large.bin"
    small.write_bytes(b"a" * 100)
    large.write_bytes(b"b" * (2 * 1024 * 1024))  # 2 MB

    scanner = DiskScanner(tmp_path)
    found = scanner.find_large_files(min_size_mb=1.0)
    assert len(found) == 1
    assert found[0].path == large


def test_scanner_find_duplicate_files(tmp_path):
    dup1 = tmp_path / "a.txt"
    dup2 = tmp_path / "sub" / "b.txt"
    unique = tmp_path / "c.txt"
    empty1 = tmp_path / "empty1.txt"
    empty2 = tmp_path / "empty2.txt"

    dup2.parent.mkdir()
    dup1.write_text("same-content", encoding="utf-8")
    dup2.write_text("same-content", encoding="utf-8")
    unique.write_text("diff-content", encoding="utf-8")
    empty1.write_bytes(b"")
    empty2.write_bytes(b"")

    scanner = DiskScanner(tmp_path)
    dups = scanner.find_duplicate_files()
    assert len(dups) == 1
    dup_paths = {item.path for group in dups.values() for item in group}
    assert dup_paths == {dup1, dup2}
