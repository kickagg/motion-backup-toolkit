"""
PROJECT CONSOLIDATOR — Motion Design Edition
=============================================
Reads the scan JSON and consolidates same-name projects
from different backups into a single destination folder.

Version conflict logic:
- Same hash -> real duplicate, keeps only one
- Same name but DIFFERENT hash -> different versions,
  renames the older one with _v_YYYYMMDD suffix to preserve history

Usage:
    python 2_consolidate_projects.py

Configuration: edit the CONFIG section below.
"""

import os
import re
import json
import shutil
from pathlib import Path
from datetime import datetime
from collections import defaultdict

# ============================================================
# CONFIG
# ============================================================
SCAN_JSON = r"C:\BackupScan\scan_results.json"

# Destination folder for the consolidated backup
DESTINATION_ROOT = r"C:\BACKUP_CONSOLIDATED"

# Simulation mode: True = only shows what it would do, False = actually runs
DRY_RUN = True

# Operations log filename
OPERATIONS_LOG = r"C:\BackupScan\consolidation_log.json"

# Patterns to strip year/backup prefix from folder names
# Examples that will be grouped:
#   "BACKUP 2024 - Project X" + "BACKUP 2025 - Project X" -> "Project X"
PROJECT_NAME_STRIP_PATTERNS = [
    r"^BACKUP\s*\d{4}\s*[-_]\s*",
    r"^\d{4}[-_]\s*",
    r"\s*[-_]\s*\d{4}$",
    r"^backup\s*\d{4}\s*[-_]\s*",
]
# ============================================================


def load_scan(json_path):
    with open(json_path, encoding="utf-8") as f:
        return json.load(f)


def normalize_project_name(folder_name):
    """Remove year/backup prefixes to find the base project name."""
    name = folder_name
    for pattern in PROJECT_NAME_STRIP_PATTERNS:
        name = re.sub(pattern, "", name, flags=re.IGNORECASE).strip()
    return name


def format_size(b):
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if b < 1024:
            return f"{b:.1f} {unit}"
        b /= 1024
    return f"{b:.1f} PB"


def build_project_map(scan_data):
    project_files = defaultdict(list)

    for f in scan_data["files"]:
        path = Path(f["path"])
        root = Path(f["root"])

        try:
            rel = path.relative_to(root)
            top_folder = rel.parts[0] if len(rel.parts) > 1 else "__root__"
        except ValueError:
            top_folder = "__root__"

        project_name = normalize_project_name(top_folder)
        f["_top_folder"] = top_folder
        f["_project_name"] = project_name
        project_files[project_name].append(f)

    return project_files


def plan_consolidation(project_files, scan_data):
    operations = []
    skipped_duplicates = []
    version_conflicts = []

    for project_name, files in sorted(project_files.items()):
        dest_project = Path(DESTINATION_ROOT) / project_name

        by_relative_path = defaultdict(list)
        for f in files:
            path = Path(f["path"])
            root = Path(f["root"])
            top = f["_top_folder"]
            try:
                rel_to_top = path.relative_to(root / top)
            except ValueError:
                rel_to_top = Path(f["name"])
            f["_rel_to_top"] = str(rel_to_top)
            by_relative_path[str(rel_to_top)].append(f)

        for rel_path, versions in by_relative_path.items():
            dest_file = dest_project / rel_path

            if len(versions) == 1:
                operations.append({
                    "action": "copy",
                    "src": versions[0]["path"],
                    "dst": str(dest_file),
                    "project": project_name,
                    "reason": "unique",
                    "size": versions[0]["size"],
                })
            else:
                hashes = [v.get("hash") for v in versions]

                if len(set(hashes)) == 1:
                    best = max(versions, key=lambda v: v["modified"])
                    operations.append({
                        "action": "copy",
                        "src": best["path"],
                        "dst": str(dest_file),
                        "project": project_name,
                        "reason": "real_duplicate_keeping_newest",
                        "size": best["size"],
                        "skipped": [v["path"] for v in versions if v is not best],
                    })
                    skipped_duplicates.extend(
                        [v["path"] for v in versions if v is not best]
                    )
                else:
                    versions_sorted = sorted(versions, key=lambda v: v["modified"])
                    for idx, ver in enumerate(versions_sorted):
                        if idx < len(versions_sorted) - 1:
                            stem = Path(rel_path).stem
                            suffix = Path(rel_path).suffix
                            dt = datetime.fromtimestamp(ver["modified"])
                            versioned_name = f"{stem}_v{dt.strftime('%Y%m%d')}{suffix}"
                            dst = dest_project / Path(rel_path).parent / versioned_name
                        else:
                            dst = dest_file

                        operations.append({
                            "action": "copy",
                            "src": ver["path"],
                            "dst": str(dst),
                            "project": project_name,
                            "reason": "different_version",
                            "size": ver["size"],
                        })
                    version_conflicts.append({
                        "path": rel_path,
                        "project": project_name,
                        "versions": len(versions_sorted),
                    })

    return operations, skipped_duplicates, version_conflicts


