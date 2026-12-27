"""Solve Catch-Up on 1..n. See NOTE.md for representation and bounds."""
import os
import sys
import tempfile
from collections import OrderedDict
from math import comb

os.environ.setdefault("NUMBA_NUM_THREADS", "6")
import numpy as np
from numba import njit, prange, types
from numba.extending import intrinsic


# Each block fits within one page. Offsets are logical word positions.
PAGE = 1 << 17  # uint64 words per MiB
POOL_MIB = 2176


@intrinsic
def _reverse(typingctx, x):
    """LLVM's exact bit reversal on one machine word."""
    def codegen(context, builder, sig, args):
        return builder.bitreverse(args[0])
    return types.uint64(types.uint64), codegen


@njit(inline="always")
def _halves(u, p):
    # Expand the normalized profile at gap parity p. Leave gap zero
    # out of continuation, and align the reflected, negated outcomes.
    f = (u >> np.uint64(2 - 2*p)) << np.uint64(2 - p)
    r = _reverse(~u) >> np.uint64(p)
    return f, r


@njit(inline="always")
def _move(f, r, x):
    return (f << np.uint64(x)) | (r >> np.uint64(62 - x))


@njit
def _finish(n, start, high, hp, parity, pick, values):
    # Take the maximum over the remaining (large) picks within this block.
    length = len(parity)
    forward = np.empty(length, np.uint64)
    reflected = np.empty(length, np.uint64)
    for s in range(length):
        v = values[s]
        p = hp ^ parity[s]
        if s == 0 and high == 0:
            v = np.uint64(1 - p)
        j = s
        while j:
            bit = j & -j
            x = start + pick[bit]
            t = s ^ bit
            v |= _move(forward[t], reflected[t], x)
            j ^= bit
        # Keep only d=p,p+2,...<=n. Repeat the last pair if one slot
        # is unused, so a constant profile has a parity-independent code.
        bits = 2 * ((n - p) // 2 + 1)
        u = (v >> np.uint64(p)) & ((np.uint64(1) << np.uint64(bits)) - np.uint64(1))
        if bits < 2*(n//2+1):
            u |= (u >> np.uint64(bits-2)) << np.uint64(bits)
        values[s] = u
        forward[s], reflected[s] = _halves(u, p)


def _tables():
    # Five results (loss, draw or win) fit in one byte, since 3**5 = 243.
    pack = np.zeros(1024, np.uint64)
    unpack = np.zeros(256, np.uint64)
    for i in range(243):
        word = sum((0, 1, 3)[(i // 3**j) % 3] << (2*j) for j in range(5))
        unpack[i] = word
        pack[word] = i
    return pack, unpack


PACK, UNPACK = _tables()


@njit(inline="always")
def _compact(u):
    v = np.uint64(0)
    for j in range(4):
        v |= PACK[(u >> np.uint64(10*j)) & np.uint64(1023)] << np.uint64(8*j)
    return v


@njit(inline="always")
def _expand(block, i):
    code = block[1+i//2] >> np.uint64(32*(i%2))
    v = np.uint64(0)
    for j in range(4):
        v |= UNPACK[(code >> np.uint64(8*j)) & np.uint64(255)] << np.uint64(10*j)
    return v


@njit
def _encode(values, out):
    # Assign local IDs, using equality of entire profiles to resolve collisions.
    length = len(values)
    slots = np.full(2*length, -1, np.int32)
    ids = np.empty(length, np.int32)
    counts = np.zeros(length, np.int32)
    distinct = 0
    for i in range(length):
        u = values[i]
        h = np.int64((u * np.uint64(11400714819323198485)) >> np.uint64(32)) & (2*length-1)
        while slots[h] >= 0 and out[1+slots[h]] != u:
            h = (h+1) & (2*length-1)
        if slots[h] < 0:
            slots[h] = distinct
            out[1+distinct] = u
            distinct += 1
        ids[i] = slots[h]
        counts[ids[i]] += 1
    if distinct == 1:
        out[0] = 1
        return 2
    # Order IDs by frequency via counting sort.
    ranks = np.zeros(length+1, np.int32)
    highest = 0
    for i in range(distinct):
        ranks[counts[i]] += 1
        highest = max(highest, counts[i])
    total = 0
    for i in range(highest, 0, -1):
        total += ranks[i]
        ranks[i] = total
    for i in range(distinct):
        ranks[counts[i]] -= 1
        slots[i] = ranks[counts[i]]
        values[slots[i]] = out[i+1]
    # Reserve an escape code for infrequent IDs unless all fit.
    width = 16
    size = (length + 3)//4
    for b in (1, 2, 4, 8):
        limit = 1 << b
        if distinct > limit:
            limit -= 1
        # Count occurrences covered by the short codes.
        covered = 0
        for i in range(distinct):
            if slots[i] < limit:
                covered += counts[i]
        cost = (length*b + 63)//64 + (length-covered+3)//4
        if cost < size:
            width, size = b, cost
    base = 1+(distinct+1)//2
    if base + size >= length+1:
        # Original words can be recovered from the old palette and ids.
        for i in range(length):
            values[i] = out[1+ids[i]]
        out[0] = 0
        for i in range(length):
            out[1+i] = values[i]
        return length+1
    for i in range(0, distinct, 2):
        word = _compact(values[i])
        if i+1 < distinct:
            word |= _compact(values[i+1]) << np.uint64(32)
        out[1+i//2] = word
    out[0] = (width << 16) | distinct
    end = base + (length*width+63)//64
    for i in range(base, base+size):
        out[i] = 0
    limit = 1 << width
    if distinct > limit:
        limit -= 1
    extra = 0
    for i in range(length):
        code = slots[ids[i]]
        if code >= limit:
            out[end + extra//4] |= np.uint64(code) << np.uint64(16*(extra%4))
            extra += 1
            code = limit
        out[base+i*width//64] |= np.uint64(code) << np.uint64(i*width%64)
    return base+size


@njit
def _read(block, values, parity, hp, x):
    # Merge the contribution from removing x. The palette is local to
    # this child. Transform it just once per parity.
    header = np.int64(block[0])
    count = header & 65535
    width = header >> 16
    length = len(values)
    if count == 0:
        for i in range(length):
            f, r = _halves(block[i+1], hp ^ parity[i])
            values[i] |= _move(f, r, x)
        return
    if count == 1:
        f, r = _halves(block[1], hp)
        a = _move(f, r, x)
        f, r = _halves(block[1], hp ^ 1)
        b = _move(f, r, x)
        for i in range(length):
            values[i] |= b if parity[i] else a
        return
    palette = np.empty(2*count, np.uint64)
    for i in range(count):
        word = _expand(block, i)
        for p in range(2):
            f, r = _halves(word, hp ^ p)
            palette[2*i+p] = _move(f, r, x)
    base = 1+(count+1)//2
    end = base + (length*width+63)//64
    mask = (1 << width)-1
    extra = 0
    if count <= mask+1:
        for i in range(length):
            code = np.int64(block[base+i*width//64] >> np.uint64(i*width%64)) & mask
            values[i] |= palette[2*code+parity[i]]
    else:
        for i in range(length):
            code = np.int64(block[base+i*width//64] >> np.uint64(i*width%64)) & mask
            if code == mask:
                code = np.int64(block[end+extra//4] >> np.uint64(16*(extra%4))) & 65535
                extra += 1
            values[i] |= palette[2*code+parity[i]]


@njit
def _block(n, h, high, parity, pick, pool, slots, offsets, out, moves):
    length = len(parity)
    values = np.zeros(length, np.uint64)
    hp = (n*(n+1)//2) & 1
    for i in range(h):
        if high & (1 << i):
            hp ^= (i+1) & 1
    full = high == (1 << h)-1
    for i in range(h):
        if high & (1 << i):
            if full:
                # At the root retain each individual pick, not their OR.
                # This last slot is never used to compute another slot.
                values[length-1] = 0
            address = offsets[high ^ (1 << i)]
            row = slots[address // PAGE]
            _read(pool[row, address % PAGE:], values, parity, hp ^ ((i+1)&1), i+1)
            if full:
                moves[i] = np.int64(values[length-1]) & 3
    _finish(n, h, high, hp, parity, pick, values)
    if full:
        for i in range(n-h):
            x = h+i+1
            f, r = _halves(values[(length-1) ^ (1 << i)], x&1)
            moves[x-1] = np.int64(_move(f, r, x)) & 3
        return 0
    return _encode(values, out)


@njit(parallel=True)
def _batch(n, h, masks, parity, pick, pool, slots, offsets, out, sizes, moves):
    for i in prange(len(masks)):
        sizes[i] = _block(n, h, masks[i], parity, pick, pool, slots, offsets, out[i], moves)


@njit
def _layer(h, k):
    # Descending numeric order on masks of weight k.
    size = 1
    for i in range(k):
        size = size*(h-i)//(i+1)
    masks = np.empty(size, np.int64)
    m = (1 << k)-1
    for i in range(size-1, -1, -1):
        masks[i] = m
        if i:
            b = m & -m
            t = m + b
            m = t | (((m ^ t) >> 2)//b)
    return masks


@njit
def _inputs(masks, k, offsets):
    """All pages referenced by this batch, including repeated references."""
    pages = np.empty(len(masks)*k, np.int64)
    j = 0
    for m in masks:
        bits = m
        while bits:
            b = bits & -bits
            pages[j] = offsets[m ^ b] // PAGE
            bits ^= b
            j += 1
    return pages


@njit
def _release_point(previous, cursor, last):
    # The last use of m is its numerically smallest immediate superset.
    while cursor < len(previous):
        m = previous[cursor]
        if (m | ((m+1) & ~m)) < last:
            break
        cursor += 1
    return cursor


@njit
def _append(masks, offsets, out, sizes, i, page, index, used):
    """Store whole encoded blocks, stopping before the first that won't fit."""
    while i < len(masks):
        size = sizes[i]
        if used + size > PAGE:
            break
        offsets[masks[i]] = index*PAGE + used
        for j in range(size):
            page[used+j] = out[i,j]
        used += size
        i += 1
    return i, used


class _Pages:
    """Bounded array of resident pages. Spill immutable pages only on eviction."""

    def __init__(self, blocks, length, budget):
        # Except for the last page each has at most length unused words.
        bound = 1 + blocks*(length+1)//(PAGE-length)
        capacity = min(budget, bound)
        self.data = np.empty((capacity, PAGE), np.uint64)
        self.slots = np.full(bound, -1, np.int32)
        self.free = list(range(capacity-1, -1, -1))
        self.resident = OrderedDict()
        self.disk = {}  # logical page -> (file slot, number of valid words)
        self.ends = {}
        self.reusable = []
        self.file = None
        self.first = self.index = self.used = 0
        self.writes = self.reads = self.extent = 0
        self.row = self._allocate(0)

    def _allocate(self, page):
        if self.free:
            row = self.free.pop()
        else:
            old, row = self.resident.popitem(last=False)
            if old not in self.disk:
                if self.file is None:
                    self.file = tempfile.TemporaryFile(dir=".", buffering=0)
                if self.reusable:
                    slot = self.reusable.pop()
                else:
                    slot = self.extent
                    self.extent += 1
                count = self.ends[old]
                self.file.seek(slot*PAGE*8)
                if self.file.write(self.data[row, :count]) != count*8:
                    raise OSError("short write of solver page")
                self.disk[old] = slot, count
                self.writes += 1
            self.slots[old] = -1
        self.resident[page] = row
        self.slots[page] = row
        return row

    def prepare(self, masks, k, offsets):
        if not self.disk:
            return True
        required = np.unique(_inputs(masks, k, offsets))
        if len(required) >= len(self.data):
            return False
        # Move every required resident to the back BEFORE any eviction.
        # Reserve one extra slot for the unfinished page.
        self.resident.move_to_end(self.index)
        missing = []
        for page in required.tolist():
            if page in self.resident:
                self.resident.move_to_end(page)
            else:
                missing.append(page)
        for page in missing:
            slot, count = self.disk[page]
            row = self._allocate(page)
            self.file.seek(slot*PAGE*8)
            if self.file.readinto(self.data[row, :count]) != count*8:
                raise OSError("short read of solver page")
            self.reads += 1
        return True

    def release(self, head):
        # A partially live page stays intact. The last page is still writable.
        while self.first < min(self.index, head // PAGE):
            page = self.first
            if page in self.resident:
                self.free.append(self.resident.pop(page))
                self.slots[page] = -1
            if page in self.disk:
                self.reusable.append(self.disk.pop(page)[0])
            del self.ends[page]
            self.first += 1

    def store(self, masks, offsets, out, sizes):
        i = 0
        while i < len(masks):
            i, self.used = _append(masks, offsets, out, sizes, i,
                                   self.data[self.row], self.index, self.used)
            if i < len(masks):
                self.ends[self.index] = self.used
                self.index += 1
                self.row = self._allocate(self.index)
                self.used = 0

    @property
    def tail(self):
        return self.index*PAGE + self.used

    def close(self):
        if self.file is not None:
            self.file.close()


def solve(n, *, low=13, stats=False, pool_mib=POOL_MIB):
    if not 1 <= n <= 39:
        raise ValueError("expected 1 <= n <= 39")
    if not 1 <= low <= 15 or n-low > 26 or not 1 <= pool_mib <= POOL_MIB:
        raise ValueError("invalid block or pool size")
    low = min(n, low)
    h = n-low
    length = 1 << low
    parity = np.zeros(length, np.uint8)
    pick = np.zeros(length, np.uint8)
    for i in range(low):
        bit = 1 << i
        pick[bit] = i+1
        parity[bit:2*bit] = parity[:bit] ^ ((h+i+1)&1)
    pages = _Pages(1 << h, length, pool_mib)
    if len(pages.data) < len(pages.slots) and pool_mib <= h:
        raise ValueError("need at least H+1 pages to spill")
    batch = min(256, comb(h,h//2))
    offsets = np.empty(1 << h, np.int64)
    out = np.empty((batch, length+1), np.uint64)
    sizes = np.empty(batch, np.int64)
    moves = np.zeros(n, np.int64)
    previous = np.empty(0, np.int64)
    try:
        for k in range(h+1):
            layer = _layer(h, k)
            cursor = peak = 0
            initial = pages.tail
            j = 0
            while j < len(layer):
                masks = layer[j:j+batch]
                while not pages.prepare(masks, k, offsets):
                    # A single mask needs at most h inputs plus the writer.
                    if len(masks) == 1:
                        raise MemoryError("not enough slots for a single block")
                    masks = masks[:len(masks)//2]
                _batch(n, h, masks, parity, pick, pages.data, pages.slots,
                       offsets, out, sizes, moves)
                cursor = _release_point(previous, cursor, masks[-1])
                head = offsets[previous[cursor]] if cursor < len(previous) else initial
                pages.release(head)
                pages.store(masks, offsets, out, sizes)
                peak = max(peak, pages.tail-head)
                j += len(masks)
            previous = layer
            if stats:
                print(f"layer={k} written_MiB={(pages.tail-initial)/PAGE:.2f} "
                      f"live_MiB={peak/PAGE:.2f} file_MiB<={pages.extent} "
                      f"writes={pages.writes} reads={pages.reads}", file=sys.stderr, flush=True)
    finally:
        pages.close()
    best = int(max(moves))
    return (best > 1) - (best < 1), [i+1 for i,v in enumerate(moves) if v == best]


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        n = int(arg)
        value, moves = solve(n)
        print(f"n={n} value={value} first_moves={moves}", flush=True)

