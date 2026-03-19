"""
BACKUP SCANNER & DUPLICATE DETECTOR
====================================
Scans backup folders, detects real duplicates via SHA-256 hash
and saves a JSON file with results for use in the other scripts.

Usage:
    python 1_scan_duplicates.py

Configuration: edit the CONFIG section below before running.
"""

import os
import json
import hashlib
import time
from pathlib import Path
from collections import defaultdict
from datetime import datetime

# ============================================================
# CONFIG — edit this section before running
# ============================================================
BACKUP_ROOTS = [
    r"D:\BACKUP 2024",
    r"E:\BACKUP 2025",
    r"F:\BACKUP 2026",
    # Add as many folders or drives as you need
]

OUTPUT_JSON = r"C:\BackupScan\scan_results.json"

# Extensions to IGNORE (cache, temp, previews from AE/Premiere)
IGNORE_EXTENSIONS = {
    ".tmp", ".bak", ".log",
    # After Effects cache
    ".aec", ".aepx",
    # Premiere cache
    ".pek", ".cfa",
    # Generic media cache
    ".mcache",
    # System files
    ".db", ".ini",
}

# Folders to IGNORE (AE, Premiere cache, etc.)
IGNORE_FOLDERS = {
    "Adobe After Effects Auto-Save",
    "Adobe Premiere Pro Auto-Save",
    "Media Cache",
    "Media Cache Files",
    "Peak Files",
    "CFA Files",
    "__MACOSX",
    ".git",
    "Disk Cache",
}

# Files larger than this (MB) use fast sampling instead of full hash
FAST_HASH_THRESHOLD_MB = 500

# ============================================================
# END OF CONFIG
# ============================================================

MOTION_EXTENSIONS = {
    # After Effects
    ".aep", ".aet", ".mogrt", ".ffx",
    # Premiere
    ".prproj", ".prtl", ".prfpset",
    # Media Encoder
    ".epr",
    # Audition
    ".sesx",
    # Illustrator / Photoshop used in motion
    ".ai", ".psd", ".psb",
    # Media
    ".mp4", ".mov", ".avi", ".mkv", ".mxf", ".r3d", ".braw",
    ".mp3", ".wav", ".aiff", ".aac",
    # Project images
    ".png", ".jpg", ".jpeg", ".tiff", ".tga", ".exr", ".dpx",
    # Fonts
    ".ttf", ".otf",
    # Documents
    ".pdf", ".docx", ".xlsx",
}


def format_size(bytes_val):
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if bytes_val < 1024:
            return f"{bytes_val:.1f} {unit}"
        bytes_val /= 1024
    return f"{bytes_val:.1f} PB"