def execute_operations(operations, dry_run=True):
    print(f"\n{'[DRY RUN] ' if dry_run else ''}Running {len(operations):,} operations...")
    done = 0
    errors = []

    for op in operations:
        if op["action"] == "copy":
            dst = Path(op["dst"])
            try:
                if not dry_run:
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(op["src"], dst)
                done += 1
                if done % 50 == 0:
                    pct = done / len(operations) * 100
                    print(f"  [{pct:.1f}%] {done:,}/{len(operations):,}", end="\r")
            except Exception as e:
                errors.append({"op": op, "error": str(e)})

    print(f"\n  [OK] {done:,} operations {'simulated' if dry_run else 'completed'}")
    if errors:
        print(f"  [!!] {len(errors)} errors")
    return errors


def main():
    print("=" * 60)
    print("  PROJECT CONSOLIDATOR")
    print("  Motion Design Edition")
    print("  Mode:", "SIMULATION (DRY RUN)" if DRY_RUN else "** LIVE EXECUTION **")
    print("=" * 60)

    if not Path(SCAN_JSON).exists():
        print(f"[ERROR] Scan file not found: {SCAN_JSON}")
        print("   Run first: python 1_scan_duplicates.py")
        return

    print(f"\nLoading scan from: {SCAN_JSON}")
    scan_data = load_scan(SCAN_JSON)
    print(f"   {scan_data['total_files']:,} files | {format_size(scan_data['total_size'])}")

    print("\nMapping projects...")
    project_files = build_project_map(scan_data)
    print(f"   {len(project_files):,} projects identified")

    print("\nPlanning consolidation...")
    operations, skipped, conflicts = plan_consolidation(project_files, scan_data)

    copy_ops = [op for op in operations if op["action"] == "copy"]
    total_copy_size = sum(op["size"] for op in copy_ops)

    print(f"\nPlan:")
    print(f"   - {len(copy_ops):,} files to copy ({format_size(total_copy_size)})")
    print(f"   - {len(skipped):,} duplicates eliminated")
    print(f"   - {len(conflicts):,} version conflicts (preserved with date suffix)")

    if conflicts:
        print("\nVersion conflicts detected:")
        for c in conflicts[:10]:
            print(f"   [{c['project']}] {c['path']}  -> {c['versions']} versions")
        if len(conflicts) > 10:
            print(f"   ... and {len(conflicts) - 10} more")

    log_data = {
        "generated_at": datetime.now().isoformat(),
        "dry_run": DRY_RUN,
        "destination": DESTINATION_ROOT,
        "total_operations": len(operations),
        "files_to_copy": len(copy_ops),
        "total_copy_size": total_copy_size,
        "duplicates_skipped": len(skipped),
        "version_conflicts": len(conflicts),
        "operations": operations,
        "version_conflict_details": conflicts,
    }

    Path(OPERATIONS_LOG).parent.mkdir(parents=True, exist_ok=True)
    with open(OPERATIONS_LOG, "w", encoding="utf-8") as f:
        json.dump(log_data, f, ensure_ascii=False, indent=2)
    print(f"\n[OK] Log saved to: {OPERATIONS_LOG}")

    if DRY_RUN:
        print("\n" + "=" * 60)
        print("  SIMULATION COMPLETE")
        print("  Review the HTML report (3_generate_report.py)")
        print("  To run for real: set DRY_RUN = False")
        print("=" * 60)
    else:
        confirm = input("\nWARNING: This will copy real files. Continue? (yes/no): ")
        if confirm.strip().lower() == "yes":
            errors = execute_operations(operations, dry_run=False)
            print(f"\n[OK] Consolidation complete: {DESTINATION_ROOT}")
        else:
            print("Operation cancelled.")


if __name__ == "__main__":
    main()
