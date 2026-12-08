#!/usr/bin/env python3
"""
Extractor for "PAK " archives (Motorstorm Arctic Edge, PSP/PS2 layout).

Format (little endian):
  0x00  4   magic "PAK "
  0x04  4   version (1)
  0x08  4   number of files, XORed with 0xA3DA79B6
  0x0C  4   size of string table
  0x10  4   length of directory name (includes the terminating null)
  0x14  n   directory name, every byte XORed with 0xC5
  then, per file, 16 bytes:
      u32 offset of name in string table
      u32 absolute offset of file data
      u32 size
      u32 size again
  then the string table: null-terminated names, every byte XORed with 0xB5
  then the file data (first file starts at the next 0x800 boundary).

Files starting with "BBZL" are zlib compressed; they are decompressed
automatically unless --raw is given.

Usage:
  python pak_extract.py MAIN.PAK out_dir
  python pak_extract.py MAIN.PAK --list
"""
import argparse
import os
import struct
import sys
import zlib

MAGIC = b"PAK "
COUNT_KEY = 0xA3DA79B6
DIR_KEY = 0xC5
STR_KEY = 0xB5


def xor(data, key):
    return bytes(b ^ key for b in data)


def parse_pak(f):
    hdr = f.read(0x14)
    if len(hdr) < 0x14 or hdr[:4] != MAGIC:
        raise ValueError("not a PAK file (bad magic)")
    _, version, count_x, strtab_size, dirlen = struct.unpack("<4sIIII", hdr)
    count = count_x ^ COUNT_KEY

    dirname = xor(f.read(dirlen), DIR_KEY).split(b"\0")[0].decode("latin-1")

    entries = []
    for _ in range(count):
        entries.append(struct.unpack("<IIII", f.read(16)))

    strtab = f.read(strtab_size)
    if len(strtab) != strtab_size:
        raise ValueError("string table is truncated; header values look wrong")

    files = []
    for name_off, offset, size, size2 in entries:
        end = strtab.find(bytes([STR_KEY]), name_off)  # 0x00 ^ 0xB5
        if end < 0:
            end = len(strtab)
        name = xor(strtab[name_off:end], STR_KEY).decode("latin-1")
        files.append((name, offset, size, size2))
    return version, dirname, files


def try_bbzl(data):
    """Return decompressed bytes for a BBZL blob, or None if it can't be done.

    The exact BBZL header isn't documented, so look for a zlib stream
    (or raw deflate) within the first few bytes after the magic.
    """
    for wbits in (15, -15):
        for start in range(4, 33):
            if wbits == 15 and not (
                data[start:start + 1] == b"\x78"
                and data[start + 1:start + 2] in (b"\x01", b"\x5e", b"\x9c", b"\xda")
            ):
                continue
            try:
                d = zlib.decompressobj(wbits)
                out = d.decompress(data[start:])
                if not d.eof:
                    continue
                # chunked data: keep decoding following streams
                rest = d.unused_data
                while rest:
                    nxt = None
                    for skip in range(0, 17):
                        if rest[skip:skip + 1] == b"\x78":
                            nxt = skip
                            break
                    if nxt is None:
                        break
                    d2 = zlib.decompressobj(15)
                    try:
                        out += d2.decompress(rest[nxt:])
                    except zlib.error:
                        break
                    if not d2.eof:
                        break
                    rest = d2.unused_data
                if out:
                    return out
            except zlib.error:
                continue
    return None


def safe_path(root, name):
    parts = [p for p in name.replace("\\", "/").split("/") if p not in ("", ".", "..")]
    parts = [p.replace(":", "_") for p in parts]
    if not parts:
        parts = ["unnamed"]
    return os.path.join(root, *parts)


def unique(path, used):
    if path.lower() not in used:
        used.add(path.lower())
        return path
    stem, ext = os.path.splitext(path)
    n = 2
    while f"{stem}__{n}{ext}".lower() in used:
        n += 1
    new = f"{stem}__{n}{ext}"
    used.add(new.lower())
    return new


def main():
    ap = argparse.ArgumentParser(description="Extract PAK archives")
    ap.add_argument("pak")
    ap.add_argument("out", nargs="?", default=None, help="output directory")
    ap.add_argument("--list", action="store_true", help="only list contents")
    ap.add_argument("--raw", action="store_true", help="don't decompress BBZL files")
    args = ap.parse_args()

    if not args.list and not args.out:
        ap.error("output directory required (or use --list)")

    with open(args.pak, "rb") as f:
        f.seek(0, os.SEEK_END)
        total = f.tell()
        f.seek(0)
        version, dirname, files = parse_pak(f)
        print(f"version {version}, dir '{dirname}', {len(files)} files")

        used = set()
        ok = fail = 0
        for i, (name, offset, size, size2) in enumerate(files):
            if args.list:
                print(f"{i:5d}  {offset:08X}  {size:9d}  {size2:9d}  {name}")
                continue
            if offset + size > total:
                print(f"[skip] {name}: data outside archive")
                fail += 1
                continue
            f.seek(offset)
            data = f.read(size)
            if data[:4] == b"BBZL" and not args.raw:
                out = try_bbzl(data)
                if out is None:
                    print(f"[warn] {name}: BBZL decompress failed, saving raw")
                else:
                    data = out
            path = unique(safe_path(args.out, name), used)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as o:
                o.write(data)
            ok += 1
        if not args.list:
            print(f"done: {ok} written, {fail} skipped")


if __name__ == "__main__":
    sys.exit(main())
