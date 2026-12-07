"""
tests/test_organizer.py
檔案分類與整理規則單元測試（模擬下載資料夾）
"""
from services.organizer import FileOrganizer


def test_organize_downloads_categories(tmp_path):
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    (downloads / "photo.jpg").write_text("img", encoding="utf-8")
    (downloads / "movie.mp4").write_text("vid", encoding="utf-8")
    (downloads / "report.pdf").write_text("doc", encoding="utf-8")
    (downloads / "backup.zip").write_text("zip", encoding="utf-8")
    (downloads / "setup.exe").write_text("exe", encoding="utf-8")
    (downloads / "song.mp3").write_text("aud", encoding="utf-8")
    (downloads / "unknown.xyz").write_text("other", encoding="utf-8")

    organizer = FileOrganizer(source_dir=downloads, dry_run=False)
    logs = organizer.organize()

    assert len(logs) == 7
    assert all(log.success for log in logs)
    assert (downloads / "Images" / "photo.jpg").exists()
    assert (downloads / "Videos" / "movie.mp4").exists()
    assert (downloads / "Documents" / "report.pdf").exists()
    assert (downloads / "Archives" / "backup.zip").exists()
    assert (downloads / "Installers" / "setup.exe").exists()
    assert (downloads / "Audio" / "song.mp3").exists()
    assert (downloads / "Others" / "unknown.xyz").exists()


def test_organize_conflict_rename(tmp_path):
    downloads = tmp_path / "Downloads"
    docs_dir = downloads / "Documents"
    docs_dir.mkdir(parents=True)

    (docs_dir / "report.pdf").write_text("old report", encoding="utf-8")
    (docs_dir / "report (1).pdf").write_text("second report", encoding="utf-8")
    (downloads / "report.pdf").write_text("newest report", encoding="utf-8")

    organizer = FileOrganizer(source_dir=downloads, dry_run=False)
    logs = organizer.organize()

    assert len(logs) == 1
    assert logs[0].success is True
    assert (docs_dir / "report.pdf").read_text(encoding="utf-8") == "old report"
    assert (docs_dir / "report (1).pdf").read_text(encoding="utf-8") == "second report"
    assert (docs_dir / "report (2).pdf").read_text(encoding="utf-8") == "newest report"


def test_organize_custom_target_and_categories(tmp_path):
    downloads = tmp_path / "Downloads"
    sorted_dir = tmp_path / "CustomSorted"
    downloads.mkdir()
    (downloads / "notes.md").write_text("# notes", encoding="utf-8")

    custom_rules = {"Markdown": {".MD"}}
    organizer = FileOrganizer(
        source_dir=downloads,
        target_root=sorted_dir,
        custom_categories=custom_rules,
        dry_run=False,
    )
    logs = organizer.organize()

    assert len(logs) == 1
    assert (sorted_dir / "Markdown" / "notes.md").exists()
    assert not (downloads / "notes.md").exists()


def test_organize_dry_run_does_not_move(tmp_path):
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    (downloads / "photo.png").write_text("img", encoding="utf-8")

    organizer = FileOrganizer(source_dir=downloads, dry_run=True)
    logs = organizer.organize()

    assert len(logs) == 1
    assert logs[0].action_type == "MOVE_PREVIEW"
    assert (downloads / "photo.png").exists()
    assert not (downloads / "Images").exists()
