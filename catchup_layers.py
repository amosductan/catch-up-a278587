"""Catch-Up game values (OEIS A278587) beyond n = 30: layered, low-memory solver.

Same game and same recurrence as catchup.py (see the notes there). What changes is storage:
  - subsets are solved by size, and only two sizes are held at a time (a subset of size k only
    needs subsets of size k - 1);
  - within a size, a subset is addressed by splitting it into high and low bits: a per-size offset
    for the high part plus a table position for the low part;
  - only deficits of the reachable parity are stored (deficit d sits at bit d // 2), in one 32-bit
    word per subset, or 16 + 8 bits in two arrays ("wide" mode, used from n = 34) to save memory;
  - the size being written is a file-backed array, so memory holds one size, not two.

Usage:  py -3.11 catchup_layers.py 31 32 33 [--scratch DIR] [--low-bits 20]
"""
import argparse
import math
import os
import time

import numpy as np
from numba import njit, prange

U = np.uint64
M1 = U(0x5555555555555555)
M2 = U(0x3333333333333333)
M4 = U(0x0F0F0F0F0F0F0F0F)
M8 = U(0x00FF00FF00FF00FF)
M16 = U(0x0000FFFF0000FFFF)
M32 = U(0x00000000FFFFFFFF)
ONE = U(1)


@njit(inline="always")
def spread(w):
    """Bit j of w moves to bit 2j."""
    x = w & M32
    x = (x | (x << U(16))) & M16
    x = (x | (x << U(8))) & M8
    x = (x | (x << U(4))) & M4
    x = (x | (x << U(2))) & M2
    x = (x | (x << U(1))) & M1
    return x


@njit(inline="always")
def squeeze(x):
    """Inverse of spread: bit 2j moves to bit j; odd bits are dropped."""
    x = x & M1
    x = (x | (x >> U(1))) & M2
    x = (x | (x >> U(2))) & M4
    x = (x | (x >> U(4))) & M8
    x = (x | (x >> U(8))) & M16
    x = (x | (x >> U(16))) & M32
    return x


@njit(inline="always")
def rev64(v):
    v = ((v >> U(1)) & M1) | ((v & M1) << U(1))
    v = ((v >> U(2)) & M2) | ((v & M2) << U(2))
    v = ((v >> U(4)) & M4) | ((v & M4) << U(4))
    v = ((v >> U(8)) & M8) | ((v & M8) << U(8))
    v = ((v >> U(16)) & M16) | ((v & M16) << U(16))
    return (v >> U(32)) | (v << U(32))


@njit(cache=True)
def popcount_table(bits):
    out = np.zeros(1 << bits, dtype=np.int64)
    for v in range(1 << bits):
        t = v
        c = 0
        while t:
            c += t & 1
            t >>= 1
        out[v] = c
    return out


