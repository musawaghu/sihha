"""Score for the Sihha launch video: music and effects written as one piece.

D major, 96 BPM, the same beat grid as video.html, so every effect lands on the
picture event it belongs to. Effects are notes in the key, sent to the same
reverb as the music, and mixed under it.
"""

import wave
from pathlib import Path

import numpy as np

SR = 48_000
BPM = 96
BEAT = 60 / BPM
LENGTH = 38.4 * BEAT  # 24.0 s, matching the picture
N = int(round(LENGTH * SR))
rng = np.random.default_rng(7)


def note_hz(name: str) -> float:
    """'F#4' -> Hz."""
    names = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5,
             "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}
    pitch, octave = name[:-1], int(name[-1])
    return 440.0 * 2 ** ((names[pitch] + 12 * (octave + 1) - 69) / 12)


def at(beat: float) -> int:
    return int(round(beat * BEAT * SR))


class Bus:
    """A stereo track with a pan law and a reverb send."""

    def __init__(self, gain_db: float, send: float):
        self.l = np.zeros(N)
        self.r = np.zeros(N)
        self.gain = 10 ** (gain_db / 20)
        self.send = send

    def add(self, start: int, sig: np.ndarray, pan: float = 0.0, gain: float = 1.0):
        end = min(N, start + len(sig))
        if start >= N or end <= start:
            return
        s = sig[: end - start] * gain
        theta = (pan + 1) * np.pi / 4
        self.l[start:end] += s * np.cos(theta)
        self.r[start:end] += s * np.sin(theta)


def env_adsr(n: int, a: float, d: float, s: float, r: float) -> np.ndarray:
    """Attack/decay/sustain level/release, all in seconds except sustain."""
    t = np.arange(n) / SR
    total = n / SR
    e = np.where(t < a, t / max(a, 1e-4), s + (1 - s) * np.exp(-(t - a) / max(d, 1e-4)))
    rel = np.clip((total - t) / max(r, 1e-4), 0, 1)
    return e * rel


def piano(hz: float, dur: float, vel: float = 1.0) -> np.ndarray:
    """A soft felt-piano tone: few partials, slight stretch, each decaying faster."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for k in range(1, 7):
        f = hz * k * (1 + 0.0004 * k * k)
        if f > 12_000:
            break
        amp = vel / k ** 1.6
        out += amp * np.sin(2 * np.pi * f * t) * np.exp(-t * (1.6 + 1.1 * k))
    attack = np.clip(t / 0.006, 0, 1)
    tail = np.clip((dur - t) / 0.08, 0, 1)
    return out * attack * tail


def pluck(hz: float, dur: float = 0.45, bright: float = 0.35) -> np.ndarray:
    """Glassy pluck for the picture's small events: sine plus a quiet fifth above."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = np.sin(2 * np.pi * hz * t) + bright * np.sin(2 * np.pi * hz * 3 * t) * np.exp(-t * 18)
    return s * np.exp(-t * 7.5) * np.clip(t / 0.003, 0, 1)


def pad_voice(hz: float, dur: float) -> np.ndarray:
    """Warm pad: two detuned sines and a soft octave, slow in and out."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = (np.sin(2 * np.pi * hz * 0.998 * t) + np.sin(2 * np.pi * hz * 1.002 * t)
         + 0.25 * np.sin(2 * np.pi * hz * 2.001 * t))
    return s * env_adsr(n, 0.6, 1.0, 0.85, 0.7)


def kick(dur: float = 0.35) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 42 + 58 * np.exp(-t * 28)
    phase = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(phase) * np.exp(-t * 11) * np.clip(t / 0.002, 0, 1)


def click(dur: float = 0.06) -> np.ndarray:
    """A muted wooden click: mostly a damped A6, with only a dark breath of noise
    so it never reads as a broadband spike."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    noise = np.convolve(rng.standard_normal(n), np.ones(40) / 40, mode="same")
    tone = 0.85 * np.sin(2 * np.pi * 1760 * t) + 0.15 * noise
    return tone * np.exp(-t * 70) * np.clip(t / 0.002, 0, 1)


