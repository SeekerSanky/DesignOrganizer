#!/usr/bin/env python3
"""Content-based sorter: compare images and videos to destination folders visually.

Usage:
  ./content_sorter.py --base /Volumes/Mac Pitara/IteriorDesigns --source /Volumes/Mac Pitara/IteriorDesigns/Unsorted --dry-run

Algorithm:
- Build representative average-hash (aHash) signatures for images inside each destination folder.
- For each file in source:
  - If image: compute aHash and compare to destination signatures using Hamming distance.
  - If video: try to extract first frame using `ffmpeg` and treat as image; if ffmpeg missing, skip content check.
- If best match distance <= threshold -> move to that folder; otherwise leave in Unsorted.

This is a lightweight visual similarity approach that doesn't require ML frameworks.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
from collections import defaultdict, Counter
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import subprocess
import math

IMAGE_EXT = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tif', '.tiff', '.webp', '.svg'}
VIDEO_EXT = {'.mp4', '.mov', '.avi', '.mkv', '.flv', '.mpg', '.mpeg'}

HASH_SIZE = 8  # aHash size -> 8x8 -> 64-bit
DIST_THRESHOLD = 12  # Hamming distance threshold for "similar"


def is_image(p: Path) -> bool:
    return p.suffix.lower() in IMAGE_EXT


def is_video(p: Path) -> bool:
    return p.suffix.lower() in VIDEO_EXT


def ahash_from_raw_bytes(pixels: bytes) -> int:
    # pixels: bytes length == HASH_SIZE*HASH_SIZE grayscale values 0-255
    vals = list(pixels)
    if not vals:
        return 0
    avg = sum(vals) / len(vals)
    bits = 0
    for i, p in enumerate(vals):
        if p > avg:
            bits |= 1 << i
    return bits


def ffmpeg_extract_raw_gray(path: Path, hash_size: int = HASH_SIZE) -> Optional[bytes]:
    # use ffmpeg to output a small grayscale raw frame of size hash_size x hash_size
    cmd = [
        'ffmpeg', '-hide_banner', '-loglevel', 'error', '-y',
        '-i', str(path),
        '-vf', f'scale={hash_size}:{hash_size},format=gray',
        '-f', 'rawvideo', '-pix_fmt', 'gray', '-'
    ]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        data = proc.stdout
        if len(data) >= hash_size * hash_size:
            return data[: hash_size * hash_size]
        return None
    except Exception:
        return None


def hamming_distance(a: int, b: int) -> int:
    x = a ^ b
    return x.bit_count()


def extract_frame_with_ffmpeg(video: Path, out: Path) -> bool:
    # extract first frame
    cmd = [
        'ffmpeg', '-hide_banner', '-loglevel', 'error', '-y',
        '-i', str(video), '-vf', 'select=eq(n\,0)', '-vframes', '1', str(out)
    ]
    try:
        subprocess.run(cmd, check=True)
        return out.exists()
    except Exception:
        return False


def build_representative_hashes(base_dir: Path) -> Dict[Path, List[int]]:
    # For each destination folder, compute hashes of up to N images and keep them
    rep: Dict[Path, List[int]] = defaultdict(list)
    for d in sorted(base_dir.iterdir()):
        if not d.is_dir():
            continue
        if d.name.startswith('.'):
            continue
        if d.name == 'Bulk' or d.name == 'Unsorted':
            continue
        count = 0
        # Prefer image files (faster). If not enough, fall back to videos.
        # First pass: images only
        for f in sorted(d.iterdir()):
            if not f.is_file():
                continue
            if not is_image(f):
                continue
            try:
                data = ffmpeg_extract_raw_gray(f, HASH_SIZE)
                if data:
                    h = ahash_from_raw_bytes(data)
                    rep[d].append(h)
                    count += 1
            except Exception:
                continue
            if count >= 40:
                break
        # Second pass: videos if needed
        if count < 40:
            for f in sorted(d.iterdir()):
                if not f.is_file():
                    continue
                if not is_video(f):
                    continue
                try:
                    data = ffmpeg_extract_raw_gray(f, HASH_SIZE)
                    if data:
                        h = ahash_from_raw_bytes(data)
                        rep[d].append(h)
                        count += 1
                except Exception:
                    continue
                if count >= 40:
                    break
    return rep


def best_match_for_image(h: int, rep: Dict[Path, List[int]]) -> Optional[Tuple[Path, int]]:
    best_path = None
    best_dist = 999
    for path, hashes in rep.items():
        for rh in hashes:
            dist = hamming_distance(h, rh)
            if dist < best_dist:
                best_dist = dist
                best_path = path
                if best_dist == 0:
                    return best_path, best_dist
    if best_path is None:
        return None
    return best_path, best_dist


def process_source(source: Path, base_dir: Path, dry_run: bool = False) -> None:
    source = source.resolve()
    base_dir = base_dir.resolve()
    if not source.is_dir():
        raise ValueError('source must be a directory')
    rep = build_representative_hashes(base_dir)
    if not rep:
        print('No representative images found in destination folders; content matching will be limited.')
    summary = Counter()
    processed = 0
    for path in sorted(source.iterdir()):
        if not path.is_file():
            continue
        target: Optional[Path] = None
        reason = ''
        if is_image(path):
            data = ffmpeg_extract_raw_gray(path, HASH_SIZE)
            if data:
                h = ahash_from_raw_bytes(data)
                best = best_match_for_image(h, rep)
                if best and best[1] <= DIST_THRESHOLD:
                    target = best[0]
                    reason = f'content(dist={best[1]})'
        elif is_video(path):
            data = ffmpeg_extract_raw_gray(path, HASH_SIZE)
            if data:
                h = ahash_from_raw_bytes(data)
                best = best_match_for_image(h, rep)
                if best and best[1] <= DIST_THRESHOLD:
                    target = best[0]
                    reason = f'video-frame(dist={best[1]})'
        # fallback: try filename keywords against folder names
        if target is None:
            name = path.name.lower()
            for d in rep.keys():
                dn = d.name.lower()
                if dn in name or any(tok in name for tok in dn.split()):
                    target = d
                    reason = 'filename-fallback'
                    break
        if target is None:
            summary['Unsorted'] += 1
            processed += 1
            print(f'Skipping: {path.name} (no match)')
            continue
        # move
        dest = target.resolve()
        dest.mkdir(parents=True, exist_ok=True)
        dest_path = dest / path.name
        # handle collision
        i = 1
        while dest_path.exists():
            dest_path = dest / f"{path.stem}_{i}{path.suffix}"
            i += 1
        if dry_run:
            print(f'Would move: {path.name} -> {dest.name}/{dest_path.name}  [{reason}]')
            summary[dest.name] += 1
        else:
            shutil.move(str(path), str(dest_path))
            print(f'Moved: {path.name} -> {dest.name}/{dest_path.name}  [{reason}]')
            summary[dest.name] += 1
        processed += 1
    print('\nSummary:')
    print(f'  Source: {source}')
    print(f'  Base: {base_dir}')
    print(f'  Processed items: {processed}')
    for k,v in summary.most_common():
        print(f'  {k}: {v}')


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument('--base', required=True)
    p.add_argument('--source', required=True)
    p.add_argument('--dry-run', action='store_true')
    return p.parse_args()


def main():
    args = parse_args()
    process_source(Path(args.source), Path(args.base), dry_run=args.dry_run)

if __name__ == '__main__':
    main()
