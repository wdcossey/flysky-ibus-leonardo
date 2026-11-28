# Usage: ./run.sh  (or: python3 tests.py <firmware.elf>)
import os, random, subprocess, sys, tempfile

HARNESS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "build", "harness")
ELF = sys.argv[1]
BYTE_US = 1e6 / 11520          # 10 bits per byte at 115200 baud

def frame(vals):
    v = vals + [1500] * (14 - len(vals))
    b = [0x20, 0x40] + [x for c in v for x in (c & 0xFF, c >> 8)]
    c = (0xFFFF - sum(b)) & 0xFFFF
    return b + [c & 0xFF, c >> 8]

def stream(chunks, start=100_000.0, period=7000.0):
    """chunks: list of byte lists (or None = silence for one period), one per period."""
    out, t = [], start
    for c in chunks:
        if c:
            out += [(t + i * BYTE_US, b) for i, b in enumerate(c)]
        t += period
    return out

def run(stim):
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.writelines(f"{t:.1f} U 1 {b}\n" for t, b in stim)
    out = subprocess.run([HARNESS, "atmega32u4", ELF, f.name], capture_output=True, text=True, check=True).stdout
    os.unlink(f.name)
    text = "".join(chr(int(p[2])) for p in (l.split() for l in out.splitlines()) if p and p[0] == "U1")
    return [l.strip() for l in text.splitlines() if l.strip()]

ok = True
def check(name, cond, info=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info else ""))

ch = [1000, 1100, 1200, 1300, 1400, 1600, 2000, 1000, 2000, 1500]
# X=ch1 Y=ch2 Z=ch5 Rx=ch3 Ry=ch4 Rz=ch6, buttons = ch7..ch10 > 1750
EXPECT = "1000 1100 1400 1200 1300 1600 b1010"

# 1. Clean stream
out = run(stream([frame(ch)] * 20))
data = [l for l in out if l != "No signal"]
check("clean: mapping and buttons", data and all(l == EXPECT for l in data), data[:1])
check("clean: one update per frame", len(data) == 20, len(data))
check("clean: no signal before and after", out[0] == "No signal" and out[-1] == "No signal")

# 2. Noise between frames, including fake headers
rnd = random.Random(3)
chunks = []
for i in range(20):
    junk = [rnd.randrange(256) for _ in range(rnd.randrange(0, 20))] + ([0x20, 0x40] if i % 3 == 0 else [])
    chunks.append(junk + frame(ch))
out = run(stream(chunks, period=9000))
data = [l for l in out if l != "No signal"]
check("noise: never wrong values", all(l == EXPECT for l in data))
check("noise: most frames decoded", len(data) >= 15, f"{len(data)}/20")

# 3. Corrupted / truncated frames are dropped, decoding recovers
chunks = [frame(ch)] * 5
bad = frame([1999] * 10); bad[10] ^= 0x01
chunks += [bad, frame([1999] * 10)[:17], frame(ch)[:5]] + [frame(ch)] * 5
out = run(stream(chunks))
data = [l for l in out if l != "No signal"]
check("corrupt: never wrong values", all(l == EXPECT for l in data))
check("corrupt: all good frames decoded", len(data) == 10, len(data))

# 4. Back-to-back frames with no gap
out = run(stream([frame(ch) * 10]))
data = [l for l in out if l != "No signal"]
check("no gap: all frames decoded", len(data) == 10 and all(l == EXPECT for l in data), len(data))

# 5. Signal loss centers everything, then recovers
out = run(stream([frame(ch)] * 5 + [None] * 30 + [frame(ch)] * 5))
idx = [i for i, l in enumerate(out) if l == "No signal"]
check("loss: reports no signal mid-stream", any(0 < i < len(out) - 1 for i in idx))
check("loss: recovers", out[-2] == EXPECT if len(out) > 1 else False)

# 6. Upper 4 bits (used by 18 channel receivers) are masked off
out = run(stream([frame([v | 0x5000 for v in ch])] * 3))
data = [l for l in out if l != "No signal"]
check("high bits: masked", data and all(l == EXPECT for l in data), data[:1])

# 7. Garbage only
out = run([(100_000 + i * BYTE_US, random.Random(9).randrange(256)) for i in range(2000)])
check("garbage: nothing decoded", all(l == "No signal" for l in out), out[:3])

print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
