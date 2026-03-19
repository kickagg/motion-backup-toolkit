"""
PROJECT CONSOLIDATOR — Motion Design Edition v3
================================================
Reads scan_results.json and consolidates all files into a structured
destination folder, grouped by project name and preserving internal
subfolder structure.

Destination structure:
  DESTINATION_ROOT/
    ProjectName/
      SubFolder/
        file.aep
        file_v20240312.aep   <- older version, renamed with date suffix
        file.mp4

Project detection logic (works for any folder structure):
  - If the first folder after root looks like a year (4 digits: 2020-2099),
    the SECOND folder is treated as the project name.
  - Otherwise, the FIRST folder is treated as the project name.
  - Everything below the project folder is preserved as-is.

Duplicate/version logic (by content hash, not folder):
  - Same filename + same hash  -> real duplicate: move newest, Recycle Bin the rest
  - Same filename + diff hash  -> different versions: move all, rename older _vYYYYMMDD
  - Unique filename            -> move as-is

Usage:
    python 2_consolidate_projects.py

IMPORTANT: always run with DRY_RUN = True first to review the plan!
"""

import re
import json
import shutil
from pathlib import Path, PureWindowsPath
from datetime import datetime
from collections import defaultdict

# ============================================================
# CONFIG
# ============================================================
SCAN_JSON        = r"C:\BackupScan\scan_results.json"
DESTINATION_ROOT = r"C:\BACKUP_CONSOLIDATED"
OPERATIONS_LOG   = r"C:\BackupScan\consolidation_log.json"

# True = simulation only — shows plan without touching any file
# False = executes for real (moves files, sends duplicates to Recycle Bin)
DRY_RUN = True
# ============================================================

YEAR_PATTERN = re.compile(r"^(19|20)\d{2}$")


def format_size(b):
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if b < 1024:
            return f"{b:.1f} {unit}"
        b /= 1024
    return f"{b:.1f} PB"


