#!/usr/bin/env python3
"""
Download ~100 "well done" celebration GIFs from Giphy and save them locally.

Usage:
    python3 scripts/download-gifs.py --api-key YOUR_GIPHY_KEY --out frontend/apps/screen/public/gifs

Get a free Giphy API key at: https://developers.giphy.com/
The free tier allows 100 requests/day with no restrictions on downloaded content.

The script writes:
  frontend/apps/screen/public/gifs/<slug>.gif   — downloaded files
  frontend/apps/screen/public/gifs/manifest.json — metadata array for the frontend

Run once, commit both the GIFs and the manifest — the screen Docker image only
contains what's checked into git (built from a fresh `git checkout`, no Giphy API
access at build/run time), so an ignored *.gif here means broken celebration
images in production, not just locally.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

SEARCH_TERMS = [
    "bravo", "bien joue", "super", "congratulations", "well done",
    "great job", "you did it", "amazing", "celebrate", "victory",
    "dancing happy", "party time", "thumbs up funny", "high five",
    "winner", "champion", "awesome kid", "yes", "clapping",
    "happy dance", "fist pump",
]

GIPHY_SEARCH = "https://api.giphy.com/v1/gifs/search"


def search_giphy(api_key: str, term: str, limit: int = 5) -> list[dict]:
    url = (
        f"{GIPHY_SEARCH}?api_key={api_key}"
        f"&q={urllib.parse.quote(term)}&limit={limit}&rating=g&lang=fr"
    )
    with urllib.request.urlopen(url, timeout=10) as resp:
        return json.loads(resp.read())["data"]


def download_gif(url: str, dest: Path) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:
            dest.write_bytes(resp.read())
        return True
    except Exception as e:
        print(f"  ⚠ failed {dest.name}: {e}", file=sys.stderr)
        return False


def _read_sub_blocks(f) -> None:
    """Consume a GIF sub-block sequence: size byte + that many data bytes,
    repeated until a zero-size terminator block."""
    while True:
        size = f.read(1)
        if not size or size[0] == 0:
            return
        f.read(size[0])


def gif_duration_ms(path: Path) -> int | None:
    """Sum every frame's delay from its Graphic Control Extension block to get
    this GIF's total single-loop duration, in milliseconds — used to cap the
    celebration overlay at one loop instead of a flat timeout. Pure stdlib, no
    Pillow dependency. Returns None if the file isn't a well-formed GIF87a/89a.
    """
    try:
        with path.open("rb") as f:
            if f.read(6) not in (b"GIF87a", b"GIF89a"):
                return None

            f.read(4)  # logical screen width, height
            packed = f.read(1)[0]
            f.read(2)  # background color index, pixel aspect ratio
            if packed & 0x80:  # global color table present
                f.read(3 * (2 ** ((packed & 0x07) + 1)))

            total_centiseconds = 0
            while True:
                block = f.read(1)
                if not block or block[0] == 0x3B:  # EOF or trailer
                    break
                marker = block[0]
                if marker == 0x21:  # extension introducer
                    label = f.read(1)[0]
                    if label == 0xF9:  # graphic control extension
                        size = f.read(1)[0]
                        data = f.read(size)
                        if len(data) >= 3:
                            total_centiseconds += data[1] | (data[2] << 8)
                    _read_sub_blocks(f)
                elif marker == 0x2C:  # image descriptor
                    f.read(8)  # left, top, width, height
                    img_packed = f.read(1)[0]
                    if img_packed & 0x80:  # local color table present
                        f.read(3 * (2 ** ((img_packed & 0x07) + 1)))
                    f.read(1)  # LZW minimum code size
                    _read_sub_blocks(f)
                else:  # unrecognized block — malformed file, use what we parsed so far
                    break

            return total_centiseconds * 10 if total_centiseconds > 0 else None
    except OSError:
        return None


def backfill_durations(out: Path) -> None:
    """Compute duration_ms for GIFs already on disk and update manifest.json in
    place — no Giphy API call, so it doesn't burn API quota just to add timing
    data to files that already exist."""
    manifest_path = out / "manifest.json"
    if not manifest_path.exists():
        print(f"⚠ no manifest found at {manifest_path}", file=sys.stderr)
        return

    manifest: list[dict] = json.loads(manifest_path.read_text())
    updated = 0
    for entry in manifest:
        duration = gif_duration_ms(out / entry["file"])
        if duration is not None:
            entry["duration_ms"] = duration
            updated += 1
        else:
            print(f"  ⚠ could not compute duration for {entry['file']}", file=sys.stderr)

    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    print(f"\n✓ backfilled duration_ms for {updated}/{len(manifest)} GIFs → {manifest_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Download celebration GIFs from Giphy")
    parser.add_argument("--api-key", help="Giphy API key (required unless --backfill)")
    parser.add_argument("--out", default="frontend/apps/screen/public/gifs", help="Output directory")
    parser.add_argument("--per-term", type=int, default=5, help="GIFs per search term")
    parser.add_argument(
        "--backfill", action="store_true",
        help="Compute duration_ms for GIFs already on disk and update manifest.json — no API call",
    )
    args = parser.parse_args()

    out = Path(args.out)

    if args.backfill:
        backfill_durations(out)
        return

    if not args.api_key:
        parser.error("--api-key is required unless --backfill is set")

    out.mkdir(parents=True, exist_ok=True)

    manifest: list[dict] = []
    seen_ids: set[str] = set()

    for term in SEARCH_TERMS:
        print(f"→ Searching: {term!r}")
        try:
            results = search_giphy(args.api_key, term, limit=args.per_term)
        except Exception as e:
            print(f"  ⚠ search failed: {e}", file=sys.stderr)
            continue

        for gif in results:
            gif_id = gif["id"]
            if gif_id in seen_ids:
                continue
            seen_ids.add(gif_id)

            url = gif["images"]["downsized"]["url"].split("?")[0]  # strip cache-bust params
            slug = f"{gif_id}.gif"
            dest = out / slug

            print(f"  ↓ {slug}")
            if download_gif(url, dest):
                manifest.append({
                    "id": gif_id,
                    "file": slug,
                    "title": gif.get("title", ""),
                    "term": term,
                    "duration_ms": gif_duration_ms(dest),
                })
            time.sleep(0.1)  # be polite to the API

        if len(manifest) >= 100:
            break

    manifest_path = out / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    print(f"\n✓ {len(manifest)} GIFs downloaded → {manifest_path}")


if __name__ == "__main__":
    main()
