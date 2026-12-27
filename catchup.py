"""Catch-Up game values (OEIS A278587), bit-parallel retrograde solver.

Rules (Isaksen, Ismail, Brams, Nealen 2015): the numbers 1..n are on the table. Player 1 takes one
number. From then on the player who is behind (or level) takes numbers one at a time until their
total equals or exceeds the other player's total, and then the turn passes. When no numbers are
left the larger total wins; equal totals are a draw.

State: (S, d) = the set S of numbers left and the deficit d >= 0 of the player to move.
  S empty:       value 0 if d == 0, else -1 (the mover is behind and nothing is left).
  mover takes x: if x < d the mover is still behind by d - x and moves again;
                 if x >= d the turn passes and the other player is behind by x - d.
The deficit never exceeds n, so for each S the values for d = 0..n fit in one machine word.

Storage: one uint32 bitset per subset for "mover wins" (bit d), and one for "mover loses" when the
total n(n+1)/2 is even. When the total is odd there are no draws, so the loss set is the
complement of the win set on the reachable parity and only the win sets are stored.

Usage:  py -3.11 catchup.py 21 22 23        (n <= 31)
"""
import sys
import time

import numpy as np
from numba import njit, prange, uint32, int64


@njit(inline="always")
def rev32(v):
    v = ((v >> uint32(1)) & uint32(0x55555555)) | ((v & uint32(0x55555555)) << uint32(1))
    v = ((v >> uint32(2)) & uint32(0x33333333)) | ((v & uint32(0x33333333)) << uint32(2))
    v = ((v >> uint32(4)) & uint32(0x0F0F0F0F)) | ((v & uint32(0x0F0F0F0F)) << uint32(4))
    v = ((v >> uint32(8)) & uint32(0x00FF00FF)) | ((v & uint32(0x00FF00FF)) << uint32(8))
    return ((v >> uint32(16)) | (v << uint32(16))) & uint32(0xFFFFFFFF)


@njit(inline="always")
def popcount(v):
    v = v - ((v >> 1) & 0x5555555555555555)
    v = (v & 0x3333333333333333) + ((v >> 2) & 0x3333333333333333)
    v = (v + (v >> 4)) & 0x0F0F0F0F0F0F0F0F
    return (v * 0x0101010101010101) >> 56 & 0xFF


@njit(parallel=True, cache=True)
def solve(n, low_bits, low_sorted, low_start, W, L, has_draws):
    """Fill W (and L when has_draws) for every subset of {1..n}. Bit i of a mask is number i+1."""
    full = uint32((int64(1) << (n + 1)) - 1)      # deficits 0..n
    even_bits = uint32(0x55555555) & full          # deficits of even size
    odd_bits = uint32(0xAAAAAAAA) & full
    total = n * (n + 1) // 2
    odd_numbers = int64(0x5555555555555555)        # bit i set when the number i+1 is odd
    high_count = int64(1) << (n - low_bits)
    not_bit0 = ~uint32(1)

    # the empty set: draw at deficit 0, loss for the mover otherwise
    par0 = total & 1                               # parity of the deficit when everything is taken
    valid0 = odd_bits if par0 == 1 else even_bits
    W[0] = uint32(0)
    if has_draws:
        L[0] = valid0 & not_bit0

    for k in range(1, n + 1):
        for h in prange(high_count):
            need = k - popcount(h)
            if need < 0 or need > low_bits:
                continue
            for idx in range(low_start[need], low_start[need + 1]):
                mask = (h << low_bits) | int64(low_sorted[idx])
                # deficit parity = parity of the total already taken
                par = (total - popcount(mask & odd_numbers)) & 1
                valid = odd_bits if par == 1 else even_bits
                child_valid = valid
                w = uint32(0)
                nl = uint32(0)
                m = mask
                while m != 0:
                    bit = m & (-m)
                    m ^= bit
                    x = 0
                    b = bit
                    while b > 1:
                        b >>= 1
                        x += 1
                    x += 1                          # the number taken
                    child = mask ^ bit
                    child_valid = valid if (x & 1) == 0 else (valid ^ full)
                    wc = W[child]
                    if has_draws:
                        lc = L[child]
                    else:
                        lc = (~wc) & child_valid
                    sx = uint32(x)
                    rx = uint32(31 - x)
                    # still behind after taking x: same mover, deficit d - x >= 1
                    w |= (wc & not_bit0) << sx
                    # caught up: the other player moves with deficit x - d, d = 0..x
                    w |= rev32(lc) >> rx
                    if has_draws:
                        nlc = (~lc) & child_valid
                        nl |= (nlc & not_bit0) << sx
                        nl |= rev32((~wc) & child_valid) >> rx
                w &= valid
                W[mask] = w
                if has_draws:
                    L[mask] = (~nl) & valid
    return 0


def run(n, low_bits=None):
    if n > 31:
        raise SystemExit("n <= 31 only (deficits 0..n must fit in 32 bits)")
    if low_bits is None:
        low_bits = max(1, n - 8) if n > 9 else n
    low_bits = min(low_bits, n)
    lows = np.arange(1 << low_bits, dtype=np.int64)
    pc = np.zeros(1 << low_bits, dtype=np.int64)
    for i in range(low_bits):
        pc += (lows >> i) & 1
    order = np.argsort(pc, kind="stable")
    low_sorted = lows[order].astype(np.uint32)
    low_start = np.zeros(low_bits + 2, dtype=np.int64)
    low_start[1:] = np.cumsum(np.bincount(pc, minlength=low_bits + 1))
    has_draws = (n * (n + 1) // 2) % 2 == 0
    W = np.zeros(1 << n, dtype=np.uint32)
    L = np.zeros(1 << n if has_draws else 1, dtype=np.uint32)
    t0 = time.time()
    solve(n, low_bits, low_sorted, low_start, W, L, has_draws)
    secs = time.time() - t0
    fullmask = (1 << n) - 1
    if W[fullmask] & 1:
        value = 1
    elif has_draws and not (L[fullmask] & 1):
        value = 0
    else:
        value = -1
    # first moves that achieve the value: after taking x the opponent is behind by x
    best = []
    for x in range(1, n + 1):
        child = fullmask ^ (1 << (x - 1))
        wc = int(W[child])
        if has_draws:
            lc = int(L[child])
        else:
            lc = ~wc
        opp = 1 if (wc >> x) & 1 else (-1 if (lc >> x) & 1 else 0)
        if -opp == value:
            best.append(x)
    return value, best, secs


if __name__ == "__main__":
    ns = [int(a) for a in sys.argv[1:]] or list(range(3, 21))
    for n in ns:
        value, best, secs = run(n)
        print(f"n={n} value={value} best_first_moves={best} seconds={secs:.1f}", flush=True)
