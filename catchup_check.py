"""Catch-Up game values: second solver, used to confirm catchup.py on the new terms.

Built differently on purpose. catchup.py handles all deficits of a subset at once with shifted
and reversed bitsets, split into win and loss planes. This file computes one (subset, deficit)
state at a time straight from the rule, stores a 2-bit result (0 loss, 1 draw, 2 win for the
player to move), finds the deficit parity by adding up the numbers left, and never uses the
"odd total means no draws" shortcut.

Only deficits with the reachable parity are stored: deficit d of subset S sits at slot d // 2.

Usage:  py -3.11 catchup_check.py 21 22       (n <= 31)
"""
import sys
import time

import numpy as np
from numba import njit, prange


@njit(parallel=True, cache=True)
def fill(n, V):
    bytecount = np.zeros(256, dtype=np.int64)
    for b in range(256):
        t = b
        while t:
            bytecount[b] += t & 1
            t >>= 1
    total = n * (n + 1) // 2
    size = 1 << n
    # nothing left: level is a draw, otherwise the player to move is behind and has lost
    if total % 2 == 0:
        V[0] = 1
    else:
        V[0] = 0
    for k in range(1, n + 1):
        for mask in prange(1, size):
            # number of elements from a byte table; this layer handles subsets of size k
            cnt = bytecount[mask & 255] + bytecount[(mask >> 8) & 255] + \
                bytecount[(mask >> 16) & 255] + bytecount[(mask >> 24) & 255]
            if cnt != k:
                continue
            # sum of the numbers left, by walking the bits
            left_sum = 0
            for i in range(n):
                if (mask >> i) & 1:
                    left_sum += i + 1
            par = (total - left_sum) % 2
            word = 0
            d = par
            while d <= n:
                best = 0
                for i in range(n):
                    if (mask >> i) & 1:
                        x = i + 1
                        child = mask ^ (1 << i)
                        if x < d:
                            nd = d - x                      # still behind: same player again
                            v = (V[child] >> (2 * (nd // 2))) & 3
                        else:
                            nd = x - d                      # caught up: the other player moves
                            v = 2 - ((V[child] >> (2 * (nd // 2))) & 3)
                        if v > best:
                            best = v
                            if best == 2:
                                break
                word |= best << (2 * (d // 2))
                d += 2
            V[mask] = word
    return 0


def value(n):
    if n > 31:
        raise SystemExit("n <= 31 only")
    V = np.zeros(1 << n, dtype=np.uint32)
    fill(n, V)
    return int(V[(1 << n) - 1] & 3) - 1


if __name__ == "__main__":
    for a in sys.argv[1:]:
        t0 = time.time()
        print(f"n={int(a)} value={value(int(a))} seconds={time.time() - t0:.1f}", flush=True)
