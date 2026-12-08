#!/usr/bin/env python3
"""
Convert raw PS2 ADPCM (.mib, no header) to .wav.

These files have no header, so channels / interleave / sample rate have to
be given. Defaults are a best guess for the movie audio:
stereo, 0x8000-byte interleave, 48000 Hz.

Usage:
  python mib2wav.py in.mib out.wav [--channels 2] [--interleave 0x8000] [--rate 48000]
  python mib2wav.py folder out_folder          (converts every .mib inside)

Tips: compare the printed duration with the matching video. If the pitch is
wrong, change --rate; if it sounds like static or stuttering, try
--channels 1 or another --interleave (0x10, 0x800, 0x2000, 0x4000, 0x8000).
"""
import argparse
import os
import struct
import sys
import wave
from array import array

COEF = [(0, 0), (60, 0), (115, -52), (98, -55), (122, -60)]


def decode_stream(buf):
    """Decode a PS-ADPCM byte string (16-byte frames) to a list of int16."""
    h1 = h2 = 0
    out = array("h")
    for i in range(0, len(buf) - 15, 16):
        pred = buf[i] >> 4
        shift = buf[i] & 15
        if pred > 4:
            pred = 0
        if shift > 12:
            shift = 9
        f0, f1 = COEF[pred]
        for b in buf[i + 2:i + 16]:
            for nib in (b & 15, b >> 4):
                if nib > 7:
                    nib -= 16
                v = ((nib << 12) >> shift) + ((h1 * f0 + h2 * f1 + 32) >> 6)
                if v > 32767:
                    v = 32767
                elif v < -32768:
                    v = -32768
                out.append(v)
                h2 = h1
                h1 = v
    return out


def deinterleave(data, channels, interleave):
    if channels == 1:
        return [data]
    chans = [bytearray() for _ in range(channels)]
    step = interleave * channels
    for pos in range(0, len(data), step):
        for c in range(channels):
            chans[c] += data[pos + c * interleave: pos + (c + 1) * interleave]
    return [bytes(c) for c in chans]


def convert(src, dst, channels, interleave, rate):
    with open(src, "rb") as f:
        data = f.read()
    decoded = [decode_stream(c) for c in deinterleave(data, channels, interleave)]
    n = min(len(c) for c in decoded)
    inter = array("h", bytes(2 * n * channels))
    for c in range(channels):
        inter[c::channels] = decoded[c][:n]
    if sys.byteorder == "big":
        inter.byteswap()
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    with wave.open(dst, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(inter.tobytes())
    print(f"{src} -> {dst}  {n} samples/channel, {n / rate:.2f} s at {rate} Hz, {channels} ch")


def main():
    ap = argparse.ArgumentParser(description="PS2 ADPCM (.mib) to .wav")
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--channels", type=int, default=2)
    ap.add_argument("--interleave", type=lambda x: int(x, 0), default=0x8000)
    ap.add_argument("--rate", type=int, default=48000)
    a = ap.parse_args()
    if os.path.isdir(a.src):
        for r, _, fs in os.walk(a.src):
            for f in sorted(fs):
                if f.lower().endswith(".mib"):
                    rel = os.path.relpath(os.path.join(r, f), a.src)
                    convert(os.path.join(r, f), os.path.join(a.dst, os.path.splitext(rel)[0] + ".wav"),
                            a.channels, a.interleave, a.rate)
    else:
        convert(a.src, a.dst, a.channels, a.interleave, a.rate)


if __name__ == "__main__":
    sys.exit(main())
