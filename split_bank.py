"""
Splits a sound bank (matched .PS2_GAD_MAIN +
.PS2_PCM_MAIN pair, same base name) into individual decoded WAV files.

Usage:
    python3 split_bank.py BASE.PS2_GAD_MAIN BASE.PS2_PCM_MAIN out_dir/ [sample_rate]
"""
import struct, wave, sys, os
from ps_adpcm_decode import decode_ps_adpcm

def parse_gad_entries(gad: bytes):
    """Finds the entry table in a GAD file and returns [(index, pcm_offset), ...].
    Entry format (20 bytes, little-endian): H index, H 0xffff marker,
    i tableA_offset, i pcm_offset, I const1, I const2.
    The table start is located by scanning for the 0xffff marker pattern
    with a sequential index, which is more robust than trusting the
    header's own offset fields (which vary / aren't fully reverse engineered)."""
    for start in range(0, len(gad) - 20):
        try:
            idx, flag, A, B, C, D = struct.unpack_from('<HHiiII', gad, start)
        except struct.error:
            continue
        if idx == 0 and flag == 0xffff and B == 0:
            # candidate start -- verify next few entries are sequential
            ok = True
            entries = []
            i = 0
            while True:
                chunk = gad[start + i*20:start + i*20 + 20]
                if len(chunk) < 20:
                    break
                idx2, flag2, A2, B2, C2, D2 = struct.unpack('<HHiiII', chunk)
                if flag2 != 0xffff or idx2 != i:
                    break
                entries.append((idx2, B2))
                i += 1
            if len(entries) >= 2:
                return entries
    raise ValueError("Could not locate entry table in GAD file")

def split_bank(gad_path, pcm_path, out_dir, sample_rate=22050):
    with open(gad_path, 'rb') as f:
        gad = f.read()
    with open(pcm_path, 'rb') as f:
        pcm = f.read()

    entries = parse_gad_entries(gad)
    offsets = [off for _, off in entries] + [len(pcm)]
    os.makedirs(out_dir, exist_ok=True)

    for n, (idx, off) in enumerate(entries):
        chunk = pcm[off:offsets[n+1]]
        pcm16 = decode_ps_adpcm(chunk, sample_rate)
        out_path = os.path.join(out_dir, f"sound_{idx:02d}.wav")
        with wave.open(out_path, 'wb') as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sample_rate)
            w.writeframes(pcm16)
        print(f"{out_path}: offset={off} size={len(chunk)} -> {len(pcm16)/2/sample_rate:.2f}s")

if __name__ == '__main__':
    gad_path, pcm_path, out_dir = sys.argv[1], sys.argv[2], sys.argv[3]
    sr = int(sys.argv[4]) if len(sys.argv) > 4 else 22050
    split_bank(gad_path, pcm_path, out_dir, sr)
