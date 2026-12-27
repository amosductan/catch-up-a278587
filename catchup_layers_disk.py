"""Catch-Up game values (OEIS A278587): disk-backed solver, written for n = 39.

Same game as the other solvers in this folder (see README.md). Written as a new file so that
catchup_layers.py and catchup_layers_check.py stay exactly as they were when they produced
n = 31..38. Written without reading codex-check/solver.py or codex-check/NOTE.md.

What is different from catchup_layers.py:
  - nothing bigger than one "group" is ever in memory. The top G numbers (n-G+1 .. n) name a
    group; a group holds every subset of one size that has exactly those top numbers. Each group
    of each size is its own file. A group of size k is computed from at most G + 1 groups of
    size k - 1: the same top numbers with one lower number removed, and each way of removing one
    top number (those have the same lower numbers, so they line up entry for entry);
  - groups of the smaller size are deleted as soon as every group that reads them is written, so
    the disk holds about one subset size at a time, not two;
  - the arithmetic is done on slots, not deficits: slot j of a subset is deficit 2j + p, where p
    is the parity every reachable deficit of that subset has. Taking x while still behind moves
    a child's slots up by a fixed amount; catching up mirrors them. No spreading of bits;
  - one code path for every n: win and loss words (20 bits each) are always both stored, 5 bytes
    per subset before compression, also when the total is odd and draws cannot happen;
  - a run can be stopped and resumed (--resume): every file is written whole or not at all, and
    every file carries a checksum that is verified each time it is read.

Rules, as in the 2015 paper: player 1 takes one number; then whoever is behind or level takes
numbers one at a time until their total equals or exceeds the other's; highest total wins.
State: (numbers left, how far behind the player to move is). Empty set: behind = loss, level = draw.
Taking x when behind by d: if x < d the same player moves again, behind by d - x; otherwise the
other player moves, behind by x - d.

Usage:  py -3.11 catchup_layers_disk.py 39 --scratch D:\\tmp --top-bits 14 --low-bits 13 --workers 6
Needs numpy and numba; --compress zstd needs the zstandard package, lz4 needs lz4.
"""
import argparse
import hashlib
import json
import math
import os
import struct
import sys
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor, FIRST_COMPLETED, wait

import numpy as np
from numba import njit

MAGIC = b"CUD1"
HEADER = struct.Struct("<4sIIQQBQQII")   # magic, n, k, group, count, codec, len A, len B, crc A, crc B
CODECS = {"none": 0, "zlib": 1, "lz4": 2, "zstd": 3}
SLOT_BITS = 20
SLOT_MASK = (1 << SLOT_BITS) - 1


def compressor(name):
    """Returns (pack, unpack) for a codec name. Both take and return bytes-like objects."""
    if name == "none":
        return (lambda b: b), (lambda b: b)
    if name == "zlib":
        return (lambda b: zlib.compress(b, 1)), zlib.decompress
    if name == "lz4":
        import lz4.frame
        return lz4.frame.compress, lz4.frame.decompress
    if name == "zstd":
        import zstandard
        local = threading.local()

        def pack(b):
            if not hasattr(local, "c"):
                local.c = zstandard.ZstdCompressor(level=1)
            return local.c.compress(b)

        def unpack(b):
            if not hasattr(local, "d"):
                local.d = zstandard.ZstdDecompressor()
            return local.d.decompress(b)
        return pack, unpack
    raise ValueError(name)


@njit(inline="always")
def rev20(v, REV):
    """Slot j moves to slot 19 - j (REV reverses 10 bits)."""
    return (REV[v & 1023] << 10) | REV[(v >> 10) & 1023]


@njit(inline="always")
def child_step(a, b, x, p, full0, full1, REV):
    """What one child contributes to its parent.

    a, b: the child's stored words. x: the number taken to reach it. p: the parent's parity.
    Returns (slots where taking x wins for the mover, slots where taking x does not lose)."""
    wc = a & 0xFFFFF                         # child: slots where its mover wins
    lc = (a >> 20) | (b << 12)               # child: slots where its mover loses
    c = p ^ (x & 1)                          # child's parity
    cfull = full1 if c else full0
    not_wc = (~wc) & cfull
    not_lc = (~lc) & cfull
    # Still behind (x < d): child deficit d - x, the same player is the mover there.
    # Parent slot = child slot + up. Child deficit 0 is not "still behind", so drop its slot.
    up = (x + c - p) >> 1
    if c == 0:
        w = (wc & ~1) << up
        nl = (not_lc & ~1) << up
    else:
        w = wc << up
        nl = not_lc << up
    # Caught up (x >= d): child deficit x - d, the other player is the mover there.
    # Parent slot = top - child slot, so the mover wins where the child's mover loses.
    top = (x - p - c) >> 1
    w |= rev20(lc, REV) >> (19 - top)
    nl |= rev20(not_wc, REV) >> (19 - top)
    return w, nl


