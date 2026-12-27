# Third solver for A278587, written by OpenAI Codex in a clean room

## Result

**Agreement for every n from 3 to 39.** Codex's solver, run by an outside runner one n at a time, returned a
value and a first-move list for every n from 3 to 39 with no gap. `compare.py` gives, per n:

| | agrees | disagrees | not reached |
|---|---|---|---|
| 18 published OEIS terms, n = 3..20 | 18 | 0 | 0 |
| This project's values, n = 3..38 | 36 | 0 | 0 |
| This project's first-move lists, n = 3..38 | 36 | 0 | 0 |
| This project's one solver that reaches n = 39 (value and first-move list) | 1 | 0 | 0 |

n = 39 was stopped at a 2-hour limit on the first try and finished on a second try with an 8-hour limit
(2 h 47 min, peak 2.99 GiB). For n = 39 that makes two solvers in all, not three. Nothing above 39 was tried.
First moves have no published source, so agreement there is agreement with this project's solvers only.
Full table: `COMPARISON.md`. The comparison was made by the Claude session, not by Codex, which never saw this
project's values.

## How it was kept independent

- Codex CLI 0.180.0, model `gpt-6.3-astra`, high effort, run 26 Dec 2026 11:36 PM to 27 Dec 12:40 AM ET in an
  empty folder outside every repo, sandbox `workspace-write`, web search
  off, Codex memory not loaded (`--no-read-memories`), user config and rules ignored. Codex's global
  `AGENTS.md` still loads; it has no Catch-Up content.
- Before launch: grep of `~/.codex` (memories, `memories_v2`, external imports, skills, rules, AGENTS.md) for
  `A278587`, `lean-math-lab`, `catchup`, "Catch-Up game", `Isaksen`: no hits.
- It was given (`PROMPT.md`) only: the paper (a PDF, not redistributed here; Wayback copy of Isaksen, Ismail, Brams and
  Nealen 2015) and the OEIS entry as mirrored in `oeisdata` (`sources/A278587.seq`, the 18 published terms).
  No statement of the rules by this project, no new values, no first moves, no algorithm ideas.
- Second turn (`PROMPT2.md`, 27 Dec about 12:24 AM): a 4 GiB memory limit was set for anything Codex runs, so
  Codex was told the runner's time and memory readings for n = 30 to 32 (no values) and reworked its storage to
  fit. Same isolation.
- After the runs: `logs/transcript_audit.txt` is the scan of all five Codex transcripts for this folder (two
  launch attempts that ran no command because the sandbox refused them, the main thread, and two review helpers
  Codex started itself). No path outside the folder and none of the forbidden words
  (`lean-math-lab`, `catchup.py`, `catchup_`, `best_first_moves`, `github`, `oeisdata`, the Sandbox folder
  name). The two flagged items were read by hand: `c:/8192}` is arithmetic inside a formula, and
  `$env:PYTHONDONTWRITEBYTECODE` is an environment variable Codex set for its own test run. The raw event
  streams are not in this public copy because they hold local paths.

## What ran

- `solver.py` (SHA-256 of the file as stored here, with LF line endings, starts `3617ecf5e09c`; the hashes quoted in
  Codex's `NOTE.md` were taken on the original Windows copies (CRLF or mixed line endings), and its hash of
  itself predates its last edit, so they differ: here `selftest.py` starts `4d9c091f8928` and `selftest.log` starts `ce0ff6f670b2`), Python 3.11 with numba, Codex's own design (see `NOTE.md`).
  `selftest.py` passes: all 18 published values, and every first-move list for n = 3..11 against a separate
  plain minimax Codex wrote. Rerun by the Claude session after the rework: pass.
- n = 3..20: `claude_run_3_20.log`, run by the Claude session with the final solver.
- n = 21..39: `runner_log.jsonl`, from a runner script that is not in this public copy: one process per n, process-tree
  memory polled every half second, limits 4 GiB and 2 hours per n (8 hours for the second try at n = 39). "Peak" here is working set (memory in RAM)
  for the process tree; the spill file on disk and the system's file cache are not in it. Largest peak for a finished n was 2.99 GiB
  (n = 39, 2 h 47 min; n = 38 took 96 minutes with 2.64 GiB). n = 36 to 38 spilled pages to a temporary file on disk (about 11 GB seen at n = 36).
  27 Dec, 12:42 to 6:13 AM ET for n = 21..38 and 8:56 to 11:43 AM ET for n = 39, on the laptop while other jobs were running, so the times are upper bounds.
- `logs/old_solver_*`: the first version of the solver (before the 4 GiB rework), n = 3..31 under an 8 GiB
  limit. Same values and first moves as the final solver for every n both ran. Kept for the record only;
  `compare.py` does not read them.

## Limits of this check

- Codex and Claude are different systems from different companies, but both read the same paper. A misreading
  of the rules that the paper itself invites would be shared. The 18 published terms guard against that for
  n up to 20.
- Codex's `NOTE.md` says an "independent review returned SHIP". That reviewer was a helper agent Codex started
  itself, not an outside review.
- The Claude session did not review Codex's algorithm line by line. The evidence is the agreement of outputs.
- n = 39 and up have no third solver.