def air(dur: float = 0.7) -> np.ndarray:
    """Soft airy swell into a cut: smoothed noise, rising then gone."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    noise = rng.standard_normal(n)
    for width in (24, 12):
        noise = np.convolve(noise, np.ones(width) / width, mode="same")
    shape = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 2
    return noise * shape


# ---- harmony: a chord change on every scene start --------------------------
CHORDS = [  # (start beat, end beat, pad voicing, arpeggio pool, bass)
    (0, 6, ["D3", "F#3", "A3", "C#4", "E4"], None, None),
    (6, 11, ["B2", "D3", "F#3", "A3"], ["B3", "D4", "F#4", "A4", "D5", "F#4"], "B1"),
    (11, 15, ["G2", "B2", "D3", "F#3"], ["G3", "B3", "D4", "F#4", "B4", "D4"], "G1"),
    (15, 19, ["F#2", "A2", "D3", "F#3"], ["F#3", "A3", "D4", "F#4", "A4", "D4"], "F#1"),
    (19, 23, ["A2", "D3", "E3", "G3"], ["A3", "D4", "E4", "G4", "A4", "E4"], "A1"),
    (23, 26, ["B2", "D3", "F#3", "A3"], ["B3", "D4", "F#4", "A4", "D5", "F#4"], "B1"),
    (26, 30, ["G2", "B2", "D3", "F#3"], ["G3", "B3", "D4", "F#4", "B4", "D4"], "G1"),
    (30, 33, ["E2", "G2", "B2", "D3"], None, None),  # the honest beat: arpeggio stops
    (33, 38.4, ["D3", "F#3", "A3", "C#4", "E4"], None, "D2"),
]

pad = Bus(-26, 0.55)   # a bed, not a wall: it was crowding the low end
keys = Bus(-13, 0.40)
bass = Bus(-21, 0.10)
drums = Bus(-24, 0.15)
fx = Bus(-17, 0.55)

for start, end, voicing, pool, root in CHORDS:
    length = (end - start) * BEAT + 0.8  # overlap into the next chord
    for i, name in enumerate(voicing):
        pan = -0.5 + i / max(1, len(voicing) - 1)
        pad.add(at(start), pad_voice(note_hz(name), length), pan=pan)
    if root:
        bass.add(at(start), pad_voice(note_hz(root), (end - start) * BEAT + 0.3) * 0.9)
    if pool:
        # Eighth-note arpeggio; gentler in the reveal, fuller under the product.
        steps = int(round((end - start) * 2))
        for k in range(steps):
            beat = start + k / 2
            vel = (0.55 if start < 11 else 0.8) * (1.0 if k % 2 == 0 else 0.72)
            keys.add(at(beat), piano(note_hz(pool[k % len(pool)]), 1.2, vel), pan=0.25 * np.sin(k))

# A low, soft pulse under the two product scenes only.
for b in np.arange(11, 30, 2):
    drums.add(at(b), kick())

# Hook: sparse piano over the pad.
for beat, name in [(0.5, "A4"), (2.0, "F#4"), (3.5, "E4"), (5.0, "C#5")]:
    keys.add(at(beat), piano(note_hz(name), 2.0, 0.45), pan=0.2)

# Outro: Dmaj9 spread across the keyboard, left to ring.
for i, name in enumerate(["D2", "A2", "F#3", "C#4", "E4", "A4"]):
    keys.add(at(33) + i * int(0.035 * SR), piano(note_hz(name), 3.4, 0.75), pan=-0.4 + i * 0.16)

# ---- effects, on the picture's own beats -----------------------------------
PENTA = ["D5", "E5", "F#5", "A5", "B5", "D6", "E6", "F#6",
         "A6", "B6", "D7", "E7", "F#7", "A7", "B7"]
for i in range(15):  # replaced-identifier underlines: a quiet ascending run
    fx.add(at(12 + i / 8), pluck(note_hz(PENTA[i]), 0.35, 0.2), pan=-0.3 + 0.04 * i, gain=0.35)

for b in (5, 11, 19, 26, 33):  # air into every cut
    fx.add(at(b) - int(0.62 * SR), air(0.7), gain=0.10)
fx.add(at(14), air(0.9), gain=0.08)  # the note pans up

for i, name in enumerate(["F#5", "A5", "D6", "F#6", "A6", "D7"]):  # condition underlines
    fx.add(at(15 + i / 2), pluck(note_hz(name), 0.6), pan=0.15, gain=0.7)

row0 = 19 * BEAT + 0.3
for i in range(10):  # cohort rows arrive: tiny notes down the A7sus4, not clicks
    name = ["A6", "G6", "E6", "D6", "A5", "G5", "E5", "D5", "A4", "G4"][i]
    fx.add(int((row0 + i * BEAT / 8) * SR), pluck(note_hz(name), 0.18, 0.1), pan=-0.1, gain=0.16)

fx.add(at(22), click(0.06), gain=0.55)  # the cursor selects Admission 01
fx.add(at(22), pluck(note_hz("A5"), 0.8), gain=0.4)
for i, name in enumerate(["D6", "A5", "G5", "E5", "D5"]):  # contributors, largest first
    fx.add(at(23 + i / 4), pluck(note_hz(name), 0.5), pan=0.2, gain=0.45)

for i, name in enumerate(["D5", "F#5", "A5", "B5"]):  # evidence tiles
    fx.add(at(27 + i / 2), pluck(note_hz(name), 0.7), gain=0.5)

keys.add(at(30), piano(note_hz("E2"), 2.2, 0.9))  # one low note under the 0.72
keys.add(at(30.5), piano(note_hz("B3"), 1.8, 0.35), pan=0.2)

fx.add(at(35), click(0.06), gain=0.5)  # Register interest, pressed
fx.add(at(35), pluck(note_hz("A6"), 1.6, 0.15), gain=0.35)
fx.add(at(35) + int(0.09 * SR), pluck(note_hz("D7"), 1.8, 0.15), gain=0.25)


# ---- one room for everything -----------------------------------------------
def reverb_ir(seconds: float, seed: int) -> np.ndarray:
    n = int(seconds * SR)
    t = np.arange(n) / SR
    noise = np.random.default_rng(seed).standard_normal(n)
    noise = np.convolve(noise, np.ones(5) / 5, mode="same")  # take the fizz off
    ir = noise * np.exp(-t * 3.2)
    ir[: int(0.012 * SR)] = 0  # pre-delay
    return ir / np.sqrt(np.sum(ir ** 2))


def convolve(x: np.ndarray, h: np.ndarray) -> np.ndarray:
    size = 1 << int(np.ceil(np.log2(len(x) + len(h))))
    return np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(h, size), size)[: len(x)]


buses = [pad, keys, bass, drums, fx]
dry_l = sum(b.l * b.gain for b in buses)
dry_r = sum(b.r * b.gain for b in buses)
send_l = sum(b.l * b.gain * b.send for b in buses)
send_r = sum(b.r * b.gain * b.send for b in buses)
wet_l = convolve(send_l, reverb_ir(1.9, 1)) * 0.35
wet_r = convolve(send_r, reverb_ir(1.9, 2)) * 0.35

mix = np.stack([dry_l + wet_l, dry_r + wet_r], axis=1)
t = np.arange(N) / SR
mix *= np.clip(t / 0.25, 0, 1)[:, None]  # ease in
mix *= np.clip((LENGTH - t) / 1.4, 0, 1)[:, None]  # let the last chord ring out
mix = mix / np.max(np.abs(mix)) * 10 ** (-3 / 20)  # headroom; loudness is set at the mux

out = Path("audio")
out.mkdir(exist_ok=True)
with wave.open(str(out / "mix.wav"), "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes((mix * 32767).astype("<i2").tobytes())

rms = 20 * np.log10(np.sqrt(np.mean(mix ** 2)))
peak = 20 * np.log10(np.max(np.abs(mix)))
print(f"mix.wav: {LENGTH:.3f} s, peak {peak:.1f} dBFS, RMS {rms:.1f} dBFS")
