"""Testmuziek zonder auteursrechten: techno met break en drop, en een rustige pad."""
import numpy as np

SR = 22050


def techno(bpm=130, seed=0, lead=0.0):
    """64 beats groove, 32 beats break met opbouw, drop, 64 beats groove. Geeft (audio, droptijd)."""
    r = np.random.default_rng(seed)
    b = 60 / bpm
    total = 160
    x = np.zeros(int((total * b + lead + 1) * SR))

    def add(t, s, g):
        i = int((t + lead) * SR)
        x[i:i + len(s)] += g * s[:max(0, len(x) - i)]
    t = np.arange(int(0.25 * SR)) / SR
    kick = np.sin(2 * np.pi * (50 * t + 8 * (1 - np.exp(-t * 30)))) * np.exp(-t * 14)
    t2 = np.arange(int(0.06 * SR)) / SR
    hat = r.standard_normal(len(t2)) * np.exp(-t2 * 70)
    notes = r.choice([220, 261, 330, 392, 440, 523], 640)
    t3 = np.arange(int(0.15 * SR)) / SR
    for k in range(total):
        brk = 64 <= k < 96
        if not brk:
            add(k * b, kick, 0.8)
            add((k + 0.5) * b, hat, 0.2)
        for q in range(4):
            if r.random() < 0.55:
                f = notes[k * 4 + q]
                add((k + q / 4) * b, np.sign(np.sin(2 * np.pi * f * t3)) * np.exp(-t3 * 18), 0.08)
        if 80 <= k < 96:  # snareroffel die sneller en luider wordt
            m = 2 if k < 88 else 4
            for q in range(m):
                add((k + q / m) * b, hat, 0.1 + 0.4 * (k - 80) / 16)
    return (x / np.abs(x).max() * 0.7).astype(np.float32), 96 * b + lead


def ambient(dur=40, seed=1):
    r = np.random.default_rng(seed)
    t = np.arange(int(dur * SR)) / SR
    x = sum(np.sin(2 * np.pi * f * t + r.random() * 6) * (0.6 + 0.4 * np.sin(2 * np.pi * t / d))
            for f, d in [(110, 11), (165, 13), (220, 17), (277, 19), (330, 23)])
    x += 0.02 * r.standard_normal(len(t))
    return (x / np.abs(x).max() * 0.5).astype(np.float32)


def room(x, seed=5, delay=0.0, gain=0.15, noise=0.004):
    """Bootst een gsm-microfoon in een kamer na: galm, ruis, minder bas."""
    r = np.random.default_rng(seed)
    ir = r.standard_normal(int(0.25 * SR)) * np.exp(-np.arange(int(0.25 * SR)) / SR * 22) * 0.12
    ir[0] = 1
    n = len(x) + len(ir)
    y = np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(ir, n), n)[:len(x)]
    lp = np.convolve(y, np.ones(120) / 120, "same")
    y = y - 0.6 * lp
    return (gain * y / np.abs(y).max() + noise * r.standard_normal(len(y))).astype(np.float32)
