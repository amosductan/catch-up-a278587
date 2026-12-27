The memory limit has changed. The outside runner now kills the process at 4 GiB of peak memory for the whole
process tree (it was 8 GiB). The time limit is unchanged: 2 hours of wall time per n.

Measured by the runner with your current solver.py, one n per process: n=30 peak 0.66 GiB in 103 s, n=31 peak
2.34 GiB in 185 s; n=32 had reached 3.3 GiB part-way through when it was stopped.

Rework the solver so it reaches the largest n it can under 4 GiB, without giving up exactness: every result
must still follow from the rules, with no shortcut you cannot justify. Leave real headroom below 4 GiB (the
runner measures the working set of the whole process tree every half second). Trading memory for time is fine
up to the 2-hour limit. Keep the same command line and output line format. The same isolation rules apply:
nothing outside this folder, no web. In this session keep your own test runs under 3 GiB and about 15 minutes
of compute in total.

Rerun selftest.py, update NOTE.md (what changed, why it is still correct, measured memory and time, and your new
estimate of the largest n under 4 GiB and 2 hours), and finish with a short summary.
