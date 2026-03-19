"""
DELETE DUPLICATES IN PLACE
===========================
Reads scan_results.json and deletes duplicates by sending them to the Recycle Bin.
Always keeps the most recently modified file in each duplicate group.
Does not move anything - operates directly on the original drives.

Usage:
    python 4_delete_duplicates.py

IMPORTANT: always run with DRY_RUN = True first to review the plan!
"""

import json
from pathlib import Path
from datetime import datetime

# ============================================================
# CONFIG
# ============================================================
SCAN_JSON = r"C:\BackupScan\scan_results.json"
LOG_FILE  = r"C:\BackupScan\deleted_duplicates.log"

# True = simulation only, False = actually sends to Recycle Bin
DRY_RUN = True
# ============================================================


def format_size(b):
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if b < 1024:
            return f"{b:.1f} {unit}"
        b /= 1024
    return f"{b:.1f} PB"


def load_scan(path):
    print(f"Loading scan: {path}")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    print("=" * 55)
    print("  DELETE DUPLICATES IN PLACE")
    print("  Mode:", "SIMULATION (DRY RUN)" if DRY_RUN else "** LIVE EXECUTION **")
    print("=" * 55)

    if not Path(SCAN_JSON).exists():
        print(f"[ERROR] scan_results.json not found: {SCAN_JSON}")
        print("  Run first: python 1_scan_duplicates.py")
        return

    try:
        from send2trash import send2trash
        use_send2trash = True
        print("[OK] send2trash available - files will be sent to Recycle Bin")
    except ImportError:
        use_send2trash = False
        print("[!!] send2trash not found - files will be PERMANENTLY deleted")
        if not DRY_RUN:
            confirm = input("  WARNING: permanent deletion! Continue? (yes/no): ")
            if confirm.strip().lower() != "yes":
                print("Operation cancelled.")
                return

    data = load_scan(SCAN_JSON)
    duplicates = data.get("duplicates", {})

    print(f"\nDuplicate groups:  {len(duplicates):,}")
    print(f"Duplicate files:   {data.get('duplicate_files', 0):,}")
    print(f"Recoverable space: {format_size(data.get('recoverable_bytes', 0))}")

    to_delete = []
    to_keep   = []
    missing   = []

    for hash_val, group in duplicates.items():
        existing = [f for f in group if Path(f["path"]).exists()]
        gone     = [f for f in group if not Path(f["path"]).exists()]
        missing.extend(gone)

        if len(existing) <= 1:
            if existing:
                to_keep.append(existing[0])
            continue

        existing.sort(key=lambda f: f["modified"], reverse=True)
        to_keep.append(existing[0])
        to_delete.extend(existing[1:])

    total_del_size = sum(f["size"] for f in to_delete)

    print(f"\nPlan:")
    print(f"  Keep:   {len(to_keep):,} files")
    print(f"  Delete: {len(to_delete):,} files ({format_size(total_del_size)})")
    if missing:
        print(f"  Already missing (skipped): {len(missing):,}")

    if not to_delete:
        print("\nNothing to delete.")
        return

    print("\nSample of files that will be deleted (first 10):")
    for f in to_delete[:10]:
        dt = datetime.fromtimestamp(f["modified"]).strftime("%Y-%m-%d")
        print(f"  [{dt}] {f['path']}  ({format_size(f['size'])})")
    if len(to_delete) > 10:
        print(f"  ... and {len(to_delete) - 10:,} more files")

    if DRY_RUN:
        print("\n" + "=" * 55)
        print("  SIMULATION COMPLETE")
        print(f"  {len(to_delete):,} files would be deleted")
        print(f"  {format_size(total_del_size)} would be freed")
        print("\n  To run for real: set DRY_RUN = False")
        print("=" * 55)
        return

    print(f"\n{'=' * 55}")
    print(f"  WARNING: this will move {len(to_delete):,} files to the Recycle Bin")
    print(f"  Space to be freed: {format_size(total_del_size)}")
    print(f"{'=' * 55}")
    confirm = input("\nType YES to confirm: ")
    if confirm.strip().upper() != "YES":
        print("Operation cancelled.")
        return

    print("\nDeleting duplicates...")
    deleted = []
    errors  = []

    for i, f in enumerate(to_delete):
        try:
            if use_send2trash:
                send2trash(f["path"])
            else:
                Path(f["path"]).unlink()
            deleted.append(f)
        except Exception as e:
            errors.append({"file": f["path"], "error": str(e)})

        if (i + 1) % 100 == 0 or (i + 1) == len(to_delete):
            pct = (i + 1) / len(to_delete) * 100
            print(f"  [{pct:.1f}%] {i+1:,}/{len(to_delete):,}", end="\r")

    deleted_size = sum(f["size"] for f in deleted)

    print(f"\n\n[OK] {len(deleted):,} files deleted")
    print(f"[OK] {format_size(deleted_size)} freed")
    if errors:
        print(f"[!!] {len(errors)} errors")

    log = {
        "date": datetime.now().isoformat(),
        "deleted_count": len(deleted),
        "deleted_size": deleted_size,
        "errors": errors,
        "kept": [f["path"] for f in to_keep],
        "deleted": [f["path"] for f in deleted],
    }
    with open(LOG_FILE, "w", encoding="utf-8") as fp:
        json.dump(log, fp, ensure_ascii=False, indent=2)

    print(f"\nLog saved to: {LOG_FILE}")
    print("\nRemember: files are in the Recycle Bin.")
    print("Empty the Recycle Bin manually once you are sure everything is fine.")


if __name__ == "__main__":
    main()