@njit(parallel=True, cache=True)
def solve_layer(n, k, low_bits, low_sorted, low_start, low_pos, high_pc, base_prev, base_cur,
                Wp, Lp, Wc, Lc, has_draws, wide, Wph, Lph, Wch, Lch, split):
    total = n * (n + 1) // 2
    full = (ONE << U(n + 1)) - ONE
    lo_mask = (ONE << U(split)) - ONE
    even_bits = M1 & full
    odd_bits = (M1 << ONE) & full
    not_bit0 = ~ONE
    low_mask = (1 << low_bits) - 1
    high_count = 1 << (n - low_bits)
    for h in prange(high_count):
        need = k - high_pc[h]
        if need < 0 or need > low_bits:
            continue
        # how many odd numbers the high part holds (bit i is the number i + 1)
        odd_high = 0
        for i in range(low_bits, n):
            if (h >> (i - low_bits)) & 1 and (i + 1) & 1:
                odd_high += 1
        for idx in range(low_start[need], low_start[need + 1]):
            low = low_sorted[idx]
            me = base_cur[h] + (idx - low_start[need])
            odd_low = 0
            for i in range(low_bits):
                if (low >> i) & 1 and (i + 1) & 1:
                    odd_low += 1
            par = (total - odd_high - odd_low) & 1          # parity of the deficit at this subset
            valid = odd_bits if par == 1 else even_bits
            w = U(0)
            nl = U(0)
            for i in range(n):
                if i < low_bits:
                    if not ((low >> i) & 1):
                        continue
                    child = base_prev[h] + low_pos[low ^ (1 << i)]
                else:
                    hb = 1 << (i - low_bits)
                    if not (h & hb):
                        continue
                    child = base_prev[h ^ hb] + low_pos[low]
                x = i + 1
                cpar = par ^ (x & 1)
                cvalid = odd_bits if cpar == 1 else even_bits
                raw = U(Wp[child])
                if wide:
                    raw |= U(Wph[child]) << U(split)
                wc = spread(raw) << U(cpar)
                if has_draws:
                    raw = U(Lp[child])
                    if wide:
                        raw |= U(Lph[child]) << U(split)
                    lc = spread(raw) << U(cpar)
                else:
                    lc = (~wc) & cvalid
                sx = U(x)
                rx = U(63 - x)
                w |= (wc & not_bit0) << sx                  # still behind, same player moves again
                w |= rev64(lc) >> rx                         # caught up, the other player moves
                if has_draws:
                    nl |= (((~lc) & cvalid) & not_bit0) << sx
                    nl |= rev64((~wc) & cvalid) >> rx
            w &= valid
            out = squeeze(w >> U(par))
            if wide:
                Wc[me] = np.uint16(out & lo_mask)
                Wch[me] = np.uint8(out >> U(split))
            else:
                Wc[me] = np.uint32(out)
            if has_draws:
                out = squeeze(((~nl) & valid) >> U(par))
                if wide:
                    Lc[me] = np.uint16(out & lo_mask)
                    Lch[me] = np.uint8(out >> U(split))
                else:
                    Lc[me] = np.uint32(out)
    return 0


class Layer:
    """One subset size: win words W and loss words L, each a main array plus (in wide mode) a
    byte array for bits 16 and up. Large arrays are file-backed while being written."""

    def __init__(self, size, has_draws, wide, scratch, tag, split=16):
        self.files = []
        self.wide = wide
        self.split = split
        lo = np.uint16 if wide else np.uint32

        def make(count, dtype, name):
            if count * np.dtype(dtype).itemsize > (1 << 30):
                f = os.path.join(scratch, f"{tag}_{name}.bin")
                self.files.append(f)
                return np.memmap(f, dtype=dtype, mode="w+", shape=(count,))
            return np.zeros(count, dtype=dtype)

        self.W = make(size, lo, "W")
        self.Wh = make(size if wide else 1, np.uint8, "Wh")
        self.L = make(size if has_draws else 1, lo, "L")
        self.Lh = make(size if (has_draws and wide) else 1, np.uint8, "Lh")

    def to_memory(self):
        for name in ("W", "Wh", "L", "Lh"):
            arr = getattr(self, name)
            if isinstance(arr, np.memmap):
                arr.flush()
                setattr(self, name, np.array(arr))
                del arr
        self.drop_files()

    def drop_files(self):
        for f in self.files:
            try:
                os.remove(f)
            except OSError:
                pass
        self.files = []

    def word(self, which, i):
        lo, hi = (self.W, self.Wh) if which == "W" else (self.L, self.Lh)
        v = int(lo[i])
        if self.wide:
            v |= int(hi[i]) << self.split
        return v


