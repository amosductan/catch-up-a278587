"""Verify the actual CLI against the supplied entry and a small score-based game tree."""
from functools import cache
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def reference(n):
    @cache
    def game(left, a, b, first):
        if not left:
            return (a > b) - (a < b)
        if first:
            return max(game(left - {x}, a+x, b, a+x < b) for x in left)
        return min(game(left - {x}, a, b+x, b+x >= a) for x in left)

    board = frozenset(range(1, n+1))
    scores = [game(board - {x}, x, 0, False) for x in range(1, n+1)]
    game.cache_clear()
    return [i for i, v in enumerate(scores, 1) if v == max(scores)], max(scores)


def main():
    entry = (ROOT / "sources" / "A278587.seq").read_text(encoding="utf-8")
    offset = int(re.search(r"^%O A278587 (\d+)", entry, re.M)[1])
    data = re.findall(r"^%[STU] A278587 (.+)$", entry, re.M)
    terms = [int(v) for row in data for v in row.split(",") if v.strip()]
    if not terms:
        sys.exit("No terms found")
    numbers = list(range(offset, offset+len(terms)))
    result = subprocess.run([sys.executable, "solver.py", *map(str, numbers)],
                            cwd=ROOT, text=True, stdout=subprocess.PIPE, check=True)
    lines = result.stdout.splitlines()
    if len(lines) != len(numbers):
        sys.exit(f"Expected {len(numbers)} lines, got {len(lines)}")
    for n, value, line in zip(numbers, terms, lines):
        match = re.fullmatch(rf"n={n} value={value} first_moves=\[(\d+(?:, \d+)*)\]", line)
        if not match:
            sys.exit(f"Expected n={n} value={value} with a move list, got {line!r}")
        moves = list(map(int, match[1].split(", ")))
        if moves != sorted(set(moves)) or moves[0] < 1 or moves[-1] > n:
            sys.exit(f"Invalid moves for n={n}: {moves}")
        if value == -1 and moves != list(range(1, n+1)):
            sys.exit(f"Missing losing moves for n={n}")
        if n <= 11:
            expected = reference(n)
            if (moves, value) != expected:
                sys.exit(f"Score-based search gives {expected}, got {line}")
        print("PASS", line)
    print(f"All {len(terms)} published values passed (n={numbers[0]}..{numbers[-1]}).")
    print("All move lists through n=11 matched the score-based search.")


if __name__ == "__main__":
    main()
