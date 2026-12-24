"""Small sums that every part of the show needs."""


def clamp(x, low, high):
    """The number x, kept between low and high. For one number this is far quicker than np.clip; use that for arrays.
    """
    return float(min(max(x, low), high))
