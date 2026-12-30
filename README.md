# Catch-Up game values: OEIS A278587 extended from n = 20 to n = 38

Amos Ductan, 2026-12-28. Code, logs and data: MIT (`LICENSE`). Text: CC BY 4.0. Details: `LICENSE-TEXT.md`.

Archived copy (Zenodo): https://doi.org/10.5281/zenodo.25739053

The programs here were written by AI systems (Anthropic's Claude, and OpenAI Codex for the third solver)
working at my direction; I chose the problem, the checks and what to claim.

Status (2026-12-28): eighteen terms beyond the OEIS entry computed. Most of these results were already known
from earlier work (see "Prior work" below); n = 37 and 38 are the only two for which no earlier public result was
found. Each of the eighteen was confirmed by a second solver of a different
design, and then by a third solver written separately by a different AI system (OpenAI Codex) from the
paper and the published terms. Submitted to the OEIS on 2026-12-27; awaiting editor review.

**n = 39 (2026-12-27): a draw, and every first move achieves it. Confirmed by two solvers, not three.**
The Codex solver (`codex-check/solver.py`) finished n = 39 on the laptop in 2 hours 47 minutes
(`codex-check/runner_log.jsonl`, last line). `catchup_layers_disk.py`, written by Claude without reading the Codex
solver, finished it on a rented 32-core machine in 63 minutes (`aws/results/disk_run/disk_39.log`) and gives the
same value and the same first-move list. That is two solvers of different design by two different AI systems;
the two layered solvers that back n = 21..38 cannot reach n = 39. a(39) has not been submitted to the OEIS and is
not in the table below, which holds the terms with three solvers behind them. Brandon Yee had already reported the
draw at n = 39 on 2026-12-04.

## The game
Catch-Up (A. Isaksen, M. S. Ismail, S. J. Brams and A. Nealen, "Catch-Up: A Game in Which the Lead
Alternates", Game & Puzzle Design 1(2), 2015, pp. 38-49; a copy is at https://mpra.ub.uni-muenchen.de/108784/)
is played with the numbers 1..n. Player 1 takes one
number. After that, the player who is behind or level takes numbers one at a time until their total
equals or exceeds the other player's, then the turn passes. When the numbers run out the larger
total wins and equal totals draw. OEIS A278587 (https://oeis.org/A278587) lists the value for player 1 under best play
(1 win, 0 draw, -1 loss), starting at n = 3.

## Result

| n | 21 | 22 | 23 | 24 | 25 | 26 | 27 | 28 | 29 | 30 | 31 | 32 | 33 | 34 | 35 | 36 | 37 | 38 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| value for player 1 | 1 | 1 | 0 | 0 | 1 | 1 | 0 | 0 | 1 | 1 | 0 | 0 | 1 | 1 | 0 | 0 | 1 | 1 |
| first moves that achieve it | 3 | 2 | any | any | 3 | 2 | any | any | 3 | 2 | any | any | 1 | 2 | any | any | 1 | 2 |

The OEIS entry as mirrored at github.com/oeis/oeisdata (read 2026-12-26, last edited 2016-12-03) has
n = 3..20: 0, 0, 1, 1, 0, 0, -1, -1, 0, 0, 1, -1, 0, 0, 1, -1, 0, 0. The live oeis.org page, read on
2026-12-27, also still ends at n = 20.

Things the table shows and does not prove beyond n = 38: every n with an even total (n = 0 or 3
mod 4) is a draw (that all such n are draws is an open conjecture from the 2015 paper; the terms
agree with it through n = 36, the last even total in the table; n = 39, also an even total and a draw, is above the table with two solvers), and player 1 has won every odd-total n since 21. The winning first move is not a
fixed pattern: it is 3 at n = 21, 25, 29 but 1 at n = 33 and 37.

## Prior work
**Correction, 2026-12-28.** Earlier versions of this file said that no published exact value for n > 20 was found. That
was wrong. These came first:

| Who | When | What was reported |
|---|---|---|
| Bernhard von Stengel, LSE ([seminar abstract](https://www.lse.ac.uk/Mathematics/assets/documents/Events-Archive/CGO-PhD/PhD-Seminar-on-Combinatorics-2019-update.pdf#page=5)) | 22 Feb 2019 | Optimal play computed to n = 34: a draw at every even total, and a player 1 win at every odd total from n = 21, with a first move of at most 3. Also a proof that a winning first move is unique |
| Tim Erickson ([catchup-exact](https://github.com/t1merickson/catchup-exact)) | 24 Jul 2026 | Exact values for n = 21..28, with code |
| Kuberwastaken ([c5-k4](https://github.com/Kuberwastaken/c5-k4)) | Aug 2026 | Exact draws at n = 23 and 24 |
| Brandon Yee ([math-research](https://github.com/brandonyee-cs/math-research/tree/HEAD/results/catch-up-conjecture-lean)) | 4 Dec 2026 | Exact values for n = 21..25, a draw at every even total through n = 39, with code, and a Lean proof of the draw conjecture for n up to 16 |

The values here agree with all of them. So n = 21..36 and n = 39 are independent confirmations, and n = 37 and 38 are the
only sizes for which no earlier public result was found. Even those may not be first: the
[Catch-Up Research repository](https://github.com/bocowgill-collaborations/catch-up-research/blob/HEAD/docs/sources.md)
says von Stengel privately reported computations through n = 38 in May 2024. None of these programs was rerun here.

MathWorld's Catch-Up page (last updated 2026-12-22, read 2026-12-27) says optimal play has been checked by search
through N = 20. It cites Cowgill, "Two Nonloss Theorems for Near-Largest Replies in Catch-Up" (Palomar Registry,
2026-12-04), described there as showing player 1 can avoid losing after two specific replies, which is not a game
value. That note itself was not read here. The 2015 paper (section 3.1) also explored n = 23, 24, 27 and 28 by Monte
Carlo tree search and reports no contradiction of its conjecture; that is sampling, not an exact value.

## How it was checked

| Solver | Design | Range run |
|---|---|---|
| `reference.py` | Plain memoized minimax, both totals kept, rules played literally | 3..16 |
| `catchup.py` | All deficits of a subset at once as shifted and reversed bitsets; every subset in memory | 3..30 |
| `catchup_check.py` | One state at a time from the rule, 2-bit results, no draw shortcut; every subset in memory | 3..30 |
| `catchup_layers.py` | Bitset method, two subset sizes in memory, high/low table addressing | 3..38 |
| `catchup_layers_check.py` | One state at a time, two subset sizes in memory, combinatorial-rank addressing | 3..38 |
| `catchup_layers_disk.py` | Slot arithmetic instead of shifted deficit bitsets; one compressed file per group of subsets, about one subset size on disk at a time; resumable | 3..34 and 39 |
| `codex-check/solver.py` | Written by OpenAI Codex in a clean room from the paper and the 18 published terms; its own design | 3..39 |

- All seven reproduce the 18 published terms (the reference up to n = 16).
- n = 35..38, values and first moves: `catchup_layers.py` and `catchup_layers_check.py` agree, both run
  from the committed code on a rented 32-core, 256 GiB machine (AWS r7a.8xlarge, 2026-12-26 to 27) after
  a self-test there against n = 3..26. Logs: `aws/results/` (`status.txt` has one AGREE line per n,
  `main_N.log` and `check_N.log` the full output). Run times per solver: about 31 and 41 minutes at
  n = 35, 59 and 78 at n = 36, 60 and 59 at n = 37, 116 and 114 at n = 38.
- Third solver, n = 3..38: `codex-check/solver.py` gives the same value and the same first-move list
  for every n. It was written by a different AI system that was shown the paper and the published
  terms and none of this folder's code, values or methods; `codex-check/PROVENANCE.md` says how that
  was enforced and checked, and `codex-check/COMPARISON.md` has the table. It ran on the laptop.
- n = 31..34, values and first moves: `catchup_layers.py` and `catchup_layers_check.py` agree, both
  run from the committed code. Logs: `layers_31_33.log`, `layers_34.log`, `layers_check_31_34.log`.
- n = 21..30, values and first moves: `catchup.py` and `catchup_layers_check.py` agree line for line
  (`run_21_30.log`, `layers_check_21_30.log`); `catchup_check.py` agrees on the values of n = 23..30
  (`check_23_30.log`). In addition `catchup_layers.py` gives the same
  values and first moves for n = 25..30 in `layers_25_33.log`, which was produced by an earlier
  version of that file than the one committed (before the compact storage option was added).
- Runs to the screen with no log kept: `catchup_check.py` on n = 3..22, both layered solvers on
  n = 3..24 (values and first moves identical to `catchup.py`), `reference.py` on n = 3..16.
- `catchup_layers_disk.py` was written on 2026-12-27 for n = 39, after n = 21..38 were done, without reading the
  Codex solver. It gives the known values and first moves for n = 3..26 under two layouts (zlib, no compression), n = 14..20
  under a third (zstd) and n = 19..24 under a fourth (lz4), and its
  stop-and-resume, damaged-file and changed-setting checks pass (`catchup_layers_disk_test.py`, all PASS on
  2026-12-27). It also gives the logged values and first moves for n = 27..34 (`layers_disk_27_34.log`).
  The sha256 written at the top of its logs (`69ade8e8...`) is of the file as checked out on Windows, with CRLF line
  endings; the same commit's file with LF endings, as git stores it and Linux checks it out, is `2c6a1668...`
  (git blob `3048e7e0`).
  Known cosmetic fault, left alone so the code matches the hash in the n = 39 logs: its "in progress, X of about Y
  groups" lines always show a count near the total; the "size k/n done" lines are right.
- The compact storage used from n = 34 up (16 + 8 bits per subset) was also tested by forcing it on at
  small n with the cut moved down so the extra byte is in use (`--wide --split 4`).

What this does not give: a proof a person can read, or a machine-checked certificate. The six
solvers in this folder differ in design but are not independent of each other: all were written by
one AI system (Claude) in the same sessions from the same reading of the rules. The Codex solver is
independent of those in authorship and design, but it read the same paper, so a misreading the paper
itself invites could be shared; the published terms are the outside check on that for n up to 20.

## Reproduce
```
py -3.11 catchup.py                          # n = 3..20, a few seconds
py -3.11 reference.py 3 16
py -3.11 catchup_layers.py 31 32 33 --scratch <dir>            # about 35 minutes on 8 cores
py -3.11 catchup_layers.py 34 --scratch <dir>                  # about 45 minutes, 6.5 GiB of memory, 7 GB of disk
py -3.11 catchup_layers_check.py 31 32 33 34 --scratch <dir>   # about 70 minutes
py -3.11 catchup_layers_disk_test.py                            # checks for the disk solver, a few minutes
py -3.11 catchup_layers_disk.py 31 32 --scratch <dir> --top-bits 10 --workers 6 --compress zstd
```
n = 35..38 with these two solvers need a big machine (see Limits); `aws/driver.sh` is the script that
ran them, and `aws/driver_disk.sh` the one that ran n = 39. The Codex solver reached n = 38 on this laptop in about 96 minutes with under 3 GiB in memory,
spilling to disk; how to run it is in `codex-check/NOTE.md`.
Needs Python 3.11 with numpy and numba (`pip install numpy numba`). `py -3.11` is the Windows launcher; use
`python3.11` elsewhere. `--compress zstd` also needs the zstandard package; zlib works without it.
`codex-check/compare.py` also needs pandas and openpyxl and writes a spreadsheet
next to itself. `--scratch` is a folder for temporary files (deleted as it goes).

## Method
A position is the set of numbers left plus how far behind the player to move is. The deficit never
exceeds n, and its parity is fixed by the numbers already taken, so each subset needs one small word
saying for which deficits the mover wins (and a second for losses when draws are possible). Taking x
either shifts the child's word by x (still behind) or reverses it (caught up, opponent to move).
A subset of size k only needs subsets of size k - 1, so the layered solvers keep two sizes at a
time: 6.5 GiB at n = 34, against 64 GiB for every subset at once.

## Limits
- With the two layered solvers, n = 34 is the ceiling on this laptop (32 GB, about 12 GB free at the
  time); its largest subset size took 6.5 GiB.
- Memory for the largest subset size with `catchup_layers.py`, by design (not measured on the rented
  machine): n = 35 about 25 GiB, n = 36 about 51 GiB (both have even totals and need the loss words
  too), n = 37 about 49 GiB, n = 38 about 99 GiB. `catchup_layers_check.py` packs even totals less
  tightly: n = 35 about 34 GiB, n = 36 about 68 GiB.
- n = 39 would need about 385 GiB with `catchup_layers.py`, which is why `catchup_layers_disk.py` exists: it holds
  one group of subsets per worker in memory (under 1 GiB each at n = 39) and keeps the rest in compressed files
  (measured at n = 39: 26.8 GiB on disk at the peak, 150.7 GiB written in all, 17 times smaller than the
  words stored raw; the files shrink past size 16 because most words there are all-win or all-loss).
- The Codex solver was stopped at a 2-hour limit on its first try at n = 39 and finished on the second try with
  an 8-hour limit (2 h 47 min, under 3 GiB). It rejects n above 39.
- n = 39 with `catchup_layers_disk.py` ran on an AWS m7a.8xlarge (32 cores, 128 GiB, us-east-2) on 2026-12-27:
  self-test against n = 3..26 under two layouts and `catchup_layers_disk_test.py` on the machine first (both
  pass, `aws/results/disk_run/status.txt`), then n = 39 in 3,775 seconds with 32 workers, `--top-bits 13
  --low-bits 13 --compress zstd`. The machine ran about 80 minutes at $1.85472 an hour, about $2.65 with disk
  (estimate from the rate, not from a bill). `aws/driver_disk.sh` is the script that ran it.
- The n = 35..38 rented run cost about $25 (10 hours at $2.4344 an hour plus disk; estimate from the hourly
  rate, not from a bill).

## Submitting
An edit adding a(21)..a(38) to A278587 was submitted on 2026-12-27 and is awaiting editor review:
https://oeis.org/draft/A278587
