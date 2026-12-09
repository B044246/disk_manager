"""
ui/app_window.py
硬碟整理管家圖形介面 (Tkinter)：
- 手動輸入 / 按鈕選擇資料夾 + 預設常見位置掃描
- 空間分布橫條圖 (Canvas) + 統計摘要
- 可勾選、可排序、顏色標示風險的檔案清單表格
- 刪除前二次確認防呆 + 預設移至資源回收筒
"""
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Dict, List, Optional

from core.config import get_common_folders
from core.models import FileItem, ScanError, ScanSummary, format_size
from services.analyzer import DiskAnalyzer
from services.cleaner import DiskCleaner


RISK_LABELS = {
    "low": "低風險（建議清理）",
    "medium": "中風險（請確認）",
    "high": "高風險（謹慎刪除）",
    "protected": "受保護（不可刪除）",
}

CATEGORY_COLORS = {
    "暫存檔": "#4CAF50",
    "重複檔案": "#FF9800",
    "下載舊檔": "#2196F3",
    "久未使用": "#F44336",
}


class DiskManagerApp:
    """硬碟整理管家主視窗"""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("硬碟整理管家 (Disk Manager)")
        self.root.geometry("1120x740")
        self.root.minsize(940, 620)

        self.common_folders = get_common_folders()
        self.common_vars: Dict[str, tk.BooleanVar] = {}
        self.path_var = tk.StringVar()
        self.unused_days_var = tk.IntVar(value=180)
        self.download_days_var = tk.IntVar(value=30)
        self.recycle_bin_var = tk.BooleanVar(value=True)
        self.dry_run_var = tk.BooleanVar(value=False)

        self.current_summary: Optional[ScanSummary] = None
        self.item_by_iid: Dict[str, FileItem] = {}
        self.checked_iids: set[str] = set()
        self.sort_reverse: Dict[str, bool] = {}

        self._configure_styles()
        self._build_ui()

    def _configure_styles(self) -> None:
        bg_main = "#F5F7FA"
        text_primary = "#1E293B"
        accent_blue = "#1976D2"
        danger_red = "#D32F2F"
        border_color = "#CBD5E1"

        self.root.configure(bg=bg_main)
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")

        style.configure("TFrame", background=bg_main)
        style.configure("TLabelframe", background=bg_main, bordercolor=border_color)
        style.configure(
            "TLabelframe.Label",
            background=bg_main,
            foreground="#0F172A",
            font=("Microsoft JhengHei UI", 10, "bold"),
        )
        style.configure("TLabel", background=bg_main, foreground=text_primary, font=("Microsoft JhengHei UI", 9))
        style.configure("Status.TLabel", background=bg_main, foreground="#0F172A", font=("Microsoft JhengHei UI", 10, "bold"))
        style.configure("Scanning.TLabel", background=bg_main, foreground=accent_blue, font=("Microsoft JhengHei UI", 10, "bold"))
        style.configure("Selected.TLabel", background=bg_main, foreground=accent_blue, font=("Microsoft JhengHei UI", 9, "bold"))
        style.configure("TCheckbutton", background=bg_main, foreground=text_primary, font=("Microsoft JhengHei UI", 9))
        style.configure("TEntry", padding=4)
        style.configure("TSpinbox", padding=3)

        style.configure("TButton", font=("Microsoft JhengHei UI", 9), padding=(10, 5))
        style.configure(
            "Primary.TButton",
            background=accent_blue,
            foreground="#FFFFFF",
            font=("Microsoft JhengHei UI", 9, "bold"),
            padding=(12, 5),
        )
        style.map(
            "Primary.TButton",
            background=[("active", "#1565C0"), ("disabled", "#94A3B8")],
            foreground=[("disabled", "#F8FAFC")],
        )

        style.configure(
            "Danger.TButton",
            background=danger_red,
            foreground="#FFFFFF",
            font=("Microsoft JhengHei UI", 9, "bold"),
            padding=(12, 5),
        )
        style.map(
            "Danger.TButton",
            background=[("active", "#B71C1C"), ("disabled", "#94A3B8")],
            foreground=[("disabled", "#F8FAFC")],
        )

        style.configure(
            "Treeview",
            font=("Microsoft JhengHei UI", 9),
            rowheight=26,
            background="#FFFFFF",
            fieldbackground="#FFFFFF",
            foreground=text_primary,
        )
        style.configure(
            "Treeview.Heading",
            font=("Microsoft JhengHei UI", 9, "bold"),
            background="#E2E8F0",
            foreground="#0F172A",
            padding=(6, 5),
        )
        style.map("Treeview.Heading", background=[("active", "#CBD5E1")])

        style.configure(
            "Scan.Horizontal.TProgressbar",
            troughcolor="#E2E8F0",
            background=accent_blue,
            thickness=8,
        )

    def _build_ui(self) -> None:
        main_frame = ttk.Frame(self.root, padding=12)
        main_frame.pack(fill=tk.BOTH, expand=True)

        self._build_scope_panel(main_frame)
        self._build_summary_and_chart_panel(main_frame)
        self._build_table_panel(main_frame)
        self._build_action_bar(main_frame)

    def _build_scope_panel(self, parent: ttk.Frame) -> None:
        scope_frame = ttk.LabelFrame(parent, text="1. 選擇掃描範圍", padding=10)
        scope_frame.pack(fill=tk.X, pady=(0, 8))

        # 手動輸入 / 瀏覽資料夾
        path_row = ttk.Frame(scope_frame)
        path_row.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(path_row, text="指定資料夾：").pack(side=tk.LEFT)
        path_entry = ttk.Entry(path_row, textvariable=self.path_var)
        path_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 6))

        ttk.Button(path_row, text="瀏覽...", command=self._browse_folder).pack(side=tk.LEFT, padx=(0, 6))
        self.scan_btn = ttk.Button(
            path_row, text="開始掃描指定路徑", command=self._start_scan_custom, style="Primary.TButton"
        )
        self.scan_btn.pack(side=tk.LEFT)

        # 常見位置 + 天數門檻
        common_row = ttk.Frame(scope_frame)
        common_row.pack(fill=tk.X)

        ttk.Label(common_row, text="常見位置：").pack(side=tk.LEFT)
        for label in self.common_folders:
            var = tk.BooleanVar(value=True)
            self.common_vars[label] = var
            ttk.Checkbutton(common_row, text=label, variable=var).pack(side=tk.LEFT, padx=(4, 8))

        self.scan_common_btn = ttk.Button(
            common_row, text="掃描勾選的常見位置", command=self._start_scan_common, style="Primary.TButton"
        )
        self.scan_common_btn.pack(side=tk.LEFT, padx=(6, 14))

        ttk.Label(common_row, text="久未使用天數：").pack(side=tk.LEFT)
        ttk.Spinbox(common_row, from_=1, to=3650, width=5, textvariable=self.unused_days_var).pack(
            side=tk.LEFT, padx=(2, 10)
        )
        ttk.Label(common_row, text="下載舊檔天數：").pack(side=tk.LEFT)
        ttk.Spinbox(common_row, from_=1, to=3650, width=5, textvariable=self.download_days_var).pack(
            side=tk.LEFT, padx=(2, 0)
        )

    def _build_summary_and_chart_panel(self, parent: ttk.Frame) -> None:
        mid_frame = ttk.Frame(parent)
        mid_frame.pack(fill=tk.X, pady=(0, 8))

        # 左側：統計摘要
        stats_frame = ttk.LabelFrame(mid_frame, text="2. 掃描統計摘要", padding=10)
        stats_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))

        self.status_label = ttk.Label(stats_frame, text="狀態：尚未掃描", style="Status.TLabel")
        self.status_label.pack(anchor=tk.W, pady=(0, 4))

        self.progress_bar = ttk.Progressbar(
            stats_frame, mode="indeterminate", style="Scan.Horizontal.TProgressbar"
        )

        self.summary_label = ttk.Label(
            stats_frame,
            text="總檔案數：0  |  重複檔案：0  |  建議清理：0 筆  |  可釋放空間：0.0 B",
        )
        self.summary_label.pack(anchor=tk.W, pady=(0, 4))

        self.selected_label = ttk.Label(
            stats_frame,
            text="目前已勾選：0 筆（預計釋放 0.0 B）",
            style="Selected.TLabel",
        )
        self.selected_label.pack(anchor=tk.W)

        # 右側：空間分布圖表
        chart_frame = ttk.LabelFrame(mid_frame, text="空間分布圖表（依類別）", padding=8)
        chart_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.chart_canvas = tk.Canvas(chart_frame, height=110, bg="#FFFFFF", highlightthickness=1, highlightbackground="#CFD8DC")
        self.chart_canvas.pack(fill=tk.BOTH, expand=True)
        self.chart_canvas.bind("<Configure>", lambda _e: self._draw_chart())

    def _build_table_panel(self, parent: ttk.Frame) -> None:
        table_frame = ttk.LabelFrame(parent, text="3. 建議清理清單（點擊列可切換勾選，點擊表頭可排序）", padding=8)
        table_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        columns = ("checked", "name", "path", "size", "accessed", "category", "risk")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings", selectmode="browse")

        headings = {
            "checked": ("選取", 55, tk.CENTER),
            "name": ("檔名", 180, tk.W),
            "path": ("完整路徑", 340, tk.W),
            "size": ("大小", 95, tk.E),
            "accessed": ("最後存取時間", 135, tk.CENTER),
            "category": ("類別", 95, tk.CENTER),
            "risk": ("風險標示", 150, tk.CENTER),
        }
        for col, (title, width, anchor) in headings.items():
            self.tree.heading(col, text=title, command=lambda c=col: self._sort_by_column(c))
            self.tree.column(col, width=width, anchor=anchor)

        # 風險顏色標籤
        self.tree.tag_configure("low", background="#E8F5E9")
        self.tree.tag_configure("medium", background="#FFF8E1")
        self.tree.tag_configure("high", background="#FFEBEE")
        self.tree.tag_configure("protected", background="#ECEFF1", foreground="#607D8B")

        y_scroll = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        x_scroll = ttk.Scrollbar(table_frame, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)

        self.tree.bind("<Button-1>", self._on_tree_click)

    def _build_action_bar(self, parent: ttk.Frame) -> None:
        action_frame = ttk.Frame(parent)
        action_frame.pack(fill=tk.X)

        ttk.Button(action_frame, text="全選可清理項目", command=self._select_all_cleanable).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(action_frame, text="僅選低風險(暫存)", command=self._select_low_risk).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(action_frame, text="取消全選", command=self._deselect_all).pack(side=tk.LEFT, padx=(0, 12))

        self.error_btn = ttk.Button(action_frame, text="掃描錯誤報告 (0)", command=self._show_errors, state=tk.DISABLED)
        self.error_btn.pack(side=tk.LEFT)

        # 右側刪除控制與防呆選項
        self.delete_btn = ttk.Button(
            action_frame, text="清理已勾選檔案", command=self._confirm_and_delete, style="Danger.TButton"
        )
        self.delete_btn.pack(side=tk.RIGHT)

        ttk.Checkbutton(
            action_frame, text="模擬模式 (Dry-run 不實際刪檔)", variable=self.dry_run_var
        ).pack(side=tk.RIGHT, padx=(0, 12))
        ttk.Checkbutton(
            action_frame, text="移至資源回收筒（建議）", variable=self.recycle_bin_var
        ).pack(side=tk.RIGHT, padx=(0, 12))

    # --- 掃描邏輯 ---

    def _browse_folder(self) -> None:
        chosen = filedialog.askdirectory(title="選擇要掃描的資料夾")
        if chosen:
            self.path_var.set(chosen)

    def _start_scan_custom(self) -> None:
        raw_path = self.path_var.get().strip()
        if not raw_path:
            messagebox.showwarning("提示", "請先輸入資料夾路徑或點擊「瀏覽...」選擇資料夾。")
            return
        self._run_scan_async([Path(raw_path)])

    def _start_scan_common(self) -> None:
        selected_dirs = [
            path for label, path in self.common_folders.items() if self.common_vars[label].get()
        ]
        if not selected_dirs:
            messagebox.showwarning("提示", "請至少勾選一個常見位置。")
            return
        self._run_scan_async(selected_dirs)

    def _set_scanning_state(self, is_scanning: bool) -> None:
        state = tk.DISABLED if is_scanning else tk.NORMAL
        self.scan_btn.config(state=state)
        self.scan_common_btn.config(state=state)
        self.delete_btn.config(state=state)
        if is_scanning:
            self.status_label.config(text="狀態：正在掃描與分析檔案，請稍候...", style="Scanning.TLabel")
            if not self.progress_bar.winfo_ismapped():
                self.progress_bar.pack(fill=tk.X, pady=(2, 6), before=self.summary_label)
            self.progress_bar.start(12)
        else:
            self.progress_bar.stop()
            if self.progress_bar.winfo_ismapped():
                self.progress_bar.pack_forget()
            self.status_label.config(style="Status.TLabel")

    def _run_scan_async(self, folders: List[Path]) -> None:
        self._set_scanning_state(True)
        unused_days = max(1, int(self.unused_days_var.get()))
        download_days = max(1, int(self.download_days_var.get()))

        def _worker() -> None:
            try:
                analyzer = DiskAnalyzer(unused_days=unused_days, download_days=download_days)
                summary = analyzer.analyze_folders(folders)
                self.root.after(0, lambda: self._on_scan_complete(summary))
            except (FileNotFoundError, NotADirectoryError) as err:
                self.root.after(0, lambda e=err: self._on_scan_error(str(e)))
            except Exception as err:
                self.root.after(0, lambda e=err: self._on_scan_error(f"掃描時發生未預期錯誤：{e}"))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_scan_error(self, message: str) -> None:
        self._set_scanning_state(False)
        self.status_label.config(text="狀態：掃描失敗")
        messagebox.showerror("路徑或掃描錯誤", message)

    def _on_scan_complete(self, summary: ScanSummary) -> None:
        self._set_scanning_state(False)
        self.current_summary = summary
        self._populate_table(summary.candidates)
        self._refresh_summary_labels()
        self._draw_chart()

        err_count = len(summary.errors)
        self.error_btn.config(
            text=f"掃描錯誤報告 ({err_count})",
            state=tk.NORMAL if err_count > 0 else tk.DISABLED,
        )
        if err_count > 0:
            self.status_label.config(text=f"狀態：掃描完成（略過 {err_count} 個無法存取項目，可點擊報告查看）")
        else:
            self.status_label.config(text="狀態：掃描完成")

    # --- 表格與圖表更新 ---

    def _populate_table(self, candidates: List[FileItem]) -> None:
        self.tree.delete(*self.tree.get_children())
        self.item_by_iid.clear()
        self.checked_iids.clear()

        for idx, item in enumerate(candidates):
            iid = f"item_{idx}"
            self.item_by_iid[iid] = item
            # 預設僅自動勾選低風險的暫存檔，其餘由使用者自行勾選防呆
            if item.risk_level == "low":
                self.checked_iids.add(iid)

            mark = "[✓]" if iid in self.checked_iids else "[ ]"
            risk_text = RISK_LABELS.get(item.risk_level, item.risk_level)
            self.tree.insert(
                "",
                tk.END,
                iid=iid,
                values=(
                    mark,
                    item.name,
                    str(item.path),
                    item.size_readable,
                    item.accessed_time_display,
                    item.category,
                    risk_text,
                ),
                tags=(item.risk_level,),
            )

    def _on_tree_click(self, event: tk.Event) -> None:
        region = self.tree.identify("region", event.x, event.y)
        if region != "cell":
            return
        iid = self.tree.identify_row(event.y)
        if not iid or iid not in self.item_by_iid:
            return

        item = self.item_by_iid[iid]
        if item.risk_level == "protected":
            messagebox.showinfo("白名單保護", f"此檔案受系統白名單保護，無法勾選刪除：\n{item.path}")
            return

        if iid in self.checked_iids:
            self.checked_iids.remove(iid)
            mark = "[ ]"
        else:
            self.checked_iids.add(iid)
            mark = "[✓]"

        values = list(self.tree.item(iid, "values"))
        values[0] = mark
        self.tree.item(iid, values=values)
        self._refresh_summary_labels()

    def _sort_by_column(self, col: str) -> None:
        reverse = not self.sort_reverse.get(col, False)
        self.sort_reverse[col] = reverse

        rows = list(self.tree.get_children(""))

        def _sort_key(iid: str):
            item = self.item_by_iid[iid]
            if col == "size":
                return item.size_bytes
            if col == "checked":
                return iid in self.checked_iids
            if col == "name":
                return item.name.lower()
            if col == "path":
                return str(item.path).lower()
            if col == "accessed":
                return item.accessed_time_display
            if col == "category":
                return item.category
            return item.risk_level

        rows.sort(key=_sort_key, reverse=reverse)
        for index, iid in enumerate(rows):
            self.tree.move(iid, "", index)

    def _refresh_summary_labels(self) -> None:
        if not self.current_summary:
            return
        s = self.current_summary
        self.summary_label.config(
            text=(
                f"總檔案數：{s.total_files}  |  "
                f"重複檔案：{s.duplicate_count}  |  "
                f"建議清理：{len(self.item_by_iid)} 筆  |  "
                f"可釋放空間：{format_size(s.reclaimable_bytes)}"
            )
        )

        selected_bytes = sum(self.item_by_iid[iid].size_bytes for iid in self.checked_iids)
        self.selected_label.config(
            text=f"目前已勾選：{len(self.checked_iids)} 筆（預計釋放 {format_size(selected_bytes)}）"
        )

    def _draw_chart(self) -> None:
        canvas = self.chart_canvas
        canvas.delete("all")
        width = canvas.winfo_width()
        height = canvas.winfo_height()
        if width < 50 or height < 40:
            return

        if not self.current_summary or not self.current_summary.category_bytes:
            canvas.create_text(
                width // 2,
                height // 2,
                text="尚無空間分布資料（請先執行掃描）",
                fill="#78909C",
            )
            return

        items = sorted(self.current_summary.category_bytes.items(), key=lambda kv: kv[1], reverse=True)
        max_bytes = max(val for _, val in items) or 1

        pad_left = 85
        pad_right = 85
        bar_area = max(40, width - pad_left - pad_right)
        row_h = min(24, max(16, (height - 14) // max(1, len(items))))

        for idx, (cat, size_val) in enumerate(items):
            y0 = 8 + idx * row_h
            y1 = y0 + row_h - 6
            bar_w = int((size_val / max_bytes) * bar_area)
            color = CATEGORY_COLORS.get(cat, "#607D8B")

            canvas.create_text(pad_left - 8, (y0 + y1) // 2, text=cat, anchor=tk.E, font=("Microsoft JhengHei UI", 9))
            canvas.create_rectangle(pad_left, y0, pad_left + max(4, bar_w), y1, fill=color, outline="")
            canvas.create_text(
                pad_left + max(4, bar_w) + 6,
                (y0 + y1) // 2,
                text=format_size(size_val),
                anchor=tk.W,
                font=("Microsoft JhengHei UI", 8),
                fill="#37474F",
            )

    # --- 勾選與刪除防呆 ---

    def _set_check_for_filter(self, predicate) -> None:
        for iid, item in self.item_by_iid.items():
            if item.risk_level == "protected":
                continue
            should_check = predicate(item)
            if should_check:
                self.checked_iids.add(iid)
            else:
                self.checked_iids.discard(iid)
            values = list(self.tree.item(iid, "values"))
            values[0] = "[✓]" if should_check else "[ ]"
            self.tree.item(iid, values=values)
        self._refresh_summary_labels()

    def _select_all_cleanable(self) -> None:
        self._set_check_for_filter(lambda _item: True)

    def _select_low_risk(self) -> None:
        self._set_check_for_filter(lambda item: item.risk_level == "low")

    def _deselect_all(self) -> None:
        self._set_check_for_filter(lambda _item: False)

    def _show_errors(self) -> None:
        if not self.current_summary or not self.current_summary.errors:
            return
        win = tk.Toplevel(self.root)
        win.title("掃描錯誤報告")
        win.geometry("680x360")

        text = tk.Text(win, wrap=tk.WORD, padx=10, pady=10)
        text.pack(fill=tk.BOTH, expand=True)
        for err in self.current_summary.errors:
            text.insert(tk.END, f"路徑：{err.path}\n原因：{err.error}\n{'-' * 60}\n")
        text.config(state=tk.DISABLED)

    def _confirm_and_delete(self) -> None:
        if not self.checked_iids:
            messagebox.showinfo("提示", "請先勾選至少一個要清理的檔案。")
            return

        selected_items = [self.item_by_iid[iid] for iid in list(self.checked_iids)]
        total_bytes = sum(item.size_bytes for item in selected_items)
        use_recycle = self.recycle_bin_var.get()
        is_dry_run = self.dry_run_var.get()

        mode_text = (
            "【模擬模式 Dry-run】不會實際刪除任何檔案"
            if is_dry_run
            else ("移至資源回收筒（可復原）" if use_recycle else "永久刪除（無法復原！）")
        )

        confirmed = messagebox.askyesno(
            "再次確認清理",
            f"您即將清理 {len(selected_items)} 個檔案，預計釋放 {format_size(total_bytes)}。\n"
            f"執行模式：{mode_text}\n\n"
            "確定要繼續嗎？",
            icon=messagebox.WARNING,
        )
        if not confirmed:
            return

        cleaner = DiskCleaner(dry_run=is_dry_run)
        logs = cleaner.clean_selected_files(selected_items, use_recycle_bin=use_recycle)

        succeeded_paths = {log.source_path for log in logs if log.success}
        failed_logs = [log for log in logs if not log.success]

        if not is_dry_run:
            for iid in list(self.checked_iids):
                item = self.item_by_iid[iid]
                if item.path in succeeded_paths:
                    self.tree.delete(iid)
                    del self.item_by_iid[iid]
                    self.checked_iids.discard(iid)
                    if self.current_summary:
                        self.current_summary.category_bytes[item.category] = max(
                            0, self.current_summary.category_bytes.get(item.category, 0) - item.size_bytes
                        )
                        self.current_summary.reclaimable_bytes = max(
                            0, self.current_summary.reclaimable_bytes - item.size_bytes
                        )
            self._refresh_summary_labels()
            self._draw_chart()

        msg = f"完成！成功處理 {len(succeeded_paths)} 個檔案。"
        if failed_logs:
            details = "\n".join(f"- {l.source_path.name}: {l.error_msg}" for l in failed_logs[:5])
            msg += f"\n\n有 {len(failed_logs)} 個檔案失敗：\n{details}"
            messagebox.showwarning("清理結果", msg)
        else:
            messagebox.showinfo("清理結果", msg)


def launch_gui() -> None:
    """啟動 Tkinter 圖形介面"""
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    root = tk.Tk()
    DiskManagerApp(root)
    root.mainloop()
