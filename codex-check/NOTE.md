# Catch-Up and A278587

Run `py -3.11 solver.py 20 21` or `py -3.11 selftest.py` in this directory.
Here `py -3.11` reported "No installed Python found!" so I used `python`
(Python 3.11.9, NumPy 2.4.6, Numba 0.66.0). The solver uses Numba in
process, with six threads by default. No separate native executable or
precomputed answers are needed. The self-test launches the solver with
the interpreter running the test.

## Reading the sources

I used the printed page numbers of Isaksen, Ismail, Brams and Nealen.
The box in section 1.1 on p. 38 gives the rules. Section 2 on p. 39
specifies the consecutive board. Each integer from 1 through n occurs
once. Both scores start at zero. P1 takes exactly one number. Each
pick removes the number and adds it to the picker's score. The acting
player makes at least one pick, then keeps picking while strictly
behind. Reaching equality ends the turn immediately, as does taking the
lead. If catching up is impossible the acting player gets everything
left. The higher final score wins and equality draws.

I found no unresolved rule ambiguity. In particular, a player who
*starts* tied must take a number. Figure 2 on p. 39 includes a tied
position with only 4 left after the opening 3 and the reply 1,2.
The next player takes 4. See also pp. 40 and 44 (section 4.2).
The impossibility clause could be implemented as an immediate award or
as successive picks. All numbers are positive, so when the remaining
sum is below the deficit the picker stays behind throughout. The two
implementations give identical scores and no published term can
distinguish them. I use successive picks.

The supplied sequence's %O, %S and %N give offset 3, eighteen terms
through 20, and +1 for a P1 win, 0 for a draw, -1 for a P1 loss.
Section 3.1 and Table 2 on p. 42 agree. Only the outcome matters.
For example, all openings are optimal in a forced loss. I make no
assumption that even totals give draws (a conjecture on p. 42).

## Recurrence and proof

Let F(S,d) be the outcome for the player about to pick, d points
behind, with remaining set S. The names and absolute scores can be
discarded since the rules use only comparisons and increments (compare
pp. 44-45, sections 4.2 and 4.5). Each pick changes d to |d-x|, so
0 <= d <= n by induction. With no pieces, F is 0 if d=0 and -1 otherwise.
For a nonempty set, take the maximum over x in S of

    F(S minus x, d-x)       if x < d
    -F(S minus x, x-d)      if x >= d.

The first branch leaves the same player in control. The second passes
control and negates the child's outcome, including on equality. The
empty-board convention gives the correct sign even on the last pick.
Every pick shrinks S, so induction proves optimality, including turns
with several picks. At the full board and d=0 I retain the individual
contributions and report every maximizing x in increasing order.

### All relevant gaps in one word

The parity p of d is the parity of the sum already taken, because a
score difference and a score sum have equal parity. This is known from
S alone. For d=p+2i, bits 2i and 2i+1 of a normalized word u indicate
respectively "at least a draw" and "win". Thus loss, draw and win have
codes 0, 1 and 3. OR computes the maximum. Negation swaps and complements
the bits. The empty set uses the single low bit if its parity is zero.

For a child of parity p, align contributions to the parent's *actual*
gap d at bits d and d+1. For continuation, remove the child's d=0 pair
if present and shift the remaining pairs up by x+p. For passing control,
reverse all 64 bits of the complemented child and shift right by
62-x+p. Indeed a child bit at j lands at x+1-p-j, reversing the pair
at child gap x-d into the pair at parent gap d. This reflection ends
at gap x if p=0 or x-1 if p=1. Continuation begins at x+2 or x+1
respectively. After OR, shift down by the parent's parity and mask
off unused high bits. If the final pair slot is unused, copying the
preceding pair there allows constant words to share one code. A gap
above n in a child can never be queried from 0..n, so padding is inert.

### Blocks and storage

Let L=min(n,13), H=n-L. Fix a subset of the H smallest numbers and
use the L largest as the within-block mask. Process fixed masks by
increasing population, descending numeric order within a population.
Removing a small number needs the preceding layer, and removing a large
one needs a smaller index in the current block. Blocks of one layer
can thus run in parallel. At the last block, the full-set slot is
cleared before each small opening to read its individual result.
No other slot uses this slot. Large openings use its children directly.

A block has a dictionary of distinct words with full equality checks,
ranked by frequency. Five two-bit results fit losslessly in a byte via
base 3. Four bytes per dictionary entry therefore suffice up to n=39.
IDs use 1, 2, 4, 8 or 16 bits, with exact 16-bit overflow IDs if needed.
Single-word blocks and uncompressed blocks have separate representations.
No outcome is inferred from frequency.

### Memory under the 4 GiB process-tree limit

The old ring advanced through a 6656 MiB allocation. Even after logical
retirement, previously touched pages could still count in the working
set. The outside runner saw 0.66 GiB at n=30 (103 s), 2.34 GiB at 31
(185 s) and 3.3 GiB before the n=32 run was stopped.

The new solver keeps a fixed array of **at most 2176 one-MiB rows**
and reuses freed rows immediately. The logical stream is split into
pages of 131072 64-bit words. Each encoded block lies entirely within
one page. A block can always fit on an empty page, since the encoder
falls back to at most 8193 words for the default L. A table translates
logical page numbers to resident rows. Lookup offsets within pages
never change. The allocation can shrink for small boards using a bound
on total pages. Each closed page leaves less than one block of padding.

