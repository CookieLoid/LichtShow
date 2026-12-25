"""Is this really the drop? Judges the hit right away, and again after 0.3 and 0.6 seconds.

Weighs how hard it lands against how strongly a drop was to be expected (brain.py). Learned from 7579 possible hits,
of which 1169 real drops, each measured on songs that did not take part."""
import json
import os

import numpy as np

from maths import percentile

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "klap.json")) as f:
    W = [(np.array(w), b) for w, b in json.load(f)]
WAIT = (0, 15, 30)  # frames after the hit
# show right away from this value on; take back if after 0.3 and 0.6 s it drops below this
SHOW, DROP = 0.28, (0.15, 0.25)


def features(X, k, k0, bref, dur, tension, soft, punch):
    """X: features up to now; k0: frame of the hit; k: the moment of judging."""
    ref = percentile(X[max(0, k0 - 1500):k0 + 1:3, 0], 90) + 1e-6
    pre = X[max(0, k0 - 150):max(1, k0 - 15)]
    V, S = X[max(0, k - 24):k + 1], X[max(0, k0 - 9):k + 1]
    raw = (np.sort(V[:, 5:9], 0)[-3:].mean(0) - np.median(V[:, 5:9], 0)) @ np.array([1, 0.5, 0.5, 0.25])
    return np.array([np.log(S[:, 0].mean() / (pre[:, 0].mean() + 1e-3) + 0.05), S[:, 0].mean() / ref,
            S[:, 1].mean() / bref, raw,
                     float(punch(V[:, 5:9], V[:, 0].mean() / ref)), S[:, 5].max(),
                     np.log(S[:, 3:5].mean() / (pre[:, 3:5].mean() + 1e-3) + 0.05), min(dur, 30) / 10, tension, soft,
                     X[max(0, k - 9):k + 1, 0].mean() / ref])


def joined(f, hint):
    """The hit itself (f) next to what came before it (hint): the expectation of the brain, how hard it is going now,
    how many hard parts there already were, whether there was just a false hit and whether this is still the
    intro."""
    f, o = f.copy(), np.clip(hint[:7], 0.01, 0.99)
    f[[0, 6]] = np.clip(f[[0, 6]], -3, 3)
    o = np.log(o / (1 - o))
    return np.r_[f, o, hint[7] >= 0.5, min(hint[8], 3) / 2, hint[9], hint[10], o[2] * f[0], o[2] * f[4], o[5] * f[3]]


def chance(stage, hint, *a):
    w, b = W[stage]
    return float(1 / (1 + np.exp(-np.clip(joined(features(*a), hint) @ w + b, -30, 30))))
