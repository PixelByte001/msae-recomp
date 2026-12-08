import struct, sys, wave

# Standard PS-ADPCM (PSX/PS2 "VAG"-style) filter coefficient table
FILTER = [
    (0.0, 0.0),
    (60.0/64.0, 0.0),
    (115.0/64.0, -52.0/64.0),
    (98.0/64.0, -55.0/64.0),
    (122.0/64.0, -60.0/64.0),
]

def decode_ps_adpcm(data, sample_rate=22050, channels=1, stop_on_end_flag=False):
    hist1 = 0.0
    hist2 = 0.0
    out = bytearray()
    nblocks = len(data) // 16
    for b in range(nblocks):
        block = data[b*16:(b+1)*16]
        header = block[0]
        flags  = block[1]
        predictor = (header >> 4) & 0x0F
        shift     = header & 0x0F
        if predictor >= len(FILTER):
            predictor = 0  # fallback for out-of-range/garbage predictor
        f0, f1 = FILTER[predictor]
        if flags == 0x07:  # end+mute marker commonly signals stop
            if stop_on_end_flag:
                break
        samples = []
        for byte in block[2:16]:
            for nib in (byte & 0x0F, (byte >> 4) & 0x0F):
                t = nib << 12
                if t & 0x8000:
                    t -= 0x10000
                s = (t >> shift) + hist1*f0 + hist2*f1
                # clamp
                if s > 32767: s = 32767
                if s < -32768: s = -32768
                hist2 = hist1
                hist1 = s
                samples.append(int(s))
        for s in samples:
            out += struct.pack('<h', s)
    return bytes(out)

if __name__ == '__main__':
    path = sys.argv[1]
    outpath = sys.argv[2]
    sr = int(sys.argv[3]) if len(sys.argv) > 3 else 22050
    skip = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    with open(path, 'rb') as f:
        raw = f.read()[skip:]
    pcm = decode_ps_adpcm(raw, sr)
    with wave.open(outpath, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm)
    print(f"Decoded {len(raw)} bytes -> {len(pcm)} PCM bytes -> {outpath}")
