#!/usr/bin/env python3
"""
Dump Bigbig .datps2 text files (MotorStorm Arctic Edge, PS2) to UTF-8 text.

Layout (little endian), worked out from Text_CHAIN1_en.datps2:
  0x00  4   id/hash of the file (not needed)
  0x04  4   number of strings (N)
  0x08  4   offset of the offset table (0x20)
  0x0C  4   size of the offset table (N * 4)
  0x10  4   start of the string data
  0x14  4   (unused here)
  0x18  4   end of the string data = start of the hash table
  0x1C  4   size of the hash table (N * 4)
  0x20  N*4 offsets of each string, relative to the string data start
  then      null-terminated UTF-8 strings, 4-byte aligned
  at 0x18   N*4 hash values, one per string (hash of the original key,
            which isn't stored, so strings are identified by index)

Usage:
  python datps2_dump.py file.datps2            -> writes file.txt next to it
  python datps2_dump.py folder out_folder      -> every .datps2 under folder
"""
import os
import struct
import sys


def parse(data):
    if len(data) < 0x20:
        raise ValueError("file too small")
    _id, count, tbl, tbl_size, base, _x, hash_start, _hs = struct.unpack_from("<8I", data, 0)
    if tbl + count * 4 > len(data) or base > len(data):
        raise ValueError("header values out of range (different format?)")
    offs = struct.unpack_from("<%dI" % count, data, tbl)
    hashes = []
    if hash_start + count * 4 <= len(data):
        hashes = struct.unpack_from("<%dI" % count, data, hash_start)
    out = []
    for i, o in enumerate(offs):
        s = base + o
        if s >= len(data):
            out.append(("<out of range>", hashes[i] if hashes else 0))
            continue
        e = data.index(b"\0", s)
        out.append((data[s:e].decode("utf-8", errors="replace"), hashes[i] if hashes else 0))
    return out


def dump(src, dst):
    with open(src, "rb") as f:
        data = f.read()
    try:
        rows = parse(data)
    except Exception as e:
        print(f"{src}: {e}")
        return 0
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    with open(dst, "w", encoding="utf-8", newline="\n") as o:
        for i, (text, h) in enumerate(rows):
            text = text.replace("\n", "\\n").replace("\r", "\\r")
            o.write(f"{i}\t{h:08X}\t{text}\n")
    print(f"{src}: {len(rows)} strings -> {dst}")
    return len(rows)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    src = sys.argv[1]
    if os.path.isdir(src):
        out = sys.argv[2] if len(sys.argv) > 2 else src + "_txt"
        for r, _, fs in os.walk(src):
            for f in sorted(fs):
                if f.lower().endswith(".datps2"):
                    rel = os.path.relpath(os.path.join(r, f), src)
                    dump(os.path.join(r, f), os.path.join(out, os.path.splitext(rel)[0] + ".txt"))
    else:
        dump(src, sys.argv[2] if len(sys.argv) > 2 else os.path.splitext(src)[0] + ".txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