def load_scan(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def parse_file_identity(file_info, root_str):
    """
    Given a file and its root, return:
      - project_name: the folder treated as the project
      - internal_path: the relative path BELOW the project folder (preserving subfolders)

    Handles any of these structures:
      root / ProjectName / sub / file.ext       -> project=ProjectName
      root / 2024 / ProjectName / sub / file.ext -> project=ProjectName
      root / file.ext (file directly in root)   -> project="__root__"
    """
    fp = PureWindowsPath(file_info["path"])
    root = PureWindowsPath(root_str)

    try:
        rel = fp.relative_to(root)
    except ValueError:
        # Path doesn't start with root — use filename only
        return "__root__", PureWindowsPath(file_info["name"])

    parts = rel.parts

    if len(parts) == 1:
        # File sits directly in root
        return "__root__", PureWindowsPath(parts[0])

    # Check if first part looks like a year
    if YEAR_PATTERN.match(parts[0]):
        if len(parts) == 2:
            # root / 2024 / file.ext  (no project subfolder)
            return "__root__", PureWindowsPath(parts[1])
        else:
            # root / 2024 / ProjectName / [sub/] file.ext
            project_name  = parts[1]
            internal_path = PureWindowsPath(*parts[2:])
            return project_name, internal_path
    else:
        # root / ProjectName / [sub/] file.ext
        project_name  = parts[0]
        internal_path = PureWindowsPath(*parts[1:])
        return project_name, internal_path


def build_plan(scan_data):
    """
    For each file, determine project + internal path.
    Group files that share the same (project, internal_path) — these are
    candidates for duplicate/version resolution.
    Build a list of move + delete operations.
    """
    dest = Path(DESTINATION_ROOT)

    # Key: (project_name, internal_path_str) -> list of file_info
    groups = defaultdict(list)

    for f in scan_data["files"]:
        root_str = f["root"]
        project, internal = parse_file_identity(f, root_str)
        f["_project"]  = project
        f["_internal"] = str(internal)
        groups[(project, str(internal))].append(f)

    operations = []
    to_delete  = []
    conflicts  = []

    for (project, internal_str), group in sorted(groups.items()):
        dst_path = dest / project / internal_str

        if len(group) == 1:
            # Unique — move as-is
            f = group[0]
            operations.append({
                "action": "move",
                "src":    f["path"],
                "dst":    str(dst_path),
                "reason": "unique",
                "size":   f["size"],
                "project": project,
            })

        else:
            hashes = [f.get("hash") for f in group]

            if len(set(hashes)) == 1:
                # Real duplicates — keep newest, delete rest
                group_sorted = sorted(group, key=lambda f: f["modified"], reverse=True)
                keeper     = group_sorted[0]
                duplicates = group_sorted[1:]

                operations.append({
                    "action":              "move",
                    "src":                 keeper["path"],
                    "dst":                 str(dst_path),
                    "reason":              "duplicate_keep_newest",
                    "size":                keeper["size"],
                    "project":             project,
                    "duplicates_deleted":  [d["path"] for d in duplicates],
                })
                for d in duplicates:
                    to_delete.append(d["path"])

            else:
                # Different versions — keep all, rename older with date suffix
                group_sorted = sorted(group, key=lambda f: f["modified"])
                conflicts.append({
                    "project":  project,
                    "path":     internal_str,
                    "versions": len(group_sorted),
                    "files":    [f["path"] for f in group_sorted],
                })

                internal_p = PureWindowsPath(internal_str)
                stem = internal_p.stem
                ext  = internal_p.suffix
                parent = internal_p.parent

                for idx, f in enumerate(group_sorted):
                    if idx < len(group_sorted) - 1:
                        dt       = datetime.fromtimestamp(f["modified"])
                        new_name = f"{stem}_v{dt.strftime('%Y%m%d')}{ext}"
                    else:
                        new_name = internal_p.name

                    # Avoid collision if two versions share the same date
                    candidate = dest / project / str(parent) / new_name
                    counter   = 1
                    while any(op["dst"] == str(candidate) for op in operations):
                        new_name  = f"{stem}_v{datetime.fromtimestamp(f['modified']).strftime('%Y%m%d')}_{counter}{ext}"
                        candidate = dest / project / str(parent) / new_name
                        counter  += 1

                    operations.append({
                        "action":  "move",
                        "src":     f["path"],
                        "dst":     str(candidate),
                        "reason":  "different_version",
                        "size":    f["size"],
                        "project": project,
                    })

    return operations, to_delete, conflicts


def execute(operations, to_delete, dry_run):
    try:
        from send2trash import send2trash
        use_send2trash = True
    except ImportError:
        use_send2trash = False
        if not dry_run:
            print("  [!!] send2trash not found — duplicates will be permanently deleted")
            confirm = input("  Continue with permanent deletion? (YES/no): ")
            if confirm.strip().upper() != "YES":
                print("  Cancelled.")
                return [], []

    move_errs = []
    del_errs  = []

    # Move files
    print(f"\n  Moving {len(operations):,} files...")
    for i, op in enumerate(operations):
        src = Path(op["src"])
        dst = Path(op["dst"])
        try:
            if not dry_run:
                dst.parent.mkdir(parents=True, exist_ok=True)
                # Handle rare destination collision
                if dst.exists():
                    stem, ext = dst.stem, dst.suffix
                    counter   = 1
                    while dst.exists():
                        dst     = dst.parent / f"{stem}_{counter}{ext}"
                        counter += 1
                shutil.move(str(src), str(dst))
            move_errs  # no-op for dry run
        except Exception as e:
            move_errs.append({"src": op["src"], "dst": op["dst"], "error": str(e)})

        if (i + 1) % 100 == 0 or (i + 1) == len(operations):
            pct = (i + 1) / len(operations) * 100
            print(f"    [{pct:.1f}%] {i+1:,}/{len(operations):,}", end="\r")

    ok = len(operations) - len(move_errs)
    print(f"\n    [OK] {ok:,} files moved")
    if move_errs:
        print(f"    [!!] {len(move_errs):,} move errors")

    # Delete duplicates
    if to_delete:
        print(f"\n  Sending {len(to_delete):,} duplicates to Recycle Bin...")
        for path_str in to_delete:
            p = Path(path_str)
            try:
                if not dry_run and p.exists():
                    if use_send2trash:
                        send2trash(str(p))
                    else:
                        p.unlink()
            except Exception as e:
                del_errs.append({"path": path_str, "error": str(e)})

        ok_del = len(to_delete) - len(del_errs)
        print(f"    [OK] {ok_del:,} duplicates removed")
        if del_errs:
            print(f"    [!!] {len(del_errs):,} delete errors")

    return move_errs, del_errs


def main():
    print("=" * 60)
    print("  PROJECT CONSOLIDATOR v3")
    print("  Motion Design Edition")
    print("  Mode:", "SIMULATION (DRY RUN)" if DRY_RUN else "** LIVE EXECUTION **")
    print("=" * 60)

    if not Path(SCAN_JSON).exists():
        print(f"[ERROR] Scan file not found: {SCAN_JSON}")
        print("   Run first: python 1_scan_duplicates.py")
        return

    print(f"\nLoading scan: {SCAN_JSON}")
    scan_data = load_scan(SCAN_JSON)
    print(f"  {scan_data['total_files']:,} files | {format_size(scan_data['total_size'])}")

    print("\nBuilding consolidation plan...")
    operations, to_delete, conflicts = build_plan(scan_data)

    total_move_size = sum(op["size"] for op in operations)
    total_del_size  = sum(
        next((f["size"] for f in scan_data["files"] if f["path"] == p), 0)
        for p in to_delete
    )

    # Summary by project
    by_project = defaultdict(lambda: {"files": 0, "size": 0})
    for op in operations:
        by_project[op["project"]]["files"] += 1
        by_project[op["project"]]["size"]  += op["size"]

    print(f"\nPlan summary:")
    print(f"  Files to move:        {len(operations):,}  ({format_size(total_move_size)})")
    print(f"  Duplicates to delete: {len(to_delete):,}  ({format_size(total_del_size)} freed)")
    print(f"  Version conflicts:    {len(conflicts):,}  (all versions preserved with date suffix)")
    print(f"  Destination:          {DESTINATION_ROOT}")

    print(f"\nProjects detected ({len(by_project)}):")
    for proj, info in sorted(by_project.items()):
        print(f"  [{info['files']:>4} files | {format_size(info['size']):>10}]  {proj}")

    if conflicts:
        print(f"\nVersion conflicts (first 10 of {len(conflicts)}):")
        for c in conflicts[:10]:
            print(f"  [{c['versions']} versions] {c['project']} / {c['path']}")
            for fp in c["files"]:
                print(f"    <- {fp}")
        if len(conflicts) > 10:
            print(f"  ... and {len(conflicts) - 10} more")

    if to_delete:
        print(f"\nDuplicates to delete (first 10 of {len(to_delete)}):")
        for p in to_delete[:10]:
            print(f"  [DEL] {p}")
        if len(to_delete) > 10:
            print(f"  ... and {len(to_delete) - 10} more")

    # Preview of destination structure
    print(f"\nDestination structure preview:")
    preview_paths = sorted(set(
        str(Path(op["dst"]).relative_to(DESTINATION_ROOT).parts[0])
        + " / " +
        str(Path(op["dst"]).relative_to(DESTINATION_ROOT).parts[1])
        if len(Path(op["dst"]).relative_to(DESTINATION_ROOT).parts) > 1
        else str(Path(op["dst"]).relative_to(DESTINATION_ROOT).parts[0])
        for op in operations[:100]
    ))
    for p in preview_paths[:15]:
        print(f"  {DESTINATION_ROOT}\\{p}\\...")

    # Save log
    log = {
        "generated_at":       datetime.now().isoformat(),
        "dry_run":            DRY_RUN,
        "destination":        DESTINATION_ROOT,
        "files_to_move":      len(operations),
        "total_move_size":    total_move_size,
        "duplicates_deleted": len(to_delete),
        "total_freed":        total_del_size,
        "version_conflicts":  len(conflicts),
        "projects":           dict(by_project),
        "operations":         operations,
        "to_delete":          to_delete,
        "conflict_details":   conflicts,
    }
    Path(OPERATIONS_LOG).parent.mkdir(parents=True, exist_ok=True)
    with open(OPERATIONS_LOG, "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=2)
    print(f"\n[OK] Log saved: {OPERATIONS_LOG}")

    if DRY_RUN:
        print("\n" + "=" * 60)
        print("  SIMULATION COMPLETE")
        print("  Review the plan above.")
        print("  When ready: set DRY_RUN = False and run again.")
        print("=" * 60)
    else:
        print(f"\n{'=' * 60}")
        print(f"  WARNING: This will MOVE {len(operations):,} files")
        print(f"  and DELETE {len(to_delete):,} duplicates (Recycle Bin).")
        print(f"  Destination: {DESTINATION_ROOT}")
        print(f"{'=' * 60}")
        confirm = input("\nType YES to confirm: ")
        if confirm.strip().upper() == "YES":
            move_errs, del_errs = execute(operations, to_delete, dry_run=False)
            print(f"\n[OK] Consolidation complete: {DESTINATION_ROOT}")
            if move_errs or del_errs:
                print(f"     Errors — move: {len(move_errs)} | delete: {len(del_errs)}")
                print(f"     Check the log: {OPERATIONS_LOG}")
        else:
            print("Operation cancelled.")


if __name__ == "__main__":
    main()
