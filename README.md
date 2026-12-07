# 硬碟整理管家 (Disk Cleaner)

依據心智圖架構設計的 Python 磁碟整理、備份還原與空間管理專案。

---

## 📁 模組架構對應 (心智圖對照)

```text
D:\01_Projects\disk_cleaner/
│
├── .venv/                      # 獨立虛擬環境
├── core/                       # 【核心資料模型】
│   ├── __init__.py
│   └── models.py               # FileItem, ActionLog (結構化物件，消除字串屎山)
│
├── services/                   # 【四大業務功能】
│   ├── __init__.py
│   ├── scanner.py              # 檔案掃描、分析、無用檔案與空資料夾偵測
│   ├── cleaner.py              # 整理預覽、防呆確認、移動與安全刪除
│   ├── backup.py               # 備份與還原功能 (即將擴充)
│   └── cloud_sync.py           # 雲端硬碟同步介面 (即將擴充)
│
├── ui/                         # 【使用者介面】
│   ├── __init__.py
│   └── console_view.py         # 終端機圖表化、進度條與操作建議
│
├── tests/                      # 【自動化測試】
│   ├── __init__.py
│   └── test_cleaner.py         # pytest 單元測試
│
├── requirements.txt            # 套件清單
├── main.py                     # 程式入口
└── README.md
```

---

## ⚡ 快速啟動與測試

### 1. 執行展示程式
```powershell
& "D:\01_Projects\disk_cleaner\.venv\Scripts\python.exe" main.py
```

### 2. 執行單元測試 (pytest)
```powershell
& "D:\01_Projects\disk_cleaner\.venv\Scripts\python.exe" -m pytest tests/
```
