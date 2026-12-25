"""Small sums that every part of the show needs."""
import numpy as np


def clamp(x, low, high):
    """The number x, kept between low and high. For one number this is far quicker than np.clip; use that for arrays.
    """
    return float(min(max(x, low), high))


def quantile(a, q, axis=None):
    """Exactly what np.quantile gives, to the last bit, but several times quicker for the short lists the show keeps
    asking about."""
    a = np.asarray(a)
    n = a.size if axis is None else a.shape[axis]
    if a.dtype.kind != "f" or not n:
        return np.quantile(a, q, axis=axis)
    many = np.ndim(q) > 0
    at = [(n - 1) * float(p) for p in (q if many else [q])]
    low = [min(int(p), n - 1) for p in at]
    a = a.ravel() if axis is None else np.moveaxis(a, axis, 0)
    s = np.partition(a, sorted({n - 1, *low, *(min(i + 1, n - 1) for i in low)}), axis=0)
    if np.isnan(s[-1]).any():
        return np.quantile(a, q, axis=0)
    out = []
    for p, i in zip(at, low):
        x, y = s[i], s[min(i + 1, n - 1)]
        t = np.float64(p - i) if many else p - i
        d = y - x
        out.append(y - d * (1 - t) if t >= 0.5 else x + d * t)
    return np.array(out) if many else out[0]


def percentile(a, q, axis=None):
    return quantile(a, [p / 100 for p in q] if np.ndim(q) else q / 100, axis)
