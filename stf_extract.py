#!/usr/bin/env python3
"""
Extractor for Bigbig "STuF" (.stf) bundles (MotorStorm Arctic Edge, PS2).

Layout (little endian), worked out from FE_CHARACTER_0002.stf:
  0x00  4   magic bytes "FuTS" (the u32 reads "STuF")
  0x04  4   payload end offset (where the directory starts)
  0x08  4   same value again
  0x0C  4   number of entries
  0x10..0x7F  zeros
  0x80  ...  resource data, each block 16-byte aligned
  at payload end: <count> directory entries of 0x110 bytes each:
      0x000  256   path, null terminated (e.g. characters\\models\\X.PS2_MODEL_MAIN)
      0x100  4     u32: low 24 bits = data offset / 16, high 8 bits = unknown flag
      0x104  4     u32: data size
      0x108  8     zeros

Usage:
  python stf_extract.py file.stf out_dir
  python stf_extract.py folder_with_stf out_dir
  python stf_extract.py file.stf --list
"""
import argparse
import os
import struct
import sys

MAGIC = b"FuTS"
ENTRY_SIZE = 0x110
NAME_SIZE = 0x100


def parse_stf(data):
    if len(data) < 0x80 or data[:4] != MAGIC:
        raise ValueError("not an STF file (bad magic)")
    end1, end2, count = struct.unpack_from("<III", data, 4)
    warnings = []
    if end1 != end2:
        warnings.append("the two payload sizes differ")
    footer = end1
    expected = footer + count * ENTRY_SIZE
    if expected != len(data):
        warnings.append(
            f"file is {len(data)} bytes but header implies {expected}"
        )
    entries = []
    for i in range(count):
        base = footer + i * ENTRY_SIZE
        if base + ENTRY_SIZE > len(data):
            warnings.append(f"entry {i} is outside the file")
            break
        raw = data[base:base + NAME_SIZE]
        name = raw.split(b"\0")[0].decode("latin-1")
        packed, size = struct.unpack_from("<II", data, base + NAME_SIZE)
        offset = (packed & 0xFFFFFF) * 16
        flag = packed >> 24
        entries.append((name, offset, size, flag))
    return entries, warnings, footer


def safe_path(root, name):
    parts = [p for p in name.replace("\\", "/").split("/") if p not in ("", ".", "..")]
    parts = [p.replace(":", "_") for p in parts] or ["unnamed"]
    return os.path.join(root, *parts)


def process(path, out, list_only):
    with open(path, "rb") as f:
        data = f.read()
    try:
        entries, warnings, footer = parse_stf(data)
    except ValueError as e:
        print(f"{path}: {e}")
        return 0
    print(f"{path}: {len(entries)} entries, payload ends at 0x{footer:X}")
    for w in warnings:
        print(f"  [warn] {w}")
    n = 0
    for i, (name, off, size, flag) in enumerate(entries):
        bad = off + size > footer
        if list_only:
            print(f"  {i:4d}  {off:08X}  {size:9d}  flag={flag:02X}  {name}"
                  + ("  [OUT OF RANGE]" if bad else ""))
            continue
        if bad:
            print(f"  [skip] {name}: data outside payload")
            continue
        dest = safe_path(out, name)
        base, ext = os.path.splitext(dest)
        k = 2
        while os.path.exists(dest):
            dest = f"{base}__{k}{ext}"
            k += 1
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as o:
            o.write(data[off:off + size])
        n += 1
    return n


def main():
    ap = argparse.ArgumentParser(description="Extract STF bundles")
    ap.add_argument("src", help=".stf file or a folder containing .stf files")
    ap.add_argument("out", nargs="?", help="output directory")
    ap.add_argument("--list", action="store_true", help="only list entries")
    args = ap.parse_args()
    if not args.list and not args.out:
        ap.error("output directory required (or use --list)")

    files = []
    if os.path.isdir(args.src):
        for r, _, fs in os.walk(args.src):
            files += [os.path.join(r, f) for f in sorted(fs) if f.lower().endswith(".stf")]
    else:
        files = [args.src]

    total = 0
    for p in files:
        stem = os.path.splitext(os.path.basename(p))[0]
        dest = os.path.join(args.out, stem) if args.out else None
        total += process(p, dest, args.list)
    if not args.list:
        print(f"done: {total} files written")


if __name__ == "__main__":
    sys.exit(main())