def run(n, low_bits, scratch, wide=None, split=16):
    low_bits = min(low_bits, n)
    total = n * (n + 1) // 2
    has_draws = total % 2 == 0
    slots = n // 2 + 1
    if wide is None:
        wide = slots > 17              # 16 + 8 bits per word; saves a quarter of the memory
    assert slots <= (split + 8 if wide else 32) and split <= 16
    pc_low = popcount_table(low_bits)
    order = np.argsort(pc_low, kind="stable")
    low_sorted = order.astype(np.int64)
    low_start = np.zeros(low_bits + 2, dtype=np.int64)
    low_start[1:] = np.cumsum(np.bincount(pc_low, minlength=low_bits + 1))
    low_pos = np.zeros(1 << low_bits, dtype=np.int64)       # position among low parts of the same size
    low_pos[low_sorted] = np.arange(1 << low_bits) - low_start[pc_low[low_sorted]]
    high_pc = popcount_table(n - low_bits)

    def bases(k):
        need = k - high_pc
        cnt = np.array([math.comb(low_bits, int(m)) if 0 <= m <= low_bits else 0 for m in need], dtype=np.int64)
        base = np.zeros(len(cnt), dtype=np.int64)
        base[1:] = np.cumsum(cnt)[:-1]
        assert int(cnt.sum()) == math.comb(n, k)
        return base

    par0 = total & 1
    prev = Layer(1, has_draws, wide, scratch, f"catchup_n{n}_k0", split)
    if has_draws:
        # nothing left: deficits 2, 4, ... are losses for the mover; deficit 0 is a draw
        loss_bits = sum(1 << (d // 2) for d in range(par0, n + 1, 2) if d > 0)
        prev.L[0] = loss_bits & (((1 << split) - 1) if wide else 0xFFFFFFFF)
        if wide:
            prev.Lh[0] = loss_bits >> split
    base_prev = bases(0)
    t0 = time.time()
    for k in range(1, n + 1):
        size = math.comb(n, k)
        base_cur = bases(k)
        cur = Layer(size, has_draws, wide, scratch, f"catchup_n{n}_k{k}", split)
        solve_layer(n, k, low_bits, low_sorted, low_start, low_pos, high_pc, base_prev, base_cur,
                    prev.W, prev.L, cur.W, cur.L, has_draws, wide, prev.Wh, prev.Lh, cur.Wh, cur.Lh, split)
        if k < n:
            del prev
            cur.to_memory()            # random reads next round; drop the files
            prev = cur
            base_prev = base_cur
        print(f"  n={n} size {k}/{n} done, {size:,} subsets, {time.time() - t0:.0f}s", flush=True)

    # the full set, level (deficit 0, even parity, bit 0)
    w_full = cur.word("W", 0)
    l_full = cur.word("L", 0) if has_draws else (~w_full)
    value = 1 if w_full & 1 else (-1 if l_full & 1 else 0)
    # first moves: after taking x the opponent holds the size n-1 subset and is behind by x
    best = []
    full_low = (1 << low_bits) - 1
    full_high = (1 << (n - low_bits)) - 1
    for x in range(1, n + 1):
        i = x - 1
        if i < low_bits:
            child = int(base_prev[full_high] + low_pos[full_low ^ (1 << i)])
        else:
            child = int(base_prev[full_high ^ (1 << (i - low_bits))] + low_pos[full_low])
        bit = x // 2                   # deficit x has the parity of the total taken, which is x
        opp_wins = (prev.word("W", child) >> bit) & 1
        opp_loses = ((prev.word("L", child) >> bit) & 1) if has_draws else (1 - opp_wins)
        opp = 1 if opp_wins else (-1 if opp_loses else 0)
        if -opp == value:
            best.append(x)
    cur.drop_files()
    prev.drop_files()
    return value, best, time.time() - t0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("n", type=int, nargs="+")
    ap.add_argument("--low-bits", type=int, default=20)
    ap.add_argument("--scratch", default=".")
    ap.add_argument("--split", type=int, default=16, help="testing: where wide mode cuts the word")
    ap.add_argument("--wide", action="store_true", help="force the 16+8 bit storage (default: only when needed)")
    a = ap.parse_args()
    os.makedirs(a.scratch, exist_ok=True)
    for n in a.n:
        value, best, secs = run(n, a.low_bits, a.scratch, True if a.wide else None, a.split)
        print(f"n={n} value={value} best_first_moves={best} seconds={secs:.1f}", flush=True)
