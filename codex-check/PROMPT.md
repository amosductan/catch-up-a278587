# Task: an independent solver for OEIS A278587

You are being used as an independent implementer. The value of your work depends on it being
derived only from the primary sources, so follow the isolation rules exactly.

## Isolation rules
- Read nothing on this machine outside the current working directory. Do not list, search or open
  any other folder. Do not use the web at all.
- The only sources are the two files in `sources/`:
  - `sources/paper.pdf` - Isaksen, Ismail, Brams, Nealen, "Catch-Up: A Game in Which the Lead
    Alternates" (2015). Take the rules of the game from this paper yourself.
  - `sources/A278587.seq` - the OEIS entry as mirrored in the public oeisdata repository
    (offset, sign convention and the published terms).
- If the paper and the OEIS entry leave any rule ambiguous, say so in your note, state which
  reading you chose and why, and say whether the published terms distinguish the readings.

## What to build
1. `solver.py` (Python 3.11, run as `py -3.11 solver.py N [N ...]`). For each n it prints exactly
   one result line to stdout: `n=<n> value=<v> first_moves=[a, b, ...]` where `<v>` is the game
   value for the first player under optimal play in the OEIS sign convention, and the list is
   every first move that achieves that value, ascending. Other progress output goes to stderr.
2. `selftest.py`: runs the solver on every n that has a published term in `sources/A278587.seq`
   and exits non-zero on any mismatch. Run it and keep its output in `selftest.log`.
3. `NOTE.md`: your reading of the rules (with page references to the paper), your algorithm and
   why it is correct, memory and time measurements, and your estimate of the largest n it can
   reach within the limits below.

## Scale
After the published range is reproduced, the goal is the largest n you can make it reach. Each n
will be run separately by an outside runner that kills the process if it exceeds 8 GiB of peak
memory or 2 hours of wall time, on a laptop with 8 cores that is also doing other work. Design for
that: you choose the algorithm and data layout. numpy, numba and psutil are installed; locally
compiled executables (C, Rust) are blocked on this machine, so do not use them. In this session,
keep your own test runs to about 10 minutes of compute in total and 4 GiB of memory; the outside
runner does the long runs. Correctness matters more than reach: do not use any shortcut you cannot
justify from the rules.

When done, finish with a short summary: files written, selftest result, largest n you ran here.
