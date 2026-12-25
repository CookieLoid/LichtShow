"""Keeps the memory of the server small. Python on Linux likes to hold on to memory it no longer uses: every thread gets
a heap of its own, and what is freed in there does not go back to the system by itself."""
import array
import ctypes

try:
    LIBC = ctypes.CDLL(None)
    LIBC.mallopt, LIBC.malloc_trim  # only the C library of Linux has these
except (AttributeError, OSError, TypeError):
    LIBC = None
MMAP, ARENAS = -3, -8  # M_MMAP_THRESHOLD and M_ARENA_MAX in malloc.h


def lean():
    """Call this once, before there are threads: at most two heaps, and large blocks go straight back when freed."""
    if LIBC:
        LIBC.mallopt(ARENAS, 2)
        LIBC.mallopt(MMAP, 1 << 20)


def trim():
    """Gives back what is free now."""
    if LIBC:
        LIBC.malloc_trim(0)


def pack(a):
    """Stores the long lists of an analysis as plain numbers: a quarter of the memory, and the same values come out."""
    out = dict(a)
    for k, v in a.items():
        if isinstance(v, list) and len(v) > 50:
            kinds = {type(x) for x in v}
            if kinds == {float}:
                out[k] = array.array("d", v)
            elif kinds == {int} and min(v) >= -128 and max(v) < 128:
                out[k] = array.array("b", v)
    return out
