import os
import hashlib
import json
from pathlib import Path

ROOT = Path("D:/Freelancing/Fusion")

EXCLUDE_DIRS = {".git", "node_modules", ".next", "__pycache__", ".pytest_cache"}

def get_file_hash(p: Path) -> str:
    try:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            while chunk := f.read(65536):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return ""

scan_results = {
    "total_files": 0,
    "total_dirs": 0,
    "categories": {
        "root_docs": [],
        "root_images": [],
        "root_scripts": [],
        "scratch_scripts": [],
        "scratch_temp_dirs": [],
        "docs": [],
        "backend_files": [],
        "frontend_files": [],
        "tests": [],
        "data_files": [],
        "snapshots": []
    },
    "hash_map": {},
    "duplicates": []
}

for root, dirs, files in os.walk(ROOT):
    # filter exclude dirs in-place
    dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS and not d.startswith("temp-chrome")]
    rel_root = os.path.relpath(root, ROOT)
    scan_results["total_dirs"] += len(dirs)

    for f in files:
        full_path = Path(root) / f
        rel_path = full_path.relative_to(ROOT).as_posix()
        scan_results["total_files"] += 1
        
        fhash = get_file_hash(full_path)
        if fhash:
            if fhash in scan_results["hash_map"]:
                scan_results["duplicates"].append({
                    "original": scan_results["hash_map"][fhash],
                    "duplicate": rel_path,
                    "hash": fhash
                })
            else:
                scan_results["hash_map"][fhash] = rel_path

        # Categorize
        if rel_root == ".":
            if f.endswith(".md"):
                scan_results["categories"]["root_docs"].append(rel_path)
            elif f.endswith(".png"):
                scan_results["categories"]["root_images"].append(rel_path)
            elif f.endswith(".js") or f.endswith(".py"):
                scan_results["categories"]["root_scripts"].append(rel_path)
        elif rel_root.startswith("scratch"):
            if f.endswith(".js") or f.endswith(".py"):
                scan_results["categories"]["scratch_scripts"].append(rel_path)
        elif rel_root.startswith("docs"):
            scan_results["categories"]["docs"].append(rel_path)
        elif rel_root.startswith("backend"):
            scan_results["categories"]["backend_files"].append(rel_path)
        elif rel_root.startswith("frontend"):
            scan_results["categories"]["frontend_files"].append(rel_path)
        elif rel_root.startswith("tests"):
            scan_results["categories"]["tests"].append(rel_path)
        elif rel_root.startswith("data"):
            scan_results["categories"]["data_files"].append(rel_path)
        elif rel_root.startswith("interface_snapshots"):
            scan_results["categories"]["snapshots"].append(rel_path)

# Find scratch temp dirs
scratch_dir = ROOT / "scratch"
if scratch_dir.exists():
    for item in scratch_dir.iterdir():
        if item.is_dir() and item.name.startswith("temp-chrome"):
            scan_results["categories"]["scratch_temp_dirs"].append(item.name)

output_file = ROOT / "docs" / "reports" / "cleanup_scan_manifest.json"
output_file.parent.mkdir(parents=True, exist_ok=True)
with open(output_file, "w", encoding="utf-8") as out:
    json.dump(scan_results, out, indent=2)

print("Scan Complete:")
print(f"Total Files: {scan_results['total_files']}")
print(f"Total Dirs: {scan_results['total_dirs']}")
print(f"Root Docs: {len(scan_results['categories']['root_docs'])}")
print(f"Root Images: {len(scan_results['categories']['root_images'])}")
print(f"Root Scripts: {len(scan_results['categories']['root_scripts'])}")
print(f"Scratch Scripts: {len(scan_results['categories']['scratch_scripts'])}")
print(f"Scratch Temp Dirs: {len(scan_results['categories']['scratch_temp_dirs'])}")
print(f"Duplicates Found: {len(scan_results['duplicates'])}")
