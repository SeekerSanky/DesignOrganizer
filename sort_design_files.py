#!/usr/bin/env python3
"""Sort design files from a Bulk folder into matching room destination folders.

Usage examples:
  ./sort_design_files.py /Volumes/Mac Pitara/IteriorDesigns/Bulk
  ./sort_design_files.py /Volumes/Mac Pitara/IteriorDesigns/Bulk --base /Volumes/Mac Pitara/IteriorDesigns
  ./sort_design_files.py /Volumes/Mac Pitara/IteriorDesigns/Bulk --dry-run
"""

from __future__ import annotations

import argparse
import re
import shutil
from collections import Counter
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

DESTINATION_KEYWORDS: Dict[str, List[str]] = {
    "Kitchen": ["kitchen", "cook", "cooking", "chef", "pantry"],
    "Bed Rooms": ["bedroom", "bed", "sleep", "master", "wardrobe", "night", "kids", "children", "guest", "room"],
    "Living": ["livingroom", "living room", "lounge", "family", "sofa", "television", "tv", "drawing room", "hall", "entertainment"],
    "Bathroom": ["bathroom", "bath", "washroom", "wc", "shower", "sink", "vanity", "toilet"],
    "Crockery Units": ["dining", "dining room", "table", "chair", "buffet", "crockery", "plate", "glass", "cutlery"],
    "TV Units": ["tv", "television", "media room", "home theater", "home theatre", "entertainment unit"],
    "Balcony": ["balcony", "terrace", "patio", "outdoor", "veranda"],
    "Entrance": ["foyer", "hall", "entry", "vestibule", "entrance"],
    "Study": ["study", "workspace", "office", "desk", "library", "pooja", "puja"],
    "Interior": ["interior", "ads", "marketing", "promo", "brochure", "presentation"],
    "Tours": ["tour", "home tour", "house tour", "final tour", "luxury home", "showcase"],
}

EXTENSION_TO_GROUP: Dict[str, str] = {
    ".jpg": "images",
    ".jpeg": "images",
    ".png": "images",
    ".gif": "images",
    ".bmp": "images",
    ".tif": "images",
    ".tiff": "images",
    ".webp": "images",
    ".mp4": "videos",
    ".mov": "videos",
    ".avi": "videos",
    ".mkv": "videos",
    ".flv": "videos",
    ".mpg": "videos",
    ".mpeg": "videos",
    ".pdf": "documents",
    ".dwg": "2d_3d",
    ".dxf": "2d_3d",
    ".skp": "3d_models",
    ".obj": "3d_models",
    ".fbx": "3d_models",
    ".3ds": "3d_models",
    ".max": "3d_models",
    ".png": "images",
    ".svg": "images",
    ".cad": "2d_3d",
    ".ai": "vector",
    ".psd": "graphics",
}

UNSORTED_FOLDER = "Unsorted"

def normalize_text(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def build_destination_map(base_dir: Path, source_dir: Path) -> Dict[str, Path]:
    candidates: Dict[str, Path] = {}
    for entry in base_dir.iterdir():
        if not entry.is_dir():
            continue
        if entry.samefile(source_dir):
            continue
        if entry.name.startswith("."):
            continue
        key = normalize_text(entry.name)
        if key:
            candidates[key] = entry

    for canonical in DESTINATION_KEYWORDS:
        key = normalize_text(canonical)
        if key and key not in candidates:
            candidates[key] = base_dir / canonical
    return candidates


def build_keyword_map(dest_dirs: Dict[str, Path]) -> Dict[str, Path]:
    keyword_map: Dict[str, Path] = {}
    for canonical, path in dest_dirs.items():
        words = canonical.split()
        for word in words:
            keyword_map[word] = path
        keyword_map[canonical] = path
        for room, keywords in DESTINATION_KEYWORDS.items():
            if normalize_text(room) == canonical:
                for keyword in keywords:
                    keyword_map[normalize_text(keyword)] = path
    return keyword_map


def match_destination(file_name: str, keyword_map: Dict[str, Path]) -> Optional[Path]:
    normalized = normalize_text(file_name)
    tokens = normalized.split()
    best_score = 0
    best_path: Optional[Path] = None

    for keyword, dest in keyword_map.items():
        if not keyword:
            continue
        if keyword in normalized:
            score = len(keyword)
            if score > best_score:
                best_score = score
                best_path = dest

    if best_path is not None:
        return best_path

    for token in tokens:
        if token in keyword_map:
            return keyword_map[token]
    return None


def resolve_target_path(target_path: Path) -> Path:
    if not target_path.exists():
        return target_path
    directory = target_path.parent
    stem = target_path.stem
    suffix = target_path.suffix
    counter = 1
    while True:
        candidate = directory / f"{stem}_{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def move_file(source: Path, target_dir: Path, dry_run: bool) -> Tuple[bool, Path]:
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / source.name
    target_path = resolve_target_path(target_path)
    if dry_run:
        return True, target_path
    shutil.move(str(source), str(target_path))
    return True, target_path


def process_bulk(source_dir: Path, base_dir: Path, dry_run: bool = False) -> None:
    source_dir = source_dir.resolve()
    base_dir = base_dir.resolve()
    if not source_dir.is_dir():
        raise ValueError(f"Source directory does not exist or is not a directory: {source_dir}")
    if not base_dir.is_dir():
        raise ValueError(f"Destination base directory does not exist or is not a directory: {base_dir}")

    dest_dirs = build_destination_map(base_dir, source_dir)
    keyword_map = build_keyword_map(dest_dirs)

    summary: Counter[str] = Counter()
    moved_files = 0
    skipped_files = 0

    for path in source_dir.rglob("*"):
        if path.is_dir():
            continue
        if path.name.startswith("."):
            continue

        destination = match_destination(path.name, keyword_map)
        if destination is None:
            destination = base_dir / UNSORTED_FOLDER
            summary[UNSORTED_FOLDER] += 1
        else:
            summary[destination.name] += 1

        moved, final_path = move_file(path, destination, dry_run)
        if moved:
            moved_files += 1
            action = "Would move" if dry_run else "Moved"
            print(f"{action}: {path.relative_to(source_dir)} -> {final_path.relative_to(base_dir)}")
        else:
            skipped_files += 1

    print("\nSummary:")
    print(f"  Source: {source_dir}")
    print(f"  Base destination: {base_dir}")
    print(f"  Processed files: {moved_files}")
    if skipped_files:
        print(f"  Skipped files: {skipped_files}")
    for dest_name, count in summary.most_common():
        print(f"  {dest_name}: {count}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Move files from a Bulk directory into matching destination folders under a base path."
    )
    parser.add_argument("source", help="Source directory containing files to move.")
    parser.add_argument(
        "--base",
        help="Base directory that contains destination folders. Defaults to the source parent directory.",
        default=None,
    )
    parser.add_argument(
        "--dry-run",
        help="Show what would be moved without changing files.",
        action="store_true",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    source_dir = Path(args.source).expanduser()
    base_dir = Path(args.base).expanduser() if args.base else source_dir.parent
    process_bulk(source_dir, base_dir, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
