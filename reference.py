"""Catch-Up game: slow reference solver, a different design from catchup.py (same author).

It plays the rules literally with both players' totals kept explicitly and a plain memoized
minimax; no bitsets, no deficit trick, no parity shortcut. Used to cross-check catchup.py.

Usage:  py -3.11 reference.py 3 16      (range of n, inclusive)
"""
import sys
from functools import lru_cache

sys.setrecursionlimit(100000)


def value(n):
    numbers = tuple(range(1, n + 1))

    @lru_cache(maxsize=None)
    def play(left, mine, theirs):
        """Best result for the player now choosing, who holds `mine` against `theirs`."""
        if not left:
            return (mine > theirs) - (mine < theirs)
        best = -2
        for x in left:
            rest = tuple(y for y in left if y != x)
            new = mine + x
            if new >= theirs:
                # equalled or passed the opponent: the turn passes
                result = -play(rest, theirs, new)
            else:
                result = play(rest, new, theirs)
            if result > best:
                best = result
                if best == 1:
                    break
        return best

    # Player 1 opens with a single number, then player 2 is the one catching up.
    best = -2
    for x in numbers:
        rest = tuple(y for y in numbers if y != x)
        best = max(best, -play(rest, 0, x))
    return best


if __name__ == "__main__":
    lo, hi = int(sys.argv[1]), int(sys.argv[2])
    for n in range(lo, hi + 1):
        print(f"n={n} value={value(n)}", flush=True)