@njit(nogil=True, cache=True)
def solve_group(n, m, LB, t, odd_top, top_x, TA, TB, SA, SB, OFFc, OFFp,
                low_sorted, low_start, low_pos, odd_low_tab, REV, CTZ, outA, outB):
    """Fill one group: every subset of size t of the lower m numbers, top numbers fixed.

    TA/TB[q]: the group with top number top_x[q] removed (same lower numbers, same index).
    SA/SB:    the group with the same top numbers and lower subsets of size t - 1.
    Index of a lower subset: OFF[mid part] + position of its low part among low parts of that size."""
    total = n * (n + 1) // 2
    full0 = (1 << (n // 2 + 1)) - 1          # slots that exist when the parity is 0: deficits 0, 2, ..
    full1 = (1 << ((n + 1) // 2)) - 1        # parity 1: deficits 1, 3, ..
    midbits = m - LB
    ntop = top_x.shape[0]
    mid_x = np.zeros(midbits + 1, dtype=np.int64)
    mid_base = np.zeros(midbits + 1, dtype=np.int64)
    done = 0
    for mid in range(1 << midbits):
        pc = 0
        odd_mid = 0
        nm = 0
        for i in range(midbits):
            if (mid >> i) & 1:
                pc += 1
                x = LB + i + 1
                odd_mid += x & 1
                mid_x[nm] = x
                mid_base[nm] = OFFp[mid ^ (1 << i)]
                nm += 1
        need = t - pc
        if need < 0 or need > LB:
            continue
        base_me = OFFc[mid]
        base_same = OFFp[mid]
        first = low_start[need]
        for idx in range(low_start[need + 1] - first):
            low = low_sorted[first + idx]
            me = base_me + idx
            p = (total - odd_top - odd_mid - odd_low_tab[low]) & 1
            w = 0
            nl = 0
            v = low
            while v:                                     # remove a number from the low part
                bit = v & (-v)
                v ^= bit
                x = CTZ[bit % 37] + 1
                ch = base_same + low_pos[low ^ bit]
                cw, cn = child_step(np.int64(SA[ch]), np.int64(SB[ch]), x, p, full0, full1, REV)
                w |= cw
                nl |= cn
            for q in range(nm):                          # remove a number from the mid part
                ch = mid_base[q] + idx
                cw, cn = child_step(np.int64(SA[ch]), np.int64(SB[ch]), mid_x[q], p, full0, full1, REV)
                w |= cw
                nl |= cn
            for q in range(ntop):                        # remove a top number
                cw, cn = child_step(np.int64(TA[q, me]), np.int64(TB[q, me]), top_x[q], p, full0, full1, REV)
                w |= cw
                nl |= cn
            full = full1 if p else full0
            win = w & full
            loss = (~nl) & full
            outA[me] = np.uint32(win | ((loss & 0xFFF) << 20))
            outB[me] = np.uint8(loss >> 12)
            done += 1
    return done


class Solver:
    def __init__(self, n, scratch, top_bits, low_bits, workers, codec, resume, log=print):
        assert 1 <= n <= 39, "20 slots per word cover n up to 39"
        self.n = n
        self.G = max(0, min(top_bits, n - 1))
        self.m = n - self.G
        self.LB = max(1, min(low_bits, self.m))
        self.midbits = self.m - self.LB
        assert self.LB <= 24 and self.midbits <= 26, "pick --top-bits and --low-bits so the tables stay small"
        self.workers = workers
        self.codec = codec
        self.pack, self.unpack = compressor(codec)
        self.log = log
        self.dir = os.path.join(scratch, f"catchup_disk_n{n}")
        self.lock = threading.Lock()
        self.live_bytes = 0
        self.peak_bytes = 0
        self.raw_bytes = 0
        self.packed_bytes = 0
        self._tables()
        self._open(resume)

    # ---- tables -------------------------------------------------------------------------------
    def _tables(self):
        LB, m, mb = self.LB, self.m, self.midbits
        lows = np.arange(1 << LB, dtype=np.int64)
        pc_low = np.zeros(1 << LB, dtype=np.int64)
        odd_low = np.zeros(1 << LB, dtype=np.int64)
        for i in range(LB):
            bit = (lows >> i) & 1
            pc_low += bit
            if (i + 1) & 1:
                odd_low += bit
        self.low_sorted = np.argsort(pc_low, kind="stable").astype(np.int64)
        self.low_start = np.zeros(LB + 2, dtype=np.int64)
        self.low_start[1:] = np.cumsum(np.bincount(pc_low, minlength=LB + 1))
        self.low_pos = np.zeros(1 << LB, dtype=np.int64)
        self.low_pos[self.low_sorted] = np.arange(1 << LB) - self.low_start[pc_low[self.low_sorted]]
        self.odd_low = odd_low
        mids = np.arange(1 << mb, dtype=np.int64)
        pc_mid = np.zeros(1 << mb, dtype=np.int64)
        for i in range(mb):
            pc_mid += (mids >> i) & 1
        comb = np.array([math.comb(LB, j) for j in range(LB + 1)], dtype=np.int64)
        # OFF[t][mid]: where the block for this mid part starts, in a group of lower subsets of size t.
        # Row m + 1 is all zeros and stands in for "no such group" (t - 1 = -1).
        self.OFF = np.zeros((m + 2, 1 << mb), dtype=np.int64)
        for t in range(m + 1):
            need = t - pc_mid
            cnt = np.where((need >= 0) & (need <= LB), comb[np.clip(need, 0, LB)], 0)
            self.OFF[t, 1:] = np.cumsum(cnt)[:-1]
            assert int(cnt.sum()) == math.comb(m, t)
        self.REV = np.array([int(format(v, "010b")[::-1], 2) for v in range(1024)], dtype=np.int64)
        self.CTZ = np.zeros(37, dtype=np.int64)
        for i in range(32):
            self.CTZ[(1 << i) % 37] = i

    # ---- files --------------------------------------------------------------------------------
    def path(self, k, g):
        return os.path.join(self.dir, f"k{k:02d}_g{g:05d}.grp")

    def group_t(self, k, g):
        """Lower-subset size of group g at subset size k, or None if the group does not exist."""
        t = k - bin(g).count("1")
        return t if 0 <= t <= self.m else None

    def save(self, k, g, A, B):
        ra, rb = A.tobytes(), B.tobytes()
        pa, pb = self.pack(ra), self.pack(rb)
        head = HEADER.pack(MAGIC, self.n, k, g, A.shape[0], CODECS[self.codec], len(pa), len(pb),
                           zlib.crc32(ra), zlib.crc32(rb))
        final = self.path(k, g)
        tmp = final + ".tmp"
        with open(tmp, "wb") as f:
            f.write(head)
            f.write(pa)
            f.write(pb)
        os.replace(tmp, final)                 # the file appears whole or not at all
        size = len(head) + len(pa) + len(pb)
        with self.lock:
            self.live_bytes += size
            self.peak_bytes = max(self.peak_bytes, self.live_bytes)
            self.raw_bytes += len(ra) + len(rb)
            self.packed_bytes += size

    def load(self, k, g, outA=None, outB=None):
        """Reads a group, checks it is the group asked for and that its checksums match."""
        with open(self.path(k, g), "rb") as f:
            data = f.read()
        magic, n, kk, gg, count, codec, la, lb, ca, cb = HEADER.unpack_from(data, 0)
        if magic != MAGIC or n != self.n or kk != k or gg != g or codec != CODECS[self.codec] \
                or len(data) != HEADER.size + la + lb:
            raise IOError(f"group file {self.path(k, g)} has the wrong header or length")
        if count != math.comb(self.m, self.group_t(k, g)):
            raise IOError(f"group file {self.path(k, g)} has the wrong entry count")
        view = memoryview(data)
        try:
            ra = self.unpack(view[HEADER.size:HEADER.size + la])
            rb = self.unpack(view[HEADER.size + la:])
        except Exception as e:
            raise IOError(f"group file {self.path(k, g)} is damaged and cannot be unpacked: {e}")
        if len(ra) != 4 * count or len(rb) != count or zlib.crc32(ra) != ca or zlib.crc32(rb) != cb:
            raise IOError(f"group file {self.path(k, g)} failed its checksum")
        A = np.frombuffer(ra, dtype=np.uint32)
        B = np.frombuffer(rb, dtype=np.uint8)
        if outA is not None:
            outA[:] = A
            outB[:] = B
            return outA, outB
        return A, B

    def remove(self, k, g):
        p = self.path(k, g)
        try:
            size = os.path.getsize(p)
            os.remove(p)
        except OSError:
            return
        with self.lock:
            self.live_bytes -= size

    def _open(self, resume):
        manifest = {"n": self.n, "top_bits": self.G, "low_bits": self.LB, "codec": self.codec,
                    "code_sha256": hashlib.sha256(open(os.path.abspath(__file__), "rb").read()).hexdigest()}
        mpath = os.path.join(self.dir, "manifest.json")
        self.start_k = 0
        if resume and os.path.exists(mpath):
            old = json.load(open(mpath))
            if old != manifest:
                raise SystemExit(f"--resume refused: {self.dir} was started with different settings or code\n"
                                 f"  there: {old}\n  now:   {manifest}")
            done = [k for k in range(self.n + 1) if os.path.exists(os.path.join(self.dir, f"k{k:02d}.done"))]
            if done:
                self.start_k = max(done) + 1
            for name in os.listdir(self.dir):
                full = os.path.join(self.dir, name)
                if name.endswith(".tmp"):
                    os.remove(full)                       # a write that was cut off
                elif name.endswith(".grp"):
                    k = int(name[1:3])
                    oldest = min(self.start_k - 1, self.n - 1)     # the last two sizes are both read at the end
                    if k < oldest or k > self.start_k:
                        os.remove(full)
                    else:
                        self.live_bytes += os.path.getsize(full)
            self.peak_bytes = self.live_bytes
            self.log(f"  n={self.n} resuming at size {self.start_k}, {self.live_bytes / 2**30:.2f} GiB on disk")
        else:
            os.makedirs(self.dir, exist_ok=True)
            for name in os.listdir(self.dir):
                if name.endswith((".grp", ".tmp", ".done")) or name == "manifest.json":
                    os.remove(os.path.join(self.dir, name))
            json.dump(manifest, open(mpath, "w"))

    # ---- one group ----------------------------------------------------------------------------
    def compute(self, k, g):
        """Computes group g of subset size k from the files of size k - 1. Returns (A, B)."""
        n, m, G = self.n, self.m, self.G
        t = self.group_t(k, g)
        size = math.comb(m, t)
        tops = [j for j in range(G) if (g >> j) & 1]
        top_x = np.array([m + j + 1 for j in tops], dtype=np.int64)
        odd_top = int(sum(x & 1 for x in top_x))
        TA = np.empty((len(tops), size), dtype=np.uint32)
        TB = np.empty((len(tops), size), dtype=np.uint8)
        for q, j in enumerate(tops):
            self.load(k - 1, g ^ (1 << j), TA[q], TB[q])
        if t >= 1:
            SA, SB = self.load(k - 1, g)
            off_prev = self.OFF[t - 1]
        else:
            SA, SB = np.zeros(1, dtype=np.uint32), np.zeros(1, dtype=np.uint8)
            off_prev = self.OFF[m + 1]
        A = np.empty(size, dtype=np.uint32)
        B = np.empty(size, dtype=np.uint8)
        if k == 0:
            # Nothing left: behind is a loss, level is a draw. Only the parity of the total exists.
            p = (n * (n + 1) // 2) & 1
            loss = sum(1 << (d // 2) for d in range(p, n + 1, 2) if d > 0)
            A[0] = (loss & 0xFFF) << 20
            B[0] = loss >> 12
        else:
            done = solve_group(n, m, self.LB, t, odd_top, top_x, TA, TB, SA, SB, self.OFF[t], off_prev,
                               self.low_sorted, self.low_start, self.low_pos, self.odd_low, self.REV,
                               self.CTZ, A, B)
            assert done == size, (k, g, done, size)
        return A, B

    def index_of(self, lower_mask):
        """Index of a lower subset (a bit mask over the lower m numbers) inside its group."""
        low = lower_mask & ((1 << self.LB) - 1)
        mid = lower_mask >> self.LB
        t = bin(lower_mask).count("1")
        return int(self.OFF[t, mid] + self.low_pos[low])

    # ---- the run ------------------------------------------------------------------------------
    def run(self):
        n, G = self.n, self.G
        t0 = time.time()
        ngroups = 1 << G
        for k in range(self.start_k, n + 1):
            groups = [g for g in range(ngroups - 1, -1, -1) if self.group_t(k, g) is not None]
            todo = [g for g in groups if not os.path.exists(self.path(k, g))]
            # readers[g'] = groups of size k, not yet written, that read group g' of size k - 1
            readers = {}
            if k >= 1:
                for g in todo:
                    if self.group_t(k - 1, g) is not None:
                        readers[g] = readers.get(g, 0) + 1
                    for j in range(G):
                        if (g >> j) & 1:
                            readers[g ^ (1 << j)] = readers.get(g ^ (1 << j), 0) + 1
                keep_prev = (k == n)                       # the last size is read again for the first moves
                if not keep_prev:
                    for g in range(ngroups):
                        if self.group_t(k - 1, g) is not None and g not in readers:
                            self.remove(k - 1, g)

            def job(g):
                A, B = self.compute(k, g)
                self.save(k, g, A, B)
                return g, A.shape[0]

            subsets = 0
            last_note = time.time()
            with ThreadPoolExecutor(self.workers) as pool:
                pending = set()
                it = iter(todo)
                exhausted = False
                while pending or not exhausted:
                    while not exhausted and len(pending) < 2 * self.workers:
                        g = next(it, None)
                        if g is None:
                            exhausted = True
                        else:
                            pending.add(pool.submit(job, g))
                    if not pending:
                        break
                    finished, pending = wait(pending, return_when=FIRST_COMPLETED)
                    for f in finished:
                        g, cnt = f.result()
                        subsets += cnt
                        if k >= 1 and not keep_prev:
                            for r in [g] + [g ^ (1 << j) for j in range(G) if (g >> j) & 1]:
                                if r in readers:
                                    readers[r] -= 1
                                    if readers[r] == 0:
                                        del readers[r]
                                        self.remove(k - 1, r)
                    if time.time() - last_note > 600:
                        last_note = time.time()
                        self.log(f"  n={n} size {k}/{n} in progress, {len(todo) - len(pending)} of about "
                                 f"{len(todo)} groups, {self.live_bytes / 2**30:.1f} GiB on disk, "
                                 f"{time.time() - t0:.0f}s")
            open(os.path.join(self.dir, f"k{k:02d}.done"), "w").write(time.strftime("%Y-%m-%d %H:%M:%S"))
            self.log(f"  n={n} size {k}/{n} done, {math.comb(n, k):,} subsets ({subsets:,} this run), "
                     f"{self.live_bytes / 2**30:.2f} GiB on disk, {time.time() - t0:.0f}s")

        # The full set, level: deficit 0, parity 0, slot 0.
        full_g = ngroups - 1
        A, B = self.load(n, full_g)
        win = int(A[0]) & SLOT_MASK
        loss = (int(A[0]) >> 20) | (int(B[0]) << 12)
        value = 1 if win & 1 else (-1 if loss & 1 else 0)
        # First moves: after x is taken the other player holds the rest and is behind by x.
        # The parity there is the parity of x, so deficit x is slot x // 2.
        best = []
        lower_full = (1 << self.m) - 1
        for x in range(1, n + 1):
            i = x - 1
            if i < self.m:
                g, lower = full_g, lower_full ^ (1 << i)
            else:
                g, lower = full_g ^ (1 << (i - self.m)), lower_full
            A, B = self.load(n - 1, g)
            e = self.index_of(lower)
            cw = int(A[e]) & SLOT_MASK
            cl = (int(A[e]) >> 20) | (int(B[e]) << 12)
            slot = x // 2
            opp = 1 if (cw >> slot) & 1 else (-1 if (cl >> slot) & 1 else 0)
            if -opp == value:
                best.append(x)
        ratio = self.raw_bytes / self.packed_bytes if self.packed_bytes else 0
        self.log(f"  n={n} peak disk {self.peak_bytes / 2**30:.2f} GiB, written {self.packed_bytes / 2**30:.2f} GiB"
                 f" ({ratio:.2f}x smaller than the {self.raw_bytes / 2**30:.2f} GiB stored)")
        for name in os.listdir(self.dir):
            os.remove(os.path.join(self.dir, name))
        os.rmdir(self.dir)
        return value, best, time.time() - t0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("n", type=int, nargs="+")
    ap.add_argument("--scratch", default=".", help="folder for the group files (a subfolder per n is made)")
    ap.add_argument("--top-bits", type=int, default=14, help="G: the top G numbers name a group")
    ap.add_argument("--low-bits", type=int, default=13, help="size of the low part used for indexing in a group")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--compress", choices=sorted(CODECS), default="zlib")
    ap.add_argument("--resume", action="store_true", help="continue a stopped run from its files")
    a = ap.parse_args()
    os.makedirs(a.scratch, exist_ok=True)
    for n in a.n:
        s = Solver(n, a.scratch, a.top_bits, a.low_bits, a.workers, a.compress, a.resume,
                   log=lambda msg: print(msg, flush=True))
        value, best, secs = s.run()
        print(f"n={n} value={value} best_first_moves={best} seconds={secs:.1f}", flush=True)
