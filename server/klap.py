"""Is dit echt de drop? Beoordeelt de klap meteen, en nog eens na 0,3 en 0,6 seconde.

Weegt hoe hard het inslaat af tegen hoe sterk een drop te verwachten viel (brain.py). Geleerd uit 7579 mogelijke klappen, waarvan 1169 echte drops, telkens gemeten op nummers die niet meededen."""
import json
import os

import numpy as np

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "klap.json")) as f:
    W = [(np.array(w), b) for w, b in json.load(f)]
WAIT = (0, 15, 30)  # frames na de klap
SHOW, DROP = 0.28, (0.15, 0.25)  # meteen tonen vanaf hier; terugnemen als het na 0,3 en 0,6 s hieronder zakt


def features(X, k, k0, bref, dur, tension, soft, punch):
    """X: kenmerken tot nu; k0: frame van de klap; k: het moment van beoordelen."""
    ref = np.percentile(X[max(0, k0 - 1500):k0 + 1:3, 0], 90) + 1e-6
    pre = X[max(0, k0 - 150):max(1, k0 - 15)]
    V, S = X[max(0, k - 24):k + 1], X[max(0, k0 - 9):k + 1]
    raw = (np.sort(V[:, 5:9], 0)[-3:].mean(0) - np.median(V[:, 5:9], 0)) @ np.array([1, 0.5, 0.5, 0.25])
    return np.array([np.log(S[:, 0].mean() / (pre[:, 0].mean() + 1e-3) + 0.05), S[:, 0].mean() / ref,
            S[:, 1].mean() / bref, raw,
                     float(punch(V[:, 5:9], V[:, 0].mean() / ref)), S[:, 5].max(),
                     np.log(S[:, 3:5].mean() / (pre[:, 3:5].mean() + 1e-3) + 0.05), min(dur, 30) / 10, tension, soft,
                     X[max(0, k - 9):k + 1, 0].mean() / ref])


def joined(f, hint):
    """De klap zelf (f) naast wat eraan voorafging (hint): de verwachting van het brein, hoe hard het nu gaat, hoeveel harde stukken er al
    waren, of er net een valse klap was en of dit nog de intro is."""
    f, o = f.copy(), np.clip(hint[:7], 0.01, 0.99)
    f[[0, 6]] = np.clip(f[[0, 6]], -3, 3)
    o = np.log(o / (1 - o))
    return np.r_[f, o, hint[7] >= 0.5, min(hint[8], 3) / 2, hint[9], hint[10], o[2] * f[0], o[2] * f[4], o[5] * f[3]]


def chance(stage, hint, *a):
    w, b = W[stage]
    return float(1 / (1 + np.exp(-np.clip(joined(features(*a), hint) @ w + b, -30, 30))))
