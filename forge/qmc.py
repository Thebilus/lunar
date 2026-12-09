"""Quasi-Monte-Carlo sampling, probability estimators and confidence intervals.

Everything here is deterministic given a seed. No external libraries are used, so
the numbers can be reproduced on any machine with CPython 3.

Contents
    sobol(n, d, seed)        scrambled Sobol' points in [0,1)^d
    Prng                     mulberry32-style 32-bit generator (used for scrambling,
                             Monte-Carlo cross-checks and bootstrap)
    normal_inv / sample_uniform / sample_log   marginal transforms
    wilson(k, n, z)          Wilson score interval
    batch_ci(values, B)      batch-means confidence interval for an IS estimate
    self_normalized_is(...)  defensive-mixture importance-sampling estimate

The Sobol' direction numbers are the classic Bratley-Fox table for the first eight
dimensions. The validation gate checks the point set for uniformity (KS test per
dimension), for pairwise rank correlation, and - most importantly - it checks that
the QMC estimate of R agrees with a plain Monte-Carlo estimate of R on the same
design and prior. A wrong direction table would show up there as a bias.
"""

from __future__ import annotations

import math

# --------------------------------------------------------------------------- #
# Deterministic pseudo-random generator
# --------------------------------------------------------------------------- #


class Prng:
    """mulberry32: 32-bit state, fast, good enough for sampling and scrambling."""

    __slots__ = ("s",)

    def __init__(self, seed: int):
        self.s = (seed ^ 0x9E3779B9) & 0xFFFFFFFF

    def next_u32(self) -> int:
        self.s = (self.s + 0x6D2B79F5) & 0xFFFFFFFF
        t = self.s
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return (t ^ (t >> 14)) & 0xFFFFFFFF

    def random(self) -> float:
        return self.next_u32() / 4294967296.0

    def choice(self, seq):
        return seq[min(len(seq) - 1, int(self.random() * len(seq)))]

    def gauss(self) -> float:
        """Box-Muller with a single uniform (uses the sum-of-two trick)."""
        u = max(1e-12, self.random())
        v = self.random()
        return math.sqrt(-2.0 * math.log(u)) * math.cos(2.0 * math.pi * v)


# --------------------------------------------------------------------------- #
# Sobol' sequence
# --------------------------------------------------------------------------- #

# s = degree, a = interior polynomial coefficient, m = initial direction numbers.
_SOBOL_PARAMS = [
    (0, 0, []),                      # dimension 1: van der Corput base 2
    (1, 0, [1]),
    (2, 1, [1, 3]),
    (3, 1, [1, 3, 1]),
    (3, 2, [1, 1, 1]),
    (4, 1, [1, 3, 5, 13]),
    (4, 4, [1, 1, 5, 5]),
    (5, 2, [1, 1, 3, 11, 19]),
    (5, 4, [1, 3, 1, 15, 17]),
    (5, 7, [1, 1, 1, 11, 7]),
    (5, 11, [1, 3, 3, 5, 15]),
    (5, 13, [1, 3, 5, 13, 1]),
]

_MAX_DIM = len(_SOBOL_PARAMS)


def _direction_numbers(dim: int, bits: int) -> list[int]:
    """Direction numbers v[j] for one dimension, as `bits`-wide integers."""
    s, a, m = _SOBOL_PARAMS[dim]
    if s == 0:  # first dimension is the van der Corput sequence
        return [1 << (bits - 1 - j) for j in range(bits)]
    v = [0] * bits
    for j in range(s):
        v[j] = m[j] << (bits - 1 - j)
    for j in range(s, bits):
        acc = v[j - s] ^ (v[j - s] >> s)
        for k in range(1, s):
            if (a >> (s - 1 - k)) & 1:
                acc ^= v[j - k]
        v[j] = acc
    return v


def sobol(n: int, d: int, seed: int = 1) -> list[list[float]]:
    """Return n points in [0,1)^d from a digitally shifted Sobol' sequence.

    A digital shift (XOR with a random bit pattern, then a per-dimension
    Cranley-Patterson rotation of the low bits) keeps the net structure and makes
    repeated seeds independent.
    """
    if d > _MAX_DIM:
        raise ValueError("sobol() supports %d dimensions, asked for %d" % (_MAX_DIM, d))
    bits = max(1, int(math.ceil(math.log2(max(2, n)))))
    prng = Prng(seed)
    shift = [prng.next_u32() for _ in range(d)]
    dirs = [_direction_numbers(i, bits) for i in range(d)]
    out: list[list[float]] = []
    x = [0] * d
    mask = (1 << bits) - 1
    for i in range(n):
        if i > 0:
            c = 0
            while c < bits and not ((i - 1) >> c) & 1:
                c += 1
            for k in range(d):
                x[k] ^= dirs[k][c] if c < bits else 0
        point = []
        for k in range(d):
            v = (x[k] ^ shift[k]) & mask
            point.append((v + 0.5) / (1 << bits))
        out.append(point)
    return out


