# Motion Design Backup Toolkit

**Free toolkit for motion designers to find duplicates, recover disk space and consolidate project backups.**

Built by a motion designer, for motion designers.

---

## The problem this toolkit solves

If you work with After Effects, Premiere and other Adobe tools, you have probably been here before:

- Multiple external drives full of old backups
- Duplicate files scattered across different locations
- Folders like `BACKUP 2024 - Project X` and `BACKUP 2025 - Project X` that need to be merged
- Terabytes of storage occupied without knowing what is a duplicate and what is a different version

This toolkit solves all of that safely, with a simulation mode before executing anything.

---

## What the toolkit does

| Script | Function |
|---|---|
| `1_scan_duplicates.py` | Scans all your drives and detects duplicates via SHA-256 hash |
| `2_consolidate_projects.py` | Consolidates all projects into a single destination, preserving subfolder structure and resolving duplicates/versions by file content |
| `3_generate_report.py` | Generates a visual HTML report with everything found |
| `4_delete_duplicates.py` | Removes duplicates by sending them to the Recycle Bin (safe and reversible) |

### Built for motion design projects

- Detects duplicates by **actual file content** (SHA-256 hash), not just filename
- For large files (renders, videos), uses **sampling hash** — much faster
- Automatically recognizes and skips **After Effects and Premiere cache folders**
- When it finds two files with the same name but different content, it **preserves both** with a date suffix (`compositing_v20240312.aep`) instead of deleting

---

## Real-world result

Tested on a real motion designer setup with 3 external drives:

```
Total files:        95,244
Total size:         3.4 TB
Duplicates:         37,508 files across 16,060 groups
Space recovered:    750 GB
```

---

## Requirements

- Windows 10 or 11
- Python 3.8 or higher (the setup script installs it automatically)
- PowerShell (already included in Windows)

---

## Installation

### Step 1 — Download the files

Click **Code > Download ZIP** at the top of this page and extract it anywhere (suggestion: Desktop).

### Step 2 — Open PowerShell as Administrator

Windows key > type `powershell` > right-click > **Run as administrator**

### Step 3 — Navigate to the extracted folder

```powershell
cd "$env:USERPROFILE\Desktop\motion-backup-toolkit"
```

### Step 4 — Run the setup script

```powershell
powershell -ExecutionPolicy Bypass -File .\setup_ambiente.ps1
```

This script automatically checks and installs:
- Python 3.12
- Updated pip
- All required libraries
- Creates the working folder `C:\BackupScan`

### Step 5 — Install Python libraries manually (important!)

The setup script may silently fail to install the Python libraries depending on your Windows version and system permissions. This is normal and easy to fix.

After running the setup, **always install the libraries manually one by one** with these commands in PowerShell:

```powershell
python -m pip install tqdm
python -m pip install rich
python -m pip install send2trash
python -m pip install pillow
python -m pip install mutagen
```

> **Why this matters:**
> `send2trash` is the most critical library — it ensures deleted files go to the **Recycle Bin** instead of being permanently erased. If it is not installed, `4_delete_duplicates.py` will warn you and ask for extra confirmation, but you lose the safety net of the Recycle Bin.
> Running the commands one by one lets you see the exact error for each one if something fails, which makes troubleshooting much easier.

You should see `Successfully installed` for each one. If any fail, try running that command again.

---

## How to use

### 1. Configure your drives

Open `1_scan_duplicates.py` in Notepad and edit the folder list:

```python
BACKUP_ROOTS = [
    r"C:\Users\YourName\Videos",
    r"D:\Backup 2024",
    r"E:\Projects",
    r"F:",
]
```

**Tip:** To add an entire external drive, use just the drive letter: `r"F:"`, `r"G:"` etc.

> **Important:** Do not end the path with a backslash. Use `r"F:"` not `r"F:\"`.

### 2. Copy the scripts to the working folder and run the scanner

```powershell
cd C:\BackupScan
copy "$env:USERPROFILE\Desktop\motion-backup-toolkit\*.py" C:\BackupScan\
python 1_scan_duplicates.py
```

Depending on the volume of data this may take a few minutes. At the end you will see a summary like:

```
95,244 files found
Total size: 3.4 TB
16,060 duplicate groups
750 GB recoverable
```

### 3. Generate the visual report

```powershell
python 3_generate_report.py
start C:\BackupScan\backup_report.html
```

The report opens in your browser and shows KPIs, extension breakdown, duplicate list and version conflicts.

### 4. Delete duplicates (run simulation first!)

```powershell
python 4_delete_duplicates.py
```

By default it runs in **simulation mode** — shows what it would do without doing anything.

When you are confident, open the file, change `DRY_RUN = True` to `DRY_RUN = False` and run again. It will ask you to type `YES` to confirm.

Files go to the **Recycle Bin** — they are not permanently deleted.

### 5. Consolidate projects from different backups (optional)

Moves all files into a single destination folder, organized by project name and preserving internal subfolder structure:

```
BACKUP_CONSOLIDATED/
  ProjectName/
    01. Project/
      file.aep
      file_v20240312.aep    <- older version, renamed with date suffix
    02. Render/
      output.mp4
```

The script detects project names automatically regardless of how your folders are organized — it ignores year folders like `2024/` or `2025/` and groups files by content, not by folder name.

Open `2_consolidate_projects.py` and set your destination folder:

```python
DESTINATION_ROOT = r"F:\BACKUP_CONSOLIDATED"
```

Then run it in simulation mode first:

```powershell
python 2_consolidate_projects.py
```

Review the plan in the terminal — it shows every project detected, every file to be moved, and every duplicate to be deleted. When ready, set `DRY_RUN = False` and run again. Type `YES` to confirm.

- Unique files are **moved** to the destination
- Duplicate files (same content): the newest is moved, the rest go to the **Recycle Bin**
- Different versions (same name, different content): all are moved, older ones renamed with `_vYYYYMMDD`

---

## Common errors

**`SyntaxError: unterminated string literal`**

You probably left a backslash at the end of a path. Change `r"F:\"` to `r"F:"`.

**PowerShell execution policy error**

Make sure you are running PowerShell as **Administrator** and use:
```powershell
powershell -ExecutionPolicy Bypass -File .\setup_ambiente.ps1
```

**The script takes a long time**

Normal for large collections. Files above 500 MB automatically use sampling hash. Just let it run.

**`python is not recognized as a command`**

Python was not added to PATH during installation. Uninstall and reinstall Python, making sure to check **"Add Python to PATH"** on the first screen of the installer.

**Files end up all mixed together in the destination folder**

Make sure you are using the latest version of `2_consolidate_projects.py`. Older versions copied files without preserving subfolder structure. Re-download the script and run again.

---

## Repository structure

```
motion-backup-toolkit/
    1_scan_duplicates.py
    2_consolidate_projects.py
    3_generate_report.py
    4_delete_duplicates.py
    setup_ambiente.ps1
    README.md
```

---

## Safety

- All scripts have **DRY_RUN mode enabled by default**
- Deleted files go to the **Recycle Bin** (using `send2trash`), not permanently erased
- A **full log** of all operations is saved to `C:\BackupScan\`
- No file is moved or deleted without explicit confirmation

---

## Contributing

Pull requests are welcome! If you found a bug, have a suggestion, or want to adapt this for macOS/Linux, open an issue.

---

## License

MIT — use, modify and distribute freely.
