#!/usr/bin/env python3
"""Interactive reviewer for Unsorted files.

Usage:
  ./review_unmatched.py --base '/Volumes/Mac Pitara/IteriorDesigns' --source '/Volumes/Mac Pitara/IteriorDesigns/Unsorted'

Behavior:
- Opens each file (macOS `open`) and prompts you to pick a destination folder by number.
- Commands: number -> move, s -> skip, q -> quit, c -> create new folder

Be careful: moving is immediate. Use --dry-run to preview moves.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path
from typing import List

IMAGE_VIDEO_EXT = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tif', '.tiff', '.webp', '.mp4', '.mov', '.avi', '.mkv'}


def list_destinations(base: Path) -> List[Path]:
    dirs = [d for d in sorted(base.iterdir()) if d.is_dir() and not d.name.startswith('.')]
    return dirs


def open_file(path: Path) -> None:
    try:
        subprocess.Popen(['open', str(path)])
    except Exception:
        pass


def prompt_choice(file_name: str, dests: List[Path]) -> str:
    print('\nFile:', file_name)
    print('Choose destination:')
    for i, d in enumerate(dests, start=1):
        print(f'  {i}) {d.name}')
    print('  s) skip')
    print('  c) create new folder')
    print('  q) quit')
    return input('Selection: ').strip()


def ensure_folder(base: Path, name: str) -> Path:
    target = base / name
    target.mkdir(parents=True, exist_ok=True)
    return target


def review(source: Path, base: Path, dry_run: bool = False) -> None:
    dests = list_destinations(base)
    # Always show Unsorted as last option for manual grouping
    unsorted = base / 'Unsorted'
    if unsorted not in dests:
        dests.append(unsorted)

    files = [p for p in sorted(source.iterdir()) if p.is_file() and (p.suffix.lower() in IMAGE_VIDEO_EXT or True)]
    print(f'Found {len(files)} items to review in {source}')
    for p in files:
        open_file(p)
        while True:
            sel = prompt_choice(p.name, dests)
            if not sel:
                continue
            if sel.lower() == 's':
                print('Skipped\n')
                break
            if sel.lower() == 'q':
                print('Quiting reviewer.')
                return
            if sel.lower() == 'c':
                new_name = input('New folder name: ').strip()
                if not new_name:
                    continue
                new_dest = ensure_folder(base, new_name)
                dests.insert(-1, new_dest)
                print(f'Created {new_dest}\n')
                continue
            # numeric selection
            if sel.isdigit():
                idx = int(sel)
                if 1 <= idx <= len(dests):
                    target = dests[idx-1]
                    dest_path = target / p.name
                    # de-conflict
                    i = 1
                    while dest_path.exists():
                        dest_path = target / f"{p.stem}_{i}{p.suffix}"
                        i += 1
                    if dry_run:
                        print(f'Would move: {p} -> {dest_path}\n')
                    else:
                        shutil.move(str(p), str(dest_path))
                        print(f'Moved: {p.name} -> {target.name}\n')
                    break
                else:
                    print('Invalid number')
            else:
                print('Unknown command')


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument('--base', required=True)
    p.add_argument('--source', required=True)
    p.add_argument('--dry-run', action='store_true')
    return p.parse_args()


def main():
    args = parse_args()
    review(Path(args.source), Path(args.base), dry_run=args.dry_run)

if __name__ == '__main__':
    main()