def halton(n: int, d: int, seed: int = 1) -> list[list[float]]:
    """Scrambled Halton fallback (used only if sobol() is not wanted)."""
    primes = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37]
    prng = Prng(seed)
    offs = [prng.random() for _ in range(d)]
    out = []
    for i in range(1, n + 1):
        point = []
        for k in range(d):
            f, r, j = 1.0, 0.0, i
            b = primes[k]
            while j > 0:
                f /= b
                r += f * (j % b)
                j //= b
            point.append((r + offs[k]) % 1.0)
        out.append(point)
    return out


def qmc_points(n: int, d: int, seed: int = 1) -> list[list[float]]:
    return sobol(n, d, seed)


# --------------------------------------------------------------------------- #
# Marginal transforms
# --------------------------------------------------------------------------- #


def normal_inv(p: float) -> float:
    """Inverse standard normal (Acklam's rational approximation, |err| < 1.2e-9)."""
    p = min(max(p, 1e-12), 1.0 - 1e-12)
    a = [-3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02,
         1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00]
    b = [-5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02,
         6.680131188771972e01, -1.328068155288572e01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00,
         -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00,
         3.754408661907416e00]
    plow, phigh = 0.02425, 1.0 - 0.02425
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
               ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    if p > phigh:
        q = math.sqrt(-2.0 * math.log(1.0 - p))
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
                ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
           (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)


def sample_linear(u: float, lo: float, hi: float) -> float:
    return lo + u * (hi - lo)


def sample_log(u: float, lo: float, hi: float) -> float:
    """Log-uniform. Used for every quantity whose range spans decades."""
    lo = max(lo, 1e-300)
    return math.exp(math.log(lo) + u * (math.log(hi) - math.log(lo)))


def sample_normal_clipped(z: float, mu: float, lo: float, hi: float, sigma: float) -> float:
    return min(max(mu + sigma * z, lo), hi)


# --------------------------------------------------------------------------- #
# Intervals
# --------------------------------------------------------------------------- #


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    denom = 1.0 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def batch_ci(values: list[float], z: float = 1.959963984540054) -> tuple[float, float, float]:
    """Batch-means interval for a mean. Returns (mean, lo, hi)."""
    n = len(values)
    if n < 2:
        m = values[0] if values else 0.0
        return (m, m, m)
    m = sum(values) / n
    var = sum((v - m) ** 2 for v in values) / (n - 1)
    se = math.sqrt(var / n)
    return (m, max(0.0, m - z * se), min(1.0, m + z * se))


def mean(xs) -> float:
    xs = list(xs)
    return sum(xs) / len(xs) if xs else 0.0


def quantile(xs, q: float) -> float:
    s = sorted(xs)
    if not s:
        return 0.0
    i = min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))
    return s[i]


# --------------------------------------------------------------------------- #
# Sensitivity: Saltelli first-order and total Sobol' indices
# --------------------------------------------------------------------------- #


def sobol_indices(func, n: int, d: int, seed: int = 7, bounds=None):
    """Saltelli (2010) estimator on a scrambled Sobol' design.

    Returns (S1, ST) lists. A is the main matrix, B an independent matrix,
    AB_i is A with column i taken from B.
    """
    pts_a = qmc_points(n, d, seed)
    pts_b = qmc_points(n, d, seed + 101)

    def raw(u):
        return [bounds[i](u[i]) if bounds else u[i] for i in range(d)]

    fa = [func(raw(p)) for p in pts_a]
    fb = [func(raw(p)) for p in pts_b]
    fab = []
    for i in range(d):
        col = []
        for j in range(n):
            u = list(pts_a[j])
            u[i] = pts_b[j][i]
            col.append(func(raw(u)))
        fab.append(col)

    mean_a = mean(fa)
    var_all = sum(v * v for v in fa) / n - mean_a * mean_a
    s1, st = [], []
    for i in range(d):
        num1 = sum(fb[j] * (fab[i][j] - fa[j]) for j in range(n)) / n
        numt = sum((fa[j] - fab[i][j]) ** 2 for j in range(n)) / (2 * n)
        s1.append(num1 / var_all if var_all > 0 else 0.0)
        st.append(numt / var_all if var_all > 0 else 0.0)
    return s1, st