def fast_hash(filepath, sample_mb=10):
    """Fast hash: beginning + middle + end of file."""
    size = os.path.getsize(filepath)
    sample = sample_mb * 1024 * 1024
    h = hashlib.sha256()
    h.update(str(size).encode())
    with open(filepath, "rb") as f:
        h.update(f.read(min(sample, size)))
        if size > sample * 2:
            f.seek(size // 2)
            h.update(f.read(sample))
        if size > sample:
            f.seek(max(0, size - sample))
            h.update(f.read(sample))
    return "fast_" + h.hexdigest()


def full_hash(filepath):
    """Full SHA-256 hash of the file."""
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(8192 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def should_skip_folder(folder_name):
    return folder_name in IGNORE_FOLDERS or folder_name.startswith(".")


def scan_files(roots):
    all_files = []
    print("\nScanning folders...")
    for root in roots:
        root_path = Path(root)
        if not root_path.exists():
            print(f"  [!!] Folder not found: {root}")
            continue
        print(f"  -> {root}")
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if not should_skip_folder(d)]
            for fname in filenames:
                ext = Path(fname).suffix.lower()
                if ext in IGNORE_EXTENSIONS:
                    continue
                fpath = Path(dirpath) / fname
                try:
                    stat = fpath.stat()
                    all_files.append({
                        "path": str(fpath),
                        "name": fname,
                        "ext": ext,
                        "size": stat.st_size,
                        "modified": stat.st_mtime,
                        "root": root,
                        "is_motion": ext in MOTION_EXTENSIONS,
                    })
                except (PermissionError, OSError):
                    pass
    return all_files


def compute_hashes(files):
    total = len(files)
    print(f"\nComputing hashes for {total:,} files...")
    threshold = FAST_HASH_THRESHOLD_MB * 1024 * 1024
    start = time.time()

    by_size = defaultdict(list)
    for f in files:
        by_size[f["size"]].append(f)

    candidates = [f for size, group in by_size.items() if len(group) > 1 for f in group]
    unique_by_size = total - len(candidates)
    print(f"  [OK] {unique_by_size:,} files with unique size (cannot be duplicates) — skipped")
    print(f"  -> Computing hash for {len(candidates):,} candidates...")

    for i, f in enumerate(candidates):
        try:
            if f["size"] > threshold:
                f["hash"] = fast_hash(f["path"])
                f["hash_type"] = "fast"
            else:
                f["hash"] = full_hash(f["path"])
                f["hash_type"] = "full"
        except (PermissionError, OSError) as e:
            f["hash"] = None
            f["hash_type"] = "error"
            f["hash_error"] = str(e)

        if (i + 1) % 100 == 0 or (i + 1) == len(candidates):
            elapsed = time.time() - start
            pct = (i + 1) / len(candidates) * 100
            eta = (elapsed / (i + 1)) * (len(candidates) - i - 1)
            print(f"  [{pct:5.1f}%] {i+1:,}/{len(candidates):,}  ETA: {eta:.0f}s", end="\r")

    for f in files:
        if "hash" not in f:
            f["hash"] = f"unique_size_{f['size']}_{f['path']}"
            f["hash_type"] = "size_unique"

    print(f"\n  [OK] Hashes computed in {time.time() - start:.1f}s")
    return files


def find_duplicates(files):
    by_hash = defaultdict(list)
    for f in files:
        if f.get("hash"):
            by_hash[f["hash"]].append(f)
    return {h: group for h, group in by_hash.items() if len(group) > 1}


def main():
    print("=" * 60)
    print("  BACKUP SCANNER & DUPLICATE DETECTOR")
    print("  Motion Design Edition")
    print("=" * 60)

    output_path = Path(OUTPUT_JSON)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    all_files = scan_files(BACKUP_ROOTS)
    print(f"\n[OK] {len(all_files):,} files found")
    total_size = sum(f["size"] for f in all_files)
    print(f"     Total size: {format_size(total_size)}")

    all_files = compute_hashes(all_files)

    print("\nAnalyzing duplicates...")
    duplicates = find_duplicates(all_files)
    dup_files = sum(len(g) for g in duplicates.values())
    dup_size = sum(
        sum(f["size"] for f in g[1:])
        for g in duplicates.values()
    )
    print(f"  -> {len(duplicates):,} duplicate groups")
    print(f"  -> {dup_files:,} duplicate files")
    print(f"  -> {format_size(dup_size)} recoverable")

    result = {
        "scan_date": datetime.now().isoformat(),
        "roots": BACKUP_ROOTS,
        "total_files": len(all_files),
        "total_size": total_size,
        "duplicate_groups": len(duplicates),
        "duplicate_files": dup_files,
        "recoverable_bytes": dup_size,
        "files": all_files,
        "duplicates": {k: v for k, v in duplicates.items()},
    }

    with open(output_path, "w", encoding="utf-8") as fp:
        json.dump(result, fp, ensure_ascii=False, indent=2)

    print(f"\n[OK] Results saved to: {OUTPUT_JSON}")
    print("\nNext step: run  2_consolidate_projects.py")
    print("=" * 60)


if __name__ == "__main__":
    main()
