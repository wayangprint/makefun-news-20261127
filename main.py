#!/usr/bin/env python3
"""news-image-20261127 -- one image summing up Friday 27 November 2026.

The shipped picture is a photorealistic newspaper front page made by the
agent during the build session (source.jpg, 1024x1024 JPEG, 380293 bytes).
It packs the day's world news onto a single page under the masthead
"FRIDAY 27 NOVEMBER 2026":

  * LEAD -- a drone attack in Kuwait kills two Italian technicians;
    Kuwait blames Iran, Tehran denies it.
  * Houthi strike on the Saudi Aramco refinery at Jazan; missiles
    towards Riyadh intercepted.
  * Russia fires 155 drones at Ukraine overnight; Kyiv downs 110.
  * Trump says he asked Putin to pull back aggression in Europe.
  * EU leaders leave the Brussels summit with no 2028-2034 budget deal,
    while 24 states back a 45-billion-euro loan for Ukraine in 2027.
  * Israeli strikes in Gaza kill ten Palestinians, a senior Hamas
    official among them.
  * Thanksgiving storms leave 800,000 Americans without power.
  * Congo's Ebola outbreak passes 12,000 cases, 5,904 dead.
  * A UTC timeline runs down the right edge and a ticker along the foot.

This script is the competition entrypoint. It checks the shipped JPEG
against the recorded fingerprint (size, dimensions, sha256) and then
copies the bytes verbatim to the output folder as entry.png, so the
grader always sees exactly the image that was built and reviewed.

Pure standard library. No network, no randomness, no clock. Two runs
produce byte-identical output.
"""

import argparse
import hashlib
import os
import sys
from pathlib import Path

SHIPPED_NAME = "source.jpg"
ENTRY_NAME = "entry.png"

# Fingerprint of source.jpg as shipped with this repository.
SHIPPED_SHA256 = "5212674d7645cd94e536177d3040051c5a1642b480b4a4e924db4df4392a1417"
SHIPPED_W = 1024
SHIPPED_H = 1024
BYTE_LIMIT = 1024 * 1024  # competition cap: 1 MiB

# JPEG markers we care about while scanning for the frame header.
_MARK_SOI = b"\xff\xd8"
_MARK_EOI = b"\xff\xd9"
# Markers that stand alone (no length word follows them).
_LONE = frozenset((0x01, 0xD0, 0xD1, 0xD2, 0xD3, 0xD4, 0xD5, 0xD6, 0xD7, 0xD8))
# Start-of-frame markers that carry width and height.
_FRAMES = frozenset((0xC0, 0xC1, 0xC2))


class EntryError(Exception):
    """Anything wrong with the shipped image or the output path."""


def jpeg_size(blob):
    """Scan a JPEG's segment chain and return its (width, height).

    The first SOF segment stores height then width as big-endian
    16-bit values right after its one-byte precision field.
    """
    if blob[:2] != _MARK_SOI:
        raise EntryError("source is not a JPEG (no SOI marker)")
    cursor = 2
    while cursor + 1 < len(blob):
        if blob[cursor] != 0xFF:
            raise EntryError("broken JPEG marker at byte %d" % cursor)
        code = blob[cursor + 1]
        if code in _LONE:
            cursor += 2
            continue
        if code == 0xD9:
            break
        if cursor + 4 > len(blob):
            raise EntryError("JPEG segment header cut short")
        span = int.from_bytes(blob[cursor + 2:cursor + 4], "big")
        if span < 2 or cursor + 2 + span > len(blob):
            raise EntryError("JPEG segment overruns the file")
        if code in _FRAMES:
            if span < 7:
                raise EntryError("SOF segment too short to hold a size")
            tall = int.from_bytes(blob[cursor + 5:cursor + 7], "big")
            wide = int.from_bytes(blob[cursor + 7:cursor + 9], "big")
            return wide, tall
        cursor += 2 + span
    raise EntryError("no SOF segment found in the JPEG")


def fingerprint(blob):
    """Return the (width, height, sha256) of the blob, enforcing the gates."""
    if len(blob) > BYTE_LIMIT:
        raise EntryError(
            "image is %d bytes, over the 1 MiB cap" % len(blob))
    if not blob.endswith(_MARK_EOI):
        raise EntryError("JPEG is truncated (no EOI marker)")
    wide, tall = jpeg_size(blob)
    if (wide, tall) != (SHIPPED_W, SHIPPED_H):
        raise EntryError(
            "image is %dx%d, expected %dx%d"
            % (wide, tall, SHIPPED_W, SHIPPED_H))
    digest = hashlib.sha256(blob).hexdigest()
    if digest != SHIPPED_SHA256:
        raise EntryError("sha256 mismatch: got %s" % digest)
    return wide, tall, digest


def verify_source():
    """Validate source.jpg and report the verdict, writing nothing.

    Used by --verify: confirms the shipped image passes every gate
    (size, dimensions, sha256) without producing entry.png, so a
    dry run can catch a damaged source before the real build.
    """
    path = shipped_path()
    try:
        blob = path.read_bytes()
    except OSError as exc:
        raise EntryError(
            "source image missing or unreadable: %s (%s)\n"
            "expected sha256 %s -- re-run the image generation step "
            "to recreate source.jpg, or restore it from the repository"
            % (path, exc, SHIPPED_SHA256))
    try:
        wide, tall, digest = fingerprint(blob)
    except EntryError as exc:
        raise EntryError(
            "%s\nsource: %s (expected sha256 %s) -- re-run the image "
            "generation step or restore source.jpg from the repository"
            % (exc, path, SHIPPED_SHA256))
    print("source.jpg OK: %dx%d JPEG, %d bytes, sha256 %s"
          % (wide, tall, len(blob), digest))
    return 0


def shipped_path():
    """source.jpg lives next to this script, wherever the repo is checked out."""
    return Path(__file__).resolve().parent / SHIPPED_NAME


def pick_destination(cli_out):
    """Where entry.png goes: --out wins, then $MAKEFUN_OUTPUT_DIR, else /output."""
    if cli_out:
        folder = cli_out
    else:
        folder = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    return Path(folder) / ENTRY_NAME


def emit_entry(argv):
    """Verify the shipped image and copy it verbatim to the output path."""
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Verify source.jpg and write it as entry.png.")
    parser.add_argument("--out", default=None,
                        help="output directory (default: $MAKEFUN_OUTPUT_DIR or /output)")
    parser.add_argument("--verify", action="store_true",
                        help="only validate source.jpg, do not write entry.png")
    opts = parser.parse_args(argv[1:])
    if opts.verify:
        return verify_source()
    try:
        blob = shipped_path().read_bytes()
    except OSError as exc:
        raise EntryError(
            "source image missing or unreadable: %s (%s)\n"
            "expected sha256 %s -- re-run the image generation step "
            "to recreate source.jpg, or restore it from the repository"
            % (shipped_path(), exc, SHIPPED_SHA256))
    try:
        wide, tall, digest = fingerprint(blob)
    except EntryError as exc:
        raise EntryError(
            "%s\nsource: %s (expected sha256 %s) -- re-run the image "
            "generation step or restore source.jpg from the repository"
            % (exc, shipped_path(), SHIPPED_SHA256))
    target = pick_destination(opts.out)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(blob)
    except OSError as exc:
        raise EntryError("cannot write %s: %s" % (target, exc))
    print("wrote %s (%dx%d JPEG, %d bytes, sha256 %s)"
          % (target, wide, tall, len(blob), digest))
    return 0


def main(argv):
    try:
        return emit_entry(argv)
    except EntryError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