After a batch, the previous-layer mask m has had its last use if its
numerically smallest immediate superset (add its lowest missing bit)
is at least the last mask processed. All larger masks of this population
have already run. The solver advances over a consecutive prefix of
such masks, releasing only whole pages before the first retained block.
It keeps the current layer, including any page shared by the two layers.

If no row is free, the solver evicts a completed page, saving its exact
used words in a temporary binary file in the current directory. Each
page is immutable after completion, so one file copy suffices across
repeated evictions. File space is reusable only after retirement.
Before each parallel batch the solver enumerates every one-removal
dependency on the previous layer if any pages have gone to disk. It
moves all required resident pages and the unfinished output page to
the back of the eviction queue before loading missing inputs. The
batch shrinks if necessary so those pages all fit, with one spare
slot allowed for the writer. A single mask needs at most H input
pages. No eviction happens while the workers run. They use separate
outputs and only the single final block records openings. Thus reads
have exactly the same contents as in unbounded memory. A short I/O
or filesystem error fails the solve. No unknown value becomes a draw.

The temporary file is created only on demand and closed and removed
on exit from the solve, including exceptions. The file is accessed
with ordinary reads and writes, without memory mapping. Keep free
local disk space available for the large cases. The file's high-water
size is at most the largest count of simultaneously retained pages in
MiB. A page can be read several times. The solver has one process,
no worker subprocesses. Numba uses six threads by default on the target
eight-core laptop. The previous version used four. Other changes
include byte-sized parity and pick tables and a shorter counting-sort
loop ending at the largest observed frequency.

There are 2^n subsets and n*2^(n-1) pick contributions. The game DP
with expected constant dictionary lookup takes O(n 2^n) work. Spilling
adds sorting of up to 256 H page references per batch and file I/O.
Storage beyond the resident pool includes 2^H eight-byte offsets, two
mask layers, a four-byte slot per potential page, at most 256 scratch
blocks, thread workspaces, page metadata and the Python/JIT runtime.
For n=36, H=23, offsets take 64 MiB, the two lists together at most
21 MiB and batch output about 16 MiB. Even with a full pool this leaves
over 1.7 GiB of the 4 GiB limit for other allocations and launcher
overhead before accounting for those remaining costs. The 39-piece
encoding limit is well above the intended time range.

## Verification and measurements

I reran `python selftest.py` and saved its output in selftest.log.
All 18 published terms passed. The test runs the CLI, checks the
line format and move ordering and compares every opening for n=3..11
with a separate minimax storing both scores and the acting player.

For an additional comparison I set solver.PAGE=1024 before compilation
in a separate Python process, then ran solve(n, low=8, pool_mib=16)
over the published range. This test-only setting uses 16 slots of
8 KiB each. All values and move lists matched the regular CLI. At 20
the small-page run made 255 page writes and 545 reads.

I also compared the same board with 128 MiB and 20 MiB pools, using
the production page size. Values and all optimal openings agreed.
The n=27 first call includes JIT compilation. The other three are warm.

| n | 128 MiB seconds | 20 MiB seconds | 20 MiB page writes / reads | max file MiB |
|---|---:|---:|---:|---:|
| 27 | 43.61 | 8.05 | 114 / 147 | 33 |
| 28 | 16.00 | 22.08 | 280 / 553 | 69 |

The peak working set for this four-call process was 252.4 MiB.

**Largest local run, n=32.** A fresh Python process took 310.06 s
including imports and JIT and reached a peak working set of 1,165,893,632
bytes (1.086 GiB). Peak live table data including padding was 922.66 MiB.
There was no spill. The result was 0 and every opening from 1 through
32 attained it. To reproduce the measurement, run the following in
a fresh Python 3.11 interpreter in this directory.

```python
import time
start = time.perf_counter()
import psutil, solver
print(solver.solve(32, stats=True))
print(time.perf_counter() - start, psutil.Process().memory_info().peak_wset)
```

This measures the solver process itself. The outside runner additionally
counts its launcher and samples the whole process tree every half second.
The 2176 MiB budget limits the page array, not total process memory.

## Estimate for a 4 GiB tree and two hours per n

**I would plan on n=35 and try n=36 as a stretch.** Scaling the
310.06-second cold time by (n/32) times 2^(n-32) gives about 45 minutes
at 35, 93 minutes at 36 and 191 minutes at 37 before disk effects.
This conservatively scales startup as well as the DP. Using the 1.38
time ratio from the two warm n=28 runs as an illustrative spill penalty
gives 62 and 128 minutes at 35 and 36. A fast local drive could allow
36. Compression, page reuse, thread contention and disk throughput
can all change these figures. These are extrapolations, not completed
runs.

For disk planning, scaling 922.66 MiB by the middle-layer count
C(H,floor(H/2)) divided by C(19,9) gives roughly 6.9 GiB of live pages
at 35 and 13.2 GiB at 36. This assumes comparable compression and layer
overlap. The scratch file can approach the live size, since even pages
read back into RAM can have a copy on disk. Allow extra free disk space
for variation. The next useful measurement is an outside run at 35
with the normal CLI, followed by 36 if time and disk allow.

## Local handoff

Independent read-only review returned SHIP for solver.py D074432ACC47,
selftest.py 85DACDDC3072, selftest.log 7CA849F87545 and NOTE.md
051701B516D8 before this handoff (SHA-256 prefixes). The reviewer
repeated the published checks and tested eviction, non-reference boards
and dictionary widths. No fixes were requested. The reviewer did not
repeat the larger benchmarks or the outside process-tree measurement.
All changes are local. Nothing was committed, pushed or deployed.
