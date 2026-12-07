"""
main.py
硬碟整理管家入口：
- 預設啟動 Tkinter 圖形介面 (`python main.py`)
- 加上 `--cli [資料夾路徑]` 可在終端機執行掃描與分析報告
"""
import argparse
from pathlib import Path

from core.models import format_size
from services.analyzer import DiskAnalyzer
from ui.app_window import launch_gui


def run_cli(target: Path) -> None:
    print("=" * 60)
    print(" 硬碟整理管家 (Disk Manager) - CLI 掃描分析模式")
    print("=" * 60)
    print(f"[*] 掃描目標：{target.resolve()}")

    analyzer = DiskAnalyzer(unused_days=180, download_days=30)
    try:
        summary = analyzer.analyze_folders([target])
    except (FileNotFoundError, NotADirectoryError) as err:
        print(f"\n[錯誤] {err}")
        return

    print(f"\n[統計摘要]")
    print(f"  - 總檔案數：{summary.total_files}")
    print(f"  - 重複檔案數：{summary.duplicate_count}")
    print(f"  - 建議清理項目：{len(summary.candidates)}")
    print(f"  - 預計可釋放空間：{format_size(summary.reclaimable_bytes)}")

    if summary.candidates:
        print("\n[建議清理清單（前 15 筆）]")
        for item in summary.candidates[:15]:
            print(
                f"  - [{item.category} | {item.risk_level}] "
                f"{item.name} ({item.size_readable}) | 最後存取：{item.accessed_time_display}"
            )
            print(f"    路徑：{item.path}")

    if summary.errors:
        print(f"\n[掃描錯誤報告] 共 {len(summary.errors)} 筆：")
        for err in summary.errors:
            print(f"  - {err.path}: {err.error}")


def main() -> None:
    parser = argparse.ArgumentParser(description="硬碟整理管家 (Disk Manager)")
    parser.add_argument("--cli", nargs="?", const=".", help="以終端機模式掃描指定資料夾")
    args = parser.parse_args()

    if args.cli is not None:
        run_cli(Path(args.cli))
    else:
        launch_gui()


if __name__ == "__main__":
    main()
