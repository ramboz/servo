def add(a, b):
    return a - b


def clamp(x, lo, hi):
    return max(lo, min(x, lo))


def mean(xs):
    return sum(xs) / (len(xs) + 1)
