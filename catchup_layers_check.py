"""Catch-Up game values beyond n = 30: second low-memory solver, to confirm catchup_layers.py.

Built differently on purpose, like catchup_check.py:
  - one (subset, deficit) state at a time straight from the rule, no shifted or reversed bitsets;
  - subsets of one size are numbered by their rank in the combinatorial number system
    (rank = sum of C(position of i-th smallest element, i)), and walked in that order with
    Gosper's next-subset step; catchup_layers.py uses a high/low table split instead;
  - the deficit parity comes from adding up the numbers left.

Stored per subset, for the deficits of reachable parity (deficit d at slot d // 2):
  even total: 2 bits per slot (0 loss, 1 draw, 2 win for the player to move), in a 64-bit word;
  odd total:  1 bit per slot (1 win, 0 loss), in a 32-bit word. With an odd total the final
              totals differ, so no position is a draw and one bit is enough.

Usage:  py -3.11 catchup_layers_check.py 31 32 33 [--scratch DIR]
"""
import argparse
import math
import os
import time

import numpy as np
from numba import njit, prange


@njit(cache=True)
def unrank(r, k, C):
    """The subset of size k with the given rank, as a bit mask."""
    mask = 0
    for i in range(k, 0, -1):
        p = i - 1
        while C[p + 1, i] <= r:
            p += 1
        mask |= 1 << p
        r -= C[p, i]
    return mask


@njit(parallel=True, cache=True)
def fill_layer(n, k, C, prev, cur, bw, chunks, wide, prev_hi, cur_hi, split):
    total = n * (n + 1) // 2
    top = 2 if bw == 2 else 1
    slot_mask = (1 << bw) - 1
    size = C[n, k]
    per = size // chunks + 1
    for ch in prange(chunks):
        r0 = ch * per
        if r0 >= size:
            continue
        r1 = min(size, r0 + per)
        pos = np.zeros(k, dtype=np.int64)
        child_rank = np.zeros(k, dtype=np.int64)
        mask = unrank(r0, k, C)
        for r in range(r0, r1):
            # elements, smallest first, and the sum of the numbers left
            cnt = 0
            left_sum = 0
            for i in range(n):
                if (mask >> i) & 1:
                    pos[cnt] = i
                    cnt += 1
                    left_sum += i + 1
            # rank of each child (this subset without its j-th smallest element)
            below = 0
            for j in range(k):
                child_rank[j] = below
                below += C[pos[j], j + 1]
            above = 0
            for j in range(k - 1, -1, -1):
                child_rank[j] += above
                above += C[pos[j], j]
            par = (total - left_sum) % 2
            word = 0
            d = par
            while d <= n:
                best = 0
                for j in range(k):
                    x = pos[j] + 1
                    cw = np.int64(prev[child_rank[j]])
                    if wide:
                        cw |= np.int64(prev_hi[child_rank[j]]) << split
                    if x < d:
                        nd = d - x                                   # still behind: same player again
                        v = (cw >> (bw * (nd // 2))) & slot_mask
                    else:
                        nd = x - d                                   # caught up: the other player moves
                        v = top - ((cw >> (bw * (nd // 2))) & slot_mask)
                    if v > best:
                        best = v
                        if best == top:
                            break
                word |= best << (bw * (d // 2))
                d += 2
            if wide:
                cur[r] = word & ((1 << split) - 1)
                cur_hi[r] = word >> split
            else:
                cur[r] = word
            # Gosper: next larger mask with the same number of bits
            if r + 1 < r1:
                c = mask & (-mask)
                rr = mask + c
                mask = (((rr ^ mask) >> 2) // c) | rr
    return 0


def make(count, dtype, scratch, name):
    if count * np.dtype(dtype).itemsize > (1 << 30):
        path = os.path.join(scratch, name)
        return np.memmap(path, dtype=dtype, mode="w+", shape=(count,)), path
    return np.zeros(count, dtype=dtype), None


def value(n, scratch, chunks=4096, wide=None, split=16):
    total = n * (n + 1) // 2
    bw = 2 if total % 2 == 0 else 1
    slots = n // 2 + 1
    if wide is None:
        wide = bw == 1 and slots > 17      # 16 + 8 bits in two arrays, to save memory
    if wide:
        dtype = np.uint16
        assert slots * bw <= split + 8 and split <= 16, "does not fit 16 + 8 bits"
    else:
        dtype = np.uint64 if bw == 2 else np.uint32
        assert slots * bw <= (64 if bw == 2 else 32), "does not fit the word"
    C = np.zeros((n + 2, n + 2), dtype=np.int64)
    for a in range(n + 2):
        for b in range(min(a, n + 1) + 1):
            C[a, b] = math.comb(a, b)
    prev = np.zeros(1, dtype=dtype)
    prev_hi = np.zeros(1, dtype=np.uint8)
    if bw == 2:
        prev[0] = 1          # nothing left and level: draw (slot 0); every other deficit is a loss
    t0 = time.time()
    for k in range(1, n + 1):
        size = math.comb(n, k)
        cur, path = make(size, dtype, scratch, f"catchup_check_n{n}_k{k}.bin")
        cur_hi, path_hi = make(size if wide else 1, np.uint8, scratch, f"catchup_check_n{n}_k{k}_hi.bin")
        if k == n:
            # prev is the size n-1 layer: the subset missing x has rank n - x there
            after_first = [int(prev[r]) | ((int(prev_hi[r]) << split) if wide else 0) for r in range(n)]
        fill_layer(n, k, C, prev, cur, bw, min(chunks, size), wide, prev_hi, cur_hi, split)
        del prev, prev_hi
        # bring file-backed arrays into memory for random reads; the mapping must be released
        # before Windows lets the file go
        if path is not None:
            cur.flush()
            prev = np.array(cur)
        else:
            prev = cur
        if path_hi is not None:
            cur_hi.flush()
            prev_hi = np.array(cur_hi)
        else:
            prev_hi = cur_hi
        del cur, cur_hi
        for f in (path, path_hi):
            if f is not None:
                os.remove(f)
        print(f"  n={n} size {k}/{n} done, {size:,} subsets, {time.time() - t0:.0f}s", flush=True)
    top = 2 if bw == 2 else 1
    v = int(prev[0]) & ((1 << bw) - 1)
    # first moves: player 1 takes x, player 2 then holds everything but x and is behind by x
    best = []
    for x in range(1, n + 1):
        opp = (after_first[n - x] >> (bw * (x // 2))) & ((1 << bw) - 1)
        if top - opp == v:
            best.append(x)
    result = v - 1 if bw == 2 else (1 if v else -1)
    return result, best


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("n", type=int, nargs="+")
    ap.add_argument("--scratch", default=".")
    ap.add_argument("--wide", action="store_true", help="force 16 + 8 bit storage")
    ap.add_argument("--split", type=int, default=16, help="testing: where wide mode cuts the word")
    a = ap.parse_args()
    os.makedirs(a.scratch, exist_ok=True)
    for n in a.n:
        t = time.time()
        val, moves = value(n, a.scratch, wide=True if a.wide else None, split=a.split)
        print(f"n={n} value={val} best_first_moves={moves} seconds={time.time() - t:.1f}", flush=True)
